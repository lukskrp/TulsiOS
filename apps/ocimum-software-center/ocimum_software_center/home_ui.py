"""The home system in the Software Center and the install wizard (ADR 0064):

- the My Home System page: what's installed there, Install…, Update All, Undo Last
  Change, Earlier States;
- "Just for you, from Arch Linux and the AUR" under the search results;
- the install flow both use: look it up (`tulsi-home plan`), show each AUR PKGBUILD
  before anything is built, then install exactly what was shown (`--reviewed`).

The work is tulsi-home's; this only shows it and runs it.
"""

from __future__ import annotations

import json
import signal
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from . import home_model as hm  # noqa: E402
from tulsi_i18n import _  # noqa: E402

MAX_LOG_LINES = 2000


def log(text: str) -> None:
    print(f"home-system: {text}", file=sys.stderr, flush=True)


class RunDialog:
    """Runs a tulsi-home command, its progress (stderr, and stdout unless it is
    JSON) in a log under a spinner; calls on_done(ok, stdout, error_text)."""

    def __init__(self, parent, argv: list[str], title: str, doing: str, on_done,
                 json_out: bool = False):
        self.on_done, self.json_out = on_done, json_out
        d = Gtk.Dialog(title=title, transient_for=parent, modal=True)
        d.set_default_size(560, 300)
        self.close = d.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
        d.connect("response", self._on_response)
        d.connect("delete-event", lambda *_: self.proc.poll() is None)  # not while running
        area = d.get_content_area()
        area.set_spacing(8)
        area.set_border_width(12)
        top = Gtk.Box(spacing=8)
        self.spinner = Gtk.Spinner()
        top.pack_start(self.spinner, False, False, 0)
        self.status = Gtk.Label(label=doing, xalign=0, wrap=True)
        top.pack_start(self.status, True, True, 0)
        area.pack_start(top, False, False, 0)
        expander = Gtk.Expander(label=_("Details"))
        self.buffer = Gtk.TextBuffer()
        self.view = Gtk.TextView(buffer=self.buffer, editable=False, monospace=True,
                                 wrap_mode=Gtk.WrapMode.CHAR)
        scroll = Gtk.ScrolledWindow(min_content_height=200)
        scroll.add(self.view)
        expander.add(scroll)
        area.pack_start(expander, True, True, 0)
        self.dialog = d
        d.show_all()
        self.spinner.start()
        log("running: " + " ".join(argv))
        self.proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True)
        self.stdout: list[str] = []
        self.stderr: list[str] = []
        self.started = time.monotonic()
        threading.Thread(target=self._read, args=(self.proc.stdout, self.stdout, not json_out),
                         daemon=True).start()
        self.err_thread = threading.Thread(target=self._read, args=(self.proc.stderr, self.stderr, True),
                                           daemon=True)
        self.err_thread.start()
        threading.Thread(target=self._wait, daemon=True).start()

    def _read(self, stream, into: list[str], show: bool) -> None:
        for line in stream:
            into.append(line)
            if show:
                GLib.idle_add(self._append, line)

    def _wait(self) -> None:
        self.proc.wait()
        self.err_thread.join(timeout=5)
        time.sleep(0.05)
        GLib.idle_add(self._finish)

    def _append(self, line: str) -> bool:
        text = line.strip()
        # Its own sentences ("Building neofetch…") make the status; pacman's lines don't.
        if text and (text.endswith("…") or text.startswith("tulsi home:")):
            self.status.set_text(text.removeprefix("tulsi home: "))
        self.buffer.insert(self.buffer.get_end_iter(), line)
        if self.buffer.get_line_count() > MAX_LOG_LINES:
            cut = self.buffer.get_iter_at_line(self.buffer.get_line_count() - MAX_LOG_LINES)
            self.buffer.delete(self.buffer.get_start_iter(), cut)
        self.view.scroll_to_iter(self.buffer.get_end_iter(), 0, False, 0, 1)
        return False

    def _finish(self) -> bool:
        self.spinner.stop()
        ok = self.proc.returncode == 0
        out = "".join(self.stdout)
        errors = [l.strip().removeprefix("tulsi home: ") for l in self.stderr if l.startswith("tulsi home:")]
        error = errors[-1] if errors else ("" if ok else _("It didn't work; see Details."))
        log(f"finished: ok={ok} {error}")
        self.dialog.destroy()
        self.on_done(ok, out, error)
        return False

    def _on_response(self, _d, response) -> None:
        if self.proc.poll() is None and response in (Gtk.ResponseType.CANCEL, Gtk.ResponseType.DELETE_EVENT):
            # Ctrl+C's signal: tulsi-home puts a change stopped part-way back as it was
            # (SIGTERM would end it before it could).
            self.status.set_text(_("Stopping…"))
            self.proc.send_signal(signal.SIGINT)


