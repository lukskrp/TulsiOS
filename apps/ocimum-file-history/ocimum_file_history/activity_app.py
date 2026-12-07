"""Agent Activity (ADR 0055): what AI agents did on this computer, with Undo.

usage: tulsi-agent-activity [--list [--files]]

System changes are undone through the Software Center (the same confirmation as
its History page); the files a session changed are put back from the snapshot
Starah took before it.
"""

from __future__ import annotations

import getpass
import json
import subprocess
import sys
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import agent_activity as aa  # noqa: E402
from tulsi_i18n import _  # noqa: E402

APP_ID = "org.tulsi.AgentActivity"
LIMIT = 2000
ICONS = {
    "change": "system-software-install",
    "session": "folder-documents",
    "refused": "action-unavailable",
}


def _label(markup: str, dim: bool = False, **kw) -> Gtk.Label:
    label = Gtk.Label(xalign=0, wrap=True, **kw)
    label.set_markup(markup)
    if dim:
        label.get_style_context().add_class("dim-label")
    return label


def _system_call(name: str, path: str, iface: str, method: str, args: GLib.Variant) -> str:
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    reply = bus.call_sync(name, path, iface, method, args, GLib.VariantType("(s)"),
                          Gio.DBusCallFlags.NONE, 15000)
    return reply.unpack()[0]


def load() -> tuple[list[aa.Item], str]:
    """The activity, and a note when part of it could not be read."""
    notes = []
    audit, changes = [], []
    try:
        audit = aa.parse_audit(_system_call(
            "org.starah.Broker1", "/org/starah/Broker1", "org.starah.Broker1",
            "AuditLog", GLib.Variant("(u)", (LIMIT,))))
    except GLib.Error as e:
        notes.append(_("Starah's record could not be read ({error}).").format(error=e.message))
    try:
        changes = json.loads(_system_call(
            "org.tulsi.Manager1", "/org/tulsi/Manager1", "org.tulsi.Manager1",
            "History", GLib.Variant("(u)", (LIMIT,))))
    except (GLib.Error, ValueError) as e:
        notes.append(_("The system's history could not be read ({error}).").format(error=e))
    return aa.build(audit, changes, getpass.getuser()), " ".join(notes)


class Window(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title=_("Agent Activity"), default_width=760, default_height=560)
        self.set_icon_name("tulsi-start")
        header = Gtk.HeaderBar(show_close_button=True, title=_("Agent Activity"),
                               subtitle=_("What AI agents did on this computer"))
        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        refresh.set_tooltip_text(_("Refresh"))
        refresh.connect("clicked", lambda _b: self.refresh())
        header.pack_end(refresh)
        self.set_titlebar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=12)
        self.note = _label("", dim=True)
        box.pack_start(_label(
            _("Every system change an agent made can be undone, and the files an agent "
              "changed in your folders can be put back the way they were before it started."),
            dim=True), False, False, 0)
        box.pack_start(self.note, False, False, 0)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.set_placeholder(_label(_("No agent has done anything yet."), dim=True,
                                         justify=Gtk.Justification.CENTER))
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.add(self.list)
        box.pack_start(scroll, True, True, 0)
        self.status = Gtk.Statusbar()
        box.pack_start(self.status, False, False, 0)
        self.add(box)
        self.refresh()

    def say(self, text: str) -> None:
        self.status.push(0, text)

    def refresh(self) -> None:
        for child in self.list.get_children():
            self.list.remove(child)
        items, note = load()
        self.note.set_text(note)
        self.note.set_visible(bool(note))
        for item in items:
            self.list.add(self._row(item))
        self.list.show_all()

    def _row(self, item: aa.Item) -> Gtk.Widget:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=8)
        line = Gtk.Box(spacing=10)
        line.pack_start(Gtk.Image.new_from_icon_name(ICONS[item.kind], Gtk.IconSize.DND), False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title = GLib.markup_escape_text(item.title)
        if item.undone:
            # Translators: keep the <s> tags
            title = _("<s>{title}</s>  (undone)").format(title=title)
        text.pack_start(_label("<b>{title}</b>".format(title=title)), False, False, 0)
        meta = [item.agent, item.when]
        if item.detail:
            meta.append(item.detail)
        if item.kind == "session" and item.status not in (None, 0):
            meta.append(_("ended with status {status}").format(status=item.status))
        text.pack_start(_label(GLib.markup_escape_text(" · ".join(meta)), dim=True), False, False, 0)
        line.pack_start(text, True, True, 0)
        outer.pack_start(line, False, False, 0)

        if item.kind == "change" and not item.undone and item.commit:
            undo = Gtk.Button(label=_("Undo…"))
            undo.set_tooltip_text(_("Undo this change (the Software Center asks first)"))
            undo.connect("clicked", lambda _b: self.undo(item))
            line.pack_end(undo, False, False, 0)
        elif item.kind == "session" and not item.on_my_files:
            outer.pack_start(_label(_("It worked only in its own folder, not on your files."),
                                    dim=True), False, False, 0)
        elif item.kind == "session":
            if item.pre is None:
                outer.pack_start(_label(
                    _("No snapshot was taken (your files' history is off), so its changes can't be "
                      "listed here. File History can still bring back earlier versions."), dim=True),
                    False, False, 0)
            elif item.post is None:
                outer.pack_start(_label(_("Still running, or ended without a final snapshot."),
                                        dim=True), False, False, 0)
            else:
                files = Gtk.Expander(label=_("Files it changed"))
                files.connect("notify::expanded", lambda e, _p: self._fill_files(e, item))
                outer.pack_start(files, False, False, 0)
        return outer

    def undo(self, item: aa.Item) -> None:
        # The Software Center plans the undo, asks, and shows its progress.
        param = GLib.Variant("s", f"{item.commit} {item.summary}")
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            if not _has_name(bus, "org.tulsi.SoftwareCenter"):
                subprocess.Popen(["ocimum-software-center"], start_new_session=True)
            _activate_when_ready(bus, "undo-change", param)
            self.say(_("Undoing “{title}” in the Software Center…").format(title=item.title))
        except (GLib.Error, OSError) as e:
            self.say(_("Cannot open the Software Center: {error}").format(error=e))

    def _fill_files(self, expander: Gtk.Expander, item: aa.Item) -> None:
        if not expander.get_expanded() or expander.get_child() is not None:
            return
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_start=40)
        expander.add(box)
        box.pack_start(_label(_("Reading the snapshots…"), dim=True), False, False, 0)
        box.show_all()

        def work():
            try:
                result = aa.file_changes(item)
            except (subprocess.CalledProcessError, OSError) as e:
                result = e
            GLib.idle_add(self._show_files, box, item, result)

        threading.Thread(target=work, daemon=True).start()

    def _show_files(self, box: Gtk.Box, item: aa.Item, result) -> bool:
        for child in box.get_children():
            box.remove(child)
        if isinstance(result, Exception):
            box.pack_start(_label(_("Cannot list them: {error}").format(error=GLib.markup_escape_text(str(result))), dim=True),
                           False, False, 0)
        elif not result:
            box.pack_start(_label(_("Nothing in your files changed."), dim=True), False, False, 0)
        else:
            verbs = {"added": _("added"), "changed": _("changed"), "removed": _("removed")}
            for change in result:
                row = Gtk.Box(spacing=8)
                rel = change.path.relative_to(Path.home()) if Path.home() in change.path.parents else change.path
                row.pack_start(_label(_("{verb}: {path}").format(verb=verbs[change.kind], path=GLib.markup_escape_text(str(rel)))),
                               True, True, 0)
                button = Gtk.Button(label=_("Put Back"))
                button.set_tooltip_text(_("The way it was before the agent started; what is there "
                                          "now goes to the trash"))
                button.connect("clicked", lambda b, c=change: self._put_back(b, c, item.pre))
                row.pack_end(button, False, False, 0)
                box.pack_start(row, False, False, 0)
        box.show_all()
        return GLib.SOURCE_REMOVE

    def _put_back(self, button: Gtk.Button, change: aa.FileChange, pre: int) -> None:
        try:
            self.say(aa.put_back(change, pre).capitalize())
            button.set_sensitive(False)
            button.set_label(_("Put back"))
        except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
            self.say(_("Cannot put back {name}: {error}").format(name=change.path.name, error=e))


