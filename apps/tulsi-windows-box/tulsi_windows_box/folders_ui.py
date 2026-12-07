"""Choosing what Windows sees: the whole home folder, or only the folders ticked.

Keyboard: the arrow keys move through the folders, Space or Enter ticks or
unticks one, Tab moves on (to Add Folder…, then the dialog's buttons). The mouse
works the same way: click a folder to tick it.
"""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import shares  # noqa: E402
from tulsi_i18n import _  # noqa: E402

# The folders offered even when not chosen yet (the person's usual folders).
OFFERED = ("DESKTOP", "DOCUMENTS", "DOWNLOAD", "MUSIC", "PICTURES", "VIDEOS")


def offered_folders(home: str) -> list[str]:
    out = []
    for key in OFFERED:
        path = GLib.get_user_special_dir(getattr(GLib.UserDirectory, f"DIRECTORY_{key}"))
        if path and os.path.isdir(path) and os.path.normpath(path) != os.path.normpath(home):
            out.append(os.path.normpath(path))
    return out


class FolderChooser(Gtk.Box):
    """The choice, as a widget: share_home() and folders() read it back."""

    def __init__(self, share_home: bool, chosen: list[str]):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.home = os.path.expanduser("~")
        # Folders that are gone aren't shared (shares.shares skips them): don't list them.
        chosen = [p for p in (os.path.normpath(os.path.expanduser(c)) for c in chosen) if os.path.isdir(p)]

        self.only = Gtk.RadioButton.new_with_mnemonic_from_widget(
            None, _("_Only the folders I tick (recommended)"))
        self.whole = Gtk.RadioButton.new_with_mnemonic_from_widget(
            self.only, _("My _whole home folder, including hidden settings and keys"))
        self.pack_start(self.only, False, False, 0)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.set_activate_on_single_click(True)
        self.listbox.connect("row-activated", lambda _l, row: row.check.set_active(not row.check.get_active()))
        frame = Gtk.Frame()
        frame.add(self.listbox)
        self.pack_start(frame, False, False, 0)

        self.checks: dict[str, Gtk.CheckButton] = {}
        for path in offered_folders(self.home) + [c for c in chosen if c not in offered_folders(self.home)]:
            self._add_row(path, path in chosen)

        add_row = Gtk.Box(spacing=8)
        self.add_button = Gtk.Button.new_with_mnemonic(_("_Add Folder…"))
        self.add_button.connect("clicked", self._on_add)
        add_row.pack_start(self.add_button, False, False, 0)
        self.message = Gtk.Label(xalign=0, wrap=True)
        self.message.get_style_context().add_class("dim-label")
        add_row.pack_start(self.message, True, True, 0)
        self.pack_start(add_row, False, False, 0)

        self.pack_start(self.whole, False, False, 0)
        note = Gtk.Label(xalign=0, wrap=True, label=_(
            "Windows programs can read and change what you share, while they're open. "
            "A program you open from another folder is copied to Downloads › Windows Box "
            "first, which Windows always sees."))
        note.set_max_width_chars(70)
        note.get_style_context().add_class("dim-label")
        self.pack_start(note, False, False, 0)

        (self.whole if share_home else self.only).set_active(True)
        self.only.connect("toggled", lambda _b: self._sync())
        self._sync()

    def _add_row(self, path: str, ticked: bool) -> None:
        row = Gtk.ListBoxRow()
        box = Gtk.Box(spacing=8, margin=6)
        check = Gtk.CheckButton()
        check.set_active(ticked)
        check.set_can_focus(False)       # the row has the focus; Space/Enter ticks it
        label = Gtk.Label(xalign=0)
        shown = path.replace(self.home, "~", 1) if path.startswith(self.home) else path
        label.set_markup("{}  <span alpha='60%'>{}</span>".format(
            GLib.markup_escape_text(os.path.basename(path) or path), GLib.markup_escape_text(shown)))
        box.pack_start(check, False, False, 0)
        box.pack_start(label, True, True, 0)
        row.add(box)
        row.check = check
        row.get_accessible().set_name(_("Share {name} with Windows").format(name=os.path.basename(path)))
        self.listbox.add(row)
        self.checks[path] = check

    def _on_add(self, _b) -> None:
        dialog = Gtk.FileChooserDialog(title=_("Share a folder with Windows"), transient_for=self.get_toplevel(),
                                       action=Gtk.FileChooserAction.SELECT_FOLDER)
        dialog.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
        dialog.add_button(_("_Share"), Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_current_folder(self.home)
        answer = dialog.run()
        path = dialog.get_filename()
        dialog.destroy()
        if answer != Gtk.ResponseType.OK or not path:
            return
        path = os.path.normpath(path)
        why = shares.usable(path)
        if why:
            self.message.set_text(_("{name}: {reason}").format(name=os.path.basename(path), reason=why))
            return
        self.message.set_text("")
        if path in self.checks:
            self.checks[path].set_active(True)
        else:
            self._add_row(path, True)
            self.listbox.show_all()

    def _sync(self) -> None:
        only = self.only.get_active()
        self.listbox.set_sensitive(only)
        self.add_button.set_sensitive(only)

    def share_home(self) -> bool:
        return self.whole.get_active()

    def folders(self) -> list[str]:
        return [path for path, check in self.checks.items() if check.get_active()]


def edit(parent: Gtk.Window, share_home: bool, chosen: list[str]) -> tuple[bool, list[str]] | None:
    """The Shared Folders dialog. Returns (share_home, folders), or None if cancelled."""
    dialog = Gtk.Dialog(title=_("Shared Folders"), transient_for=parent, modal=True)
    dialog.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
    save = dialog.add_button(_("_Save"), Gtk.ResponseType.OK)
    save.get_style_context().add_class("suggested-action")
    dialog.set_default_response(Gtk.ResponseType.OK)
    area = dialog.get_content_area()
    area.set_spacing(8)
    area.set_border_width(12)
    intro = Gtk.Label(xalign=0, wrap=True, label=_(
        "What Windows can see of this computer while a Windows program is open. "
        "Changes take effect the next time a Windows program opens."))
    intro.set_max_width_chars(70)
    area.pack_start(intro, False, False, 0)
    chooser = FolderChooser(share_home, chosen)
    area.pack_start(chooser, True, True, 0)
    dialog.show_all()
    chooser.listbox.grab_focus()
    answer = dialog.run()
    result = (chooser.share_home(), chooser.folders()) if answer == Gtk.ResponseType.OK else None
    dialog.destroy()
    return result