def review_dialog(parent, plan: dict) -> bool:
    """Each AUR PKGBUILD, before anything is built. True: build and install them."""
    builds = hm.needs_review(plan)
    d = Gtk.Dialog(title=_("Look before building"), transient_for=parent, modal=True)
    d.set_default_size(680, 560)
    d.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    go = d.add_button(_("_Build and Install"), Gtk.ResponseType.OK)
    go.get_style_context().add_class("destructive-action")
    d.set_default_response(Gtk.ResponseType.CANCEL)
    area = d.get_content_area()
    area.set_spacing(8)
    area.set_border_width(12)
    head = Gtk.Label(xalign=0, wrap=True)
    head.set_markup(_("<b>{summary}</b>").format(summary=GLib.markup_escape_text(hm.summary(plan))))
    area.pack_start(head, False, False, 0)
    warn = Gtk.Label(label=hm.AUR_WARNING, xalign=0, wrap=True)
    area.pack_start(warn, False, False, 0)
    notebook = Gtk.Notebook()
    for b in builds:
        text = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.NONE)
        text.get_buffer().set_text(b.get("pkgbuild", ""))
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.add(text)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.pack_start(scroll, True, True, 0)
        if b.get("files"):
            other = Gtk.Label(xalign=0, wrap=True, ellipsize=Pango.EllipsizeMode.END)
            other.set_text(_("Also in it: {files} (in {folder})").format(
                files=", ".join(b["files"]), folder=b["folder"]))
            other.get_style_context().add_class("dim-label")
            box.pack_start(other, False, False, 0)
        label = b["base"] + ("" if b.get("explicit") else _(" (needed)"))
        notebook.append_page(box, Gtk.Label(label=label))
    area.pack_start(notebook, True, True, 0)
    d.show_all()
    answer = d.run()
    d.destroy()
    log(f"review: {'accepted' if answer == Gtk.ResponseType.OK else 'declined'} "
        + ", ".join(f"{b['base']}@{b['commit'][:10]}" for b in builds))
    return answer == Gtk.ResponseType.OK


def message(parent, text: str, secondary: str = "", error: bool = False) -> None:
    d = Gtk.MessageDialog(transient_for=parent, modal=True,
                          message_type=Gtk.MessageType.ERROR if error else Gtk.MessageType.INFO,
                          buttons=Gtk.ButtonsType.CLOSE, text=text)
    if secondary:
        d.format_secondary_text(secondary)
    d.run()
    d.destroy()


def confirm(parent, text: str, secondary: str, action: str) -> bool:
    d = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=Gtk.MessageType.WARNING,
                          buttons=Gtk.ButtonsType.NONE, text=text)
    d.format_secondary_text(secondary)
    d.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    d.add_button(action, Gtk.ResponseType.OK)
    d.set_default_response(Gtk.ResponseType.CANCEL)
    answer = d.run()
    d.destroy()
    return answer == Gtk.ResponseType.OK