def _has_name(bus: Gio.DBusConnection, name: str) -> bool:
    reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                          "NameHasOwner", GLib.Variant("(s)", (name,)), GLib.VariantType("(b)"),
                          Gio.DBusCallFlags.NONE, 5000)
    return reply.unpack()[0]


def _activate_when_ready(bus: Gio.DBusConnection, action: str, param: GLib.Variant, tries: int = 40) -> None:
    """Activates a Software Center action once it is on the bus (it may be starting)."""
    def attempt(left: int) -> bool:
        if _has_name(bus, "org.tulsi.SoftwareCenter"):
            bus.call("org.tulsi.SoftwareCenter", "/org/tulsi/SoftwareCenter", "org.gtk.Actions",
                     "Activate", GLib.Variant("(sava{sv})", (action, [param], {})), None,
                     Gio.DBusCallFlags.NONE, -1, None, None)
        elif left > 0:
            GLib.timeout_add(250, attempt, left - 1)
        return GLib.SOURCE_REMOVE

    attempt(tries)


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)

    def do_activate(self) -> None:
        window = self.get_active_window() or Window(self)
        window.show_all()
        window.note.set_visible(bool(window.note.get_text()))
        window.present()


def print_list(files: bool) -> int:
    """`--list [--files]`: the activity as text, for scripts and agents."""
    items, note = load()
    if note:
        print(note, file=sys.stderr)
    for item in items:
        mark = " (undone)" if item.undone else ""
        extra = f"  [{item.commit}]" if item.commit else ""
        if item.kind == "session" and not item.on_my_files:
            extra = "  [its own folder only]"
        elif item.kind == "session":
            extra = f"  [snapshots {item.pre}..{item.post}]" if item.pre is not None else "  [no snapshot]"
        detail = f"  {item.detail}" if item.detail else ""
        print(f"{item.when}  {item.kind:<8} {item.agent:<14} {item.title}{mark}{extra}{detail}")
        if files and item.kind == "session" and item.post is not None:
            try:
                for change in aa.file_changes(item):
                    print(f"{'':18}{change.kind:<8} {change.path}")
            except (subprocess.CalledProcessError, OSError) as e:
                print(f"{'':18}cannot list its files: {e}")
    return 0


def main() -> int:
    if "--list" in sys.argv:
        return print_list("--files" in sys.argv)
    return App().run([sys.argv[0]])
