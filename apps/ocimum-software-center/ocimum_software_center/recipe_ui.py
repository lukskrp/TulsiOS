"""Recipes in tulsi-adopt (ADR 0018), GTK: the questions form and the build log.
Everything toolkit-free is tulsi_software.recipe, shared with SonicDE's Qt wizard
(ADR 0066)."""

from __future__ import annotations

import json
import shutil  # noqa: F401 - the tests replace shutil.which through this module
import subprocess
import sys
import threading

from tulsi_software import recipe as _core
from tulsi_software.recipe import *  # noqa: F401,F403 - this module's names, as before
from tulsi_i18n import _


def _keyring_has_key() -> bool:
    try:
        import gi

        gi.require_version("Secret", "1")
        from gi.repository import Secret

        schema = Secret.Schema.new("org.tulsi.Assistant", Secret.SchemaFlags.NONE,
                                   {"service": Secret.SchemaAttributeType.STRING})
        return bool(Secret.password_lookup_sync(schema, {"service": "anthropic"}, None))
    except Exception:  # noqa: BLE001 - no keyring, locked, no typelib
        return False


def assistant_state() -> tuple[bool, bool]:
    """(the Assistant is installed, it has a model to work with)."""
    return _core.assistant_state(lambda: _keyring_has_key())


# ----------------------------------------------------------------------------- GUI


class QuestionsForm:
    """The few questions a recipe needs, as a page: `widget`, `valid()`, `answers()`;
    `on_change` is called whenever validity may have changed."""

    def __init__(self, plan: dict, file: str = "", on_change=None):
        from gi.repository import Gtk

        self.on_change = on_change or (lambda: None)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget = box
        intro = Gtk.Label(xalign=0, wrap=True, max_width_chars=70)
        intro.set_text(_("{title}. TulsiOS builds a package from it on "
                       "this computer and tries it; nothing is installed until you say so.").format(
            title=plan.get("title", _("Recipe"))))
        box.pack_start(intro, False, False, 0)

        grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        box.pack_start(grid, False, False, 0)

        def add(row: int, label: str, widget) -> None:
            grid.attach(Gtk.Label(label=label, xalign=1), 0, row, 1, 1)
            widget.set_hexpand(True)
            grid.attach(widget, 1, row, 1, 1)

        self.name = Gtk.Entry(text=plan.get("name", ""), activates_default=True)
        add(0, _("Name"), self.name)
        self.version = Gtk.Entry(text=plan.get("version", "0"), activates_default=True)
        add(1, _("Version"), self.version)
        self.programs = plan.get("programs") or []
        self.program = Gtk.ComboBoxText()
        for p in self.programs:
            self.program.append(p, p)
        if self.programs:
            self.program.set_active_id(plan.get("program") or self.programs[0])
            add(2, _("Main program"), self.program)

        licence = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.free = Gtk.RadioButton.new_with_mnemonic(None, _("_Free software (open source)"))
        self.unfree = Gtk.RadioButton.new_with_mnemonic_from_widget(
            self.free, _("_Proprietary: I accept its licence"))
        self.unknown = Gtk.RadioButton.new_from_widget(self.free)  # nothing chosen yet
        licence.pack_start(self.free, False, False, 0)
        licence.pack_start(self.unfree, False, False, 0)
        {"free": self.free, "unfree": self.unfree}.get(
            plan.get("license", ""), self.unknown).set_active(True)
        if plan.get("licenseText"):
            note = Gtk.Label(xalign=0, wrap=True)
            note.set_text(_("It says: {text}").format(text=plan["licenseText"]))
            note.get_style_context().add_class("dim-label")
            licence.pack_start(note, False, False, 0)
        add(3, _("Licence"), licence)

        self.menu = Gtk.CheckButton.new_with_mnemonic(_("Add it to the applications _menu"))
        self.menu.set_active(bool(plan.get("menu")))
        grid.attach(self.menu, 1, 4, 1, 1)
        size = size_text(file)
        self.keep = Gtk.CheckButton.new_with_mnemonic(
            _("_Keep the downloaded file{size}, so this package can always be rebuilt").format(
                size=f" ({size})" if size else ""))
        self.keep.set_tooltip_text(
            _("TulsiOS cannot download this file again by itself. Kept, it stays on this "
            "computer as part of the system; otherwise a cleanup may remove it, and a later "
            "upgrade would then need the file again."))
        self.keep.set_active(keep_sources_default())
        grid.attach(self.keep, 1, 5, 1, 1)

        self.name.connect("changed", lambda _w: self.on_change())
        for w in (self.free, self.unfree):
            w.connect("toggled", lambda _w: self.on_change())

    def valid(self) -> bool:
        return bool(self.name.get_text().strip()) and not self.unknown.get_active()

    def answers(self) -> dict:
        """The answers; remembers the keep-the-download choice for next time."""
        keep = self.keep.get_active()
        if keep != keep_sources_default():
            try:
                save_keep_sources_default(keep)
            except OSError:
                pass
        return {
            "keep_source": keep,
            "name": self.name.get_text().strip(),
            "version": self.version.get_text().strip() or "0",
            "program": (self.program.get_active_id() or "") if self.programs else "",
            "unfree": self.unfree.get_active(),
            "menu": self.menu.get_active(),
        }