def plan_then_run(parent, plan_argv: list[str], title: str, looking: str, doing: str,
                  on_done=None) -> None:
    """`tulsi-home plan …`, the AUR's PKGBUILDs shown, then exactly that installed
    (or updated): on_done(ok, message)."""
    def finish(ok: bool, text: str) -> None:
        if on_done:
            on_done(ok, text)

    def planned(ok: bool, out: str, error: str) -> None:
        if not ok:
            message(parent, _("{title}: it can't be done").format(title=title), error, error=True)
            return finish(False, error)
        try:
            plan = json.loads(out)
        except ValueError:
            return finish(False, _("tulsi-home's answer could not be read"))
        if hm.needs_review(plan) and not review_dialog(parent, plan):
            return finish(False, _("Nothing was changed."))
        lacking = hm.missing(plan)
        if lacking and not confirm(
                parent, _("Arch Linux doesn't have everything it needs"),
                _("It may not start, or part of it may not work, without: {missing}. Install it anyway?").format(
                    missing=", ".join(lacking)), _("_Install Anyway")):
            return finish(False, _("Nothing was changed."))

        def ran(ok2: bool, out2: str, error2: str) -> None:
            last = out2.strip().splitlines()[-1] if out2.strip() else ""
            if not ok2:
                message(parent, _("It didn't work"),
                        _("{error} Your home system is as it was.").format(error=error2),
                        error=True)
            finish(ok2, last if ok2 else error2)

        RunDialog(parent, hm.run_command(plan), title, doing, ran)

    RunDialog(parent, plan_argv, title, looking, planned, json_out=True)


def install(parent, targets: list[str], on_done=None) -> None:
    """Looks it up, shows what will be built, installs it: on_done(ok, message)."""
    first = "" if hm.is_set_up() else " " + hm.FIRST_TIME
    names = ", ".join(targets)
    plan_then_run(parent, hm.command("plan", *targets), _("Installing in your home system"),
                  _("Looking for {names}…").format(names=names) + first,
                  _("Installing {names}…").format(names=names),
                  on_done)


