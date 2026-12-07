"""Bring Your Things from Windows (ADR 0058).

usage: tulsi-windows-import
       tulsi-windows-import --list
       tulsi-windows-import --copy USER [--folders Documents,Pictures,...] [--bookmarks]
                            [--from WINDOWS_ROOT]

Copies a Windows user's folders and bookmarks into this account, never over a
file already here. See windows_import.py.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path

from . import windows_import as wi
from tulsi_i18n import _, ngettext


def not_brought() -> str:
    return _(
        "Wi-Fi passwords can't come along: Windows locks them with a key only that Windows "
        "can use. Programs don't either; many run with Bottles (Software Center › Featured).")


def find() -> tuple[list[tuple[wi.Partition, Path]], list[wi.Partition], list[str]]:
    """Windows installations (partition, where it is mounted), BitLocker-locked
    partitions, and problems mounting others."""
    found, locked, problems = [], [], []
    for part in wi.partitions():
        if part.locked:
            locked.append(part)
            continue
        try:
            root = wi.mount(part)
        except RuntimeError as e:
            problems.append(f"{part.device} ({part.label or part.size}): {e}")
            continue
        if wi.is_windows(root):
            found.append((part, root))
    return found, locked, problems


def bookmarks_file(home: Path) -> Path:
    return wi.xdg_dir("DOCUMENTS", home) / "Bookmarks from Windows.html"


def save_bookmarks(user_dir: Path, home: Path) -> tuple[Path | None, int]:
    marks = wi.all_bookmarks(user_dir)
    if not marks:
        return None, 0
    path = bookmarks_file(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(wi.bookmarks_html(marks), encoding="utf-8")
    return path, sum(len(v) for v in marks.values())


def locked_text(device: str) -> str:
    return _("{dev} is locked with BitLocker. To bring things over, start Windows, turn off "
             "BitLocker for it (or copy your files to a USB stick), then try again.").format(dev=device)


def cli(argv: list[str]) -> int:
    home = Path.home()
    if "--from" in argv:
        roots = [(None, Path(argv[argv.index("--from") + 1]))]
        locked = problems = []
    else:
        roots, locked, problems = find()
    for part in locked:
        print(locked_text(part.device))
    for p in problems:
        print(p)
    if not roots:
        if not (locked or problems):
            print(_("No Windows found on this computer's disks."))
        return 1
    if "--list" in argv:
        for part, root in roots:
            where = f"{part.device} ({part.label or part.size})" if part else str(root)
            print(_("Windows on {where}, mounted at {root}").format(where=where, root=root))
            for person in wi.people(root):
                print(f"  {person}")
        print(not_brought())
        return 0
    if "--copy" not in argv:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    user = argv[argv.index("--copy") + 1]
    folders = list(wi.FOLDERS)
    if "--folders" in argv:
        folders = [f for f in argv[argv.index("--folders") + 1].split(",") if f in wi.FOLDERS]
    _part, root = roots[0]
    user_dir = root / "Users" / user
    if not user_dir.is_dir():
        print(_("There is no Windows user {user!r} (there are: {people}).").format(user=user, people=", ".join(wi.people(root))))
        return 1
    plan = wi.plan(user_dir, folders, home)
    if plan.size > wi.free_bytes(home):
        print(_("Not enough space: {needed} bytes to copy, {free} free.").format(needed=plan.size, free=wi.free_bytes(home)))
        return 1
    failed = wi.copy(plan)
    print(_("Copied {copied} files; {skipped} were already here.").format(
        copied=len(plan.copies) - len(failed), skipped=len(plan.skipped)))
    for f in failed:
        print(_("  not copied: {file}").format(file=f))
    if "--bookmarks" in argv:
        path, n = save_bookmarks(user_dir, home)
        if path:
            print(ngettext("{count} bookmark saved to {path}",
                           "{count} bookmarks saved to {path}", n).format(count=n, path=path))
        else:
            print(_("No bookmarks found."))
    print(not_brought())
    return 1 if failed else 0


def gui() -> int:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk

    home = Path.home()
    win = Gtk.Window(title=_("Bring Your Things from Windows"), default_width=600, default_height=480)
    win.set_icon_name("tulsi-start")
    win.connect("destroy", lambda _w: Gtk.main_quit())
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=18)
    win.add(box)

    def label(markup: str, dim: bool = False) -> Gtk.Label:
        lab = Gtk.Label(xalign=0, wrap=True)
        lab.set_markup(markup)
        if dim:
            lab.get_style_context().add_class("dim-label")
        return lab

    # Translators: keep the <big> and <b> tags
    box.pack_start(label(_("<big><b>Bring your things from Windows</b></big>")), False, False, 0)
    box.pack_start(label(
        _("Your files are copied, never moved: Windows keeps everything, and nothing here "
          "is replaced."), dim=True), False, False, 0)
    status = label(_("Looking for Windows on this computer…"))
    box.pack_start(status, False, False, 0)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    box.pack_start(body, True, True, 0)
    progress = Gtk.ProgressBar(show_text=True, no_show_all=True)
    box.pack_start(progress, False, False, 0)
    box.pack_end(label(GLib.markup_escape_text(not_brought()), dim=True), False, False, 0)
    win.show_all()

    def show(found, locked, problems) -> bool:
        lines = [GLib.markup_escape_text(locked_text(p.device)) for p in locked]
        lines += [GLib.markup_escape_text(p) for p in problems]
        if not found:
            if not lines:
                # Translators: keep the <b> tags
                lines.insert(0, _("<b>No Windows was found on this computer's disks.</b>"))
            status.set_markup("\n".join(lines))
            return GLib.SOURCE_REMOVE
        status.set_markup("\n".join(lines) or _("Choose whose files, and which:"))
        people = Gtk.ComboBoxText()
        for _part, root in found:
            for person in wi.people(root):
                people.append(str(root / "Users" / person), person)
        people.set_active(0)
        body.pack_start(people, False, False, 0)
        checks = {}
        for folder in wi.FOLDERS:
            checks[folder] = Gtk.CheckButton(label=folder, active=folder != "Downloads")
            body.pack_start(checks[folder], False, False, 0)
        marks = Gtk.CheckButton(label=_("Bookmarks from Edge, Chrome, Brave and Firefox"), active=True)
        body.pack_start(marks, False, False, 0)
        go = Gtk.Button(label=_("Bring Them Over"), halign=Gtk.Align.END)
        go.get_style_context().add_class("suggested-action")
        body.pack_start(go, False, False, 0)

        def start(_b) -> None:
            user_dir = Path(people.get_active_id())
            folders = [f for f, c in checks.items() if c.get_active()]
            go.set_sensitive(False)
            progress.show()

            def work() -> None:
                plan = wi.plan(user_dir, folders, home)
                if plan.size > wi.free_bytes(home):
                    GLib.idle_add(status.set_markup, _("<b>Not enough free space here for all of it.</b>"))
                    return
                failed = wi.copy(plan, lambda done, total, _p: GLib.idle_add(
                    progress.set_fraction, done / total if total else 1.0))
                note = ""
                if marks.get_active():
                    path, n = save_bookmarks(user_dir, home)
                    if path:
                        note = (ngettext(
                            "\n{count} bookmark is in “{name}” in your Documents: in your "
                            "browser, choose Import bookmarks and pick that file.",
                            "\n{count} bookmarks are in “{name}” in your Documents: in your "
                            "browser, choose Import bookmarks and pick that file.", n,
                        ).format(count=n, name=path.name))
                # Translators: keep the <b> tags
                text = (_("<b>Done.</b> {copied} files copied; {skipped} were already here.").format(
                            copied=len(plan.copies) - len(failed), skipped=len(plan.skipped))
                        + (_(" {count} could not be copied.").format(count=len(failed)) if failed else "")
                        + GLib.markup_escape_text(note))
                GLib.idle_add(status.set_markup, text)
                GLib.idle_add(progress.set_fraction, 1.0)

            threading.Thread(target=work, daemon=True).start()

        go.connect("clicked", start)
        body.show_all()
        return GLib.SOURCE_REMOVE

    threading.Thread(target=lambda: GLib.idle_add(show, *find()), daemon=True).start()
    Gtk.main()
    return 0


def main() -> int:
    if any(a in sys.argv for a in ("--list", "--copy")):
        return cli(sys.argv[1:])
    return gui()