class BuildView:
    """Runs `tulsi recipe build` and shows its log; calls `on_done(outcome)` in the
    main loop ({} if the result could not be read)."""

    def __init__(self, box, command: list[str], on_done):
        from gi.repository import Gtk

        self.on_done = on_done
        self.spinner = Gtk.Spinner()
        self.status = Gtk.Label(xalign=0, label=_("Building the package…"), wrap=True)
        top = Gtk.Box(spacing=8)
        top.pack_start(self.spinner, False, False, 0)
        top.pack_start(self.status, True, True, 0)
        box.pack_start(top, False, False, 0)
        self.buffer = Gtk.TextBuffer()
        view = Gtk.TextView(buffer=self.buffer, editable=False, monospace=True,
                            wrap_mode=Gtk.WrapMode.CHAR)
        self.view = view
        scroll = Gtk.ScrolledWindow(min_content_height=220)
        scroll.add(view)
        box.pack_start(scroll, True, True, 0)
        box.show_all()
        self.spinner.start()
        print("tulsi-adopt: recipe: " + " ".join(command), file=sys.stderr, flush=True)
        self.proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True)
        self._stdout: list[str] = []
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self) -> None:
        self._stdout.append(self.proc.stdout.read())

    def _read_stderr(self) -> None:
        from gi.repository import GLib

        for line in self.proc.stderr:
            GLib.idle_add(self._append, line)
        self.proc.wait()
        GLib.idle_add(self._finish)

    def _append(self, line: str) -> bool:
        if line.startswith("tulsi-recipe: "):
            self.status.set_text(line.removeprefix("tulsi-recipe: ").strip().capitalize() + "…")
        end = self.buffer.get_end_iter()
        self.buffer.insert(end, line)
        if self.buffer.get_line_count() > MAX_LOG_LINES:
            start = self.buffer.get_start_iter()
            cut = self.buffer.get_iter_at_line(self.buffer.get_line_count() - MAX_LOG_LINES)
            self.buffer.delete(start, cut)
        self.view.scroll_to_iter(self.buffer.get_end_iter(), 0, False, 0, 1)
        return False

    def _finish(self) -> bool:
        # stdout is read by its own thread; wait for it briefly.
        for _unused in range(50):
            if self._stdout:
                break
            threading.Event().wait(0.05)
        self.spinner.stop()
        try:
            outcome = json.loads("".join(self._stdout))
        except ValueError:
            outcome = {}
        self.on_done(outcome)
        return False

    def cancel(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