class HomeSystem:
    """The home system's widgets in one Software Center window."""

    def __init__(self, window):
        self.window = window
        self.list: Gtk.ListBox | None = None
        self.status: Gtk.Label | None = None

    # The page ---------------------------------------------------------------------

    def page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=12)
        page.pack_start(Gtk.Label(label=hm.INTRO, xalign=0, wrap=True), False, False, 0)
        buttons = Gtk.Box(spacing=8)
        for mnemonic, handler in ((_("_Install…"), self._install_dialog),
                                  (_("Install a _File…"), self._file_dialog),
                                  (_("_Update All"), self.update),
                                  (_("_Undo Last Change"), lambda: self.rollback(None)),
                                  (_("Earlier _States"), self._generations)):
            b = Gtk.Button.new_with_mnemonic(mnemonic)
            b.connect("clicked", lambda _b, h=handler: h())
            buttons.pack_start(b, False, False, 0)
        page.pack_start(buttons, False, False, 0)
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.get_style_context().add_class("dim-label")
        page.pack_start(self.status, False, False, 0)
        self.list = Gtk.ListBox()
        self.list.set_selection_mode(Gtk.SelectionMode.NONE)
        scrolled = Gtk.ScrolledWindow(vexpand=True)
        scrolled.add(self.list)
        page.pack_start(scrolled, True, True, 0)
        self.refresh()
        return page

    def refresh(self) -> None:
        def work():
            rows = hm.installed()
            GLib.idle_add(self._fill, rows)
        threading.Thread(target=work, daemon=True).start()

    def _fill(self, rows: list[hm.HomePackage]) -> bool:
        if self.list is None:
            return False
        for child in self.list.get_children():
            self.list.remove(child)
        if not rows:
            empty = Gtk.Label(label=_("Nothing in your home system yet. Install…, or search: results "
                              "from Arch Linux and the AUR are under TulsiOS's."),
                              xalign=0, wrap=True, margin=12)
            empty.get_style_context().add_class("dim-label")
            self.list.add(empty)
        for r in rows:
            row = Gtk.Box(spacing=8, margin=6)
            text = Gtk.Label(xalign=0, wrap=True)
            extra = []
            if r.apps:
                extra.append(_("in the menu"))
            if r.commands:
                extra.append(_("commands: {list}").format(
                    list=" ".join(r.commands[:5]) + (" …" if len(r.commands) > 5 else "")))
            text.set_markup(_("<b>{name}</b> {version}\n<span alpha='60%'>from {where}{sep}{extra}</span>").format(
                name=GLib.markup_escape_text(r.name), version=GLib.markup_escape_text(r.version),
                where=GLib.markup_escape_text(r.where), sep=' · ' if extra else '',
                extra=GLib.markup_escape_text(' · '.join(extra))))
            row.pack_start(text, True, True, 0)
            rm = Gtk.Button.new_with_label(_("Remove"))
            rm.get_accessible().set_name(_("Remove {name} from your home system").format(name=r.name))
            rm.connect("clicked", lambda _b, n=r.name: self.remove(n))
            rm.set_valign(Gtk.Align.CENTER)
            row.pack_end(rm, False, False, 0)
            self.list.add(row)
        self.list.show_all()
        return False

    def _say(self, text: str) -> None:
        if self.status is not None:
            self.status.set_text(text)

    def _run(self, argv: list[str], title: str, doing: str) -> None:
        def done(ok: bool, out: str, error: str) -> None:
            last = out.strip().splitlines()[-1] if out.strip() else ""
            self._say(last if ok else error)
            if not ok:
                self.window.show_message(_("Home system: {error}").format(error=error), error=True)
            self.refresh()
        RunDialog(self.window, argv, title, doing, done)

    def install(self, name: str) -> None:
        def done(ok: bool, text: str) -> None:
            self._say(text)
            if ok:
                self.window.show_message(text)
            self.refresh()
        install(self.window, [name], done)

    def remove(self, name: str) -> None:
        self._run(hm.command("remove", name), _("Removing from your home system"),
                  _("Removing {name}…").format(name=name))

    def update(self) -> None:
        if not hm.is_set_up():
            self._say(_("Your home system is empty: nothing to update."))
            return
        def done(ok: bool, text: str) -> None:
            self._say(text)
            self.refresh()
        plan_then_run(self.window, hm.command("plan", "--update"), _("Updating your home system"),
                      _("Looking for updates…"), _("Updating everything in your home system…"), done)

    def rollback(self, n: int | None) -> None:
        self._run(hm.command("rollback", *([str(n)] if n is not None else [])),
                  _("Undoing"), _("Putting your home system back…"))

    def _generations(self) -> None:
        ok, out, err = hm.run(hm.command("generations", "--json"))
        kind, gens = hm.parse_generations(out) if ok else ("none", [])
        d = Gtk.Dialog(title=_("Earlier states of your home system"), transient_for=self.window, modal=True)
        d.set_default_size(480, 320)
        d.add_button(_("_Close"), Gtk.ResponseType.CLOSE)
        area = d.get_content_area()
        area.set_border_width(12)
        area.set_spacing(8)
        if not gens:
            note = (_("None kept yet: one is kept before each change.") if kind != "none" else
                    _("None kept: this disk can't keep them cheaply (they need btrfs or reflink copies)."))
            area.pack_start(Gtk.Label(label=note, xalign=0, wrap=True), False, False, 0)
        listbox = Gtk.ListBox()
        listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        for g in reversed(gens):
            row = Gtk.Box(spacing=8, margin=6)
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(g["time"]))
            row.pack_start(Gtk.Label(label=_("{when}   before: {before}").format(when=when, before=g["before"]),
                                     xalign=0), True, True, 0)
            back = Gtk.Button.new_with_label(_("Go Back to This"))
            back.connect("clicked", lambda _b, n=g["n"]: (d.destroy(), self.rollback(n)))
            row.pack_end(back, False, False, 0)
            listbox.add(row)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.add(listbox)
        area.pack_start(scroll, True, True, 0)
        d.show_all()
        d.run()
        d.destroy()

    def _file_dialog(self) -> None:
        """A downloaded .deb or .rpm, made an Arch package (ADR 0064 milestone 3)."""
        d = Gtk.FileChooserDialog(title=_("Install a .deb or .rpm file in your home system"),
                                  transient_for=self.window, action=Gtk.FileChooserAction.OPEN)
        d.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
        d.add_button(_("_Install"), Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name(_(".deb and .rpm packages"))
        for pattern in ("*.deb", "*.rpm", "*.DEB", "*.RPM"):
            f.add_pattern(pattern)
        d.add_filter(f)
        downloads = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
        if downloads:
            d.set_current_folder(downloads)
        path = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
        d.destroy()
        if path:
            self.install(path)

    def _install_dialog(self) -> None:
        """Search Arch Linux and the AUR; install the one picked."""
        d = Gtk.Dialog(title=_("Install in your home system"), transient_for=self.window, modal=True)
        d.set_default_size(620, 480)
        d.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
        ok_button = d.add_button(_("_Install"), Gtk.ResponseType.OK)
        ok_button.get_style_context().add_class("suggested-action")
        d.set_default_response(Gtk.ResponseType.OK)
        area = d.get_content_area()
        area.set_spacing(8)
        area.set_border_width(12)
        area.pack_start(Gtk.Label(label=_("A name from Arch Linux or the AUR. {note}.").format(note=hm.NOT_CHECKED),
                                  xalign=0, wrap=True), False, False, 0)
        entry = Gtk.SearchEntry()
        entry.set_activates_default(True)
        area.pack_start(entry, False, False, 0)
        store = Gtk.ListStore(str, str, str, str)
        view = Gtk.TreeView(model=store, headers_visible=True)
        for i, title in enumerate((_("Name"), _("Version"), _("From"), _("About"))):
            cell = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END if i == 3 else Pango.EllipsizeMode.NONE)
            view.append_column(Gtk.TreeViewColumn(title, cell, text=i))
        view.get_selection().connect("changed", lambda sel: (
            lambda m, it: entry.set_text(m[it][0]) if it else None)(*sel.get_selected()))
        view.connect("row-activated", lambda *_a: d.response(Gtk.ResponseType.OK))
        serial = [0]

        def searched(n: int, rows: list[dict]) -> bool:
            if n == serial[0]:
                store.clear()
                for r in rows:
                    store.append([r["name"], r.get("version", ""), hm.describe(r), r.get("description", "")])
            return False

        def changed(_e) -> None:
            serial[0] += 1
            n, q = serial[0], entry.get_text()
            threading.Thread(target=lambda: GLib.idle_add(searched, n, hm.search(q, 60)), daemon=True).start()
        entry.connect("search-changed", changed)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.add(view)
        area.pack_start(scroll, True, True, 0)
        d.show_all()
        answer = d.run()
        name = entry.get_text().strip()
        d.destroy()
        if answer == Gtk.ResponseType.OK and name:
            self.install(name)

    # Under the search results ------------------------------------------------------

    def search_rows(self, query: str, still_current, add_row) -> None:
        """Looks in Arch Linux and the AUR (in the background) and adds a section
        with rows through add_row(widget) while still_current() is true."""
        if not hm.program() or len(query.strip()) < 3:
            return

        def work():
            rows = hm.search(query, 8)
            GLib.idle_add(show, rows)

        def show(rows: list[dict]) -> bool:
            if not rows or not still_current():
                return False
            header = Gtk.Label(xalign=0, margin=8, wrap=True)
            header.set_markup(_("<b>Just for you, from Arch Linux and the AUR</b>  ")
                              + _("<span alpha='60%'>in your home system · {note}</span>").format(
                                  note=hm.NOT_CHECKED))
            add_row(header)
            for r in rows:
                add_row(self._result_row(r))
            return False
        threading.Thread(target=work, daemon=True).start()

    def _result_row(self, r: dict) -> Gtk.Widget:
        row = Gtk.Box(spacing=8, margin=6)
        text = Gtk.Label(xalign=0, wrap=True, max_width_chars=70)
        text.set_markup(_("<b>{name}</b> {version}\n<small>{description}</small>\n"
                          "<small><span alpha='60%'>from {where}</span></small>").format(
            name=GLib.markup_escape_text(r['name']), version=GLib.markup_escape_text(r.get('version', '')),
            description=GLib.markup_escape_text(r.get('description', '')),
            where=GLib.markup_escape_text(hm.describe(r))))
        row.pack_start(text, True, True, 0)
        if r.get("installed"):
            button = Gtk.Button.new_with_label(_("In Your Home"))
            button.set_sensitive(False)
        else:
            button = Gtk.Button.new_with_label(_("Install in My Home"))
            button.get_accessible().set_name(_("Install {name} in your home system").format(name=r['name']))
            button.connect("clicked", lambda _b, n=r["name"]: self.install(n))
        button.set_valign(Gtk.Align.CENTER)
        row.pack_end(button, False, False, 0)
        return row
