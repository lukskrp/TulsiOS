"""Bring your things over from Windows (ADR 0058), without GTK.

Finds Windows on this computer's disks (an NTFS partition with Windows/System32),
mounts it read-only through udisks (the person's own permission, as the file
manager does), and copies a Windows user's Desktop, Documents, Pictures, Music,
Videos and Downloads into the matching folders here, never over a file that is
already there. Bookmarks from Edge, Chrome, Brave and Firefox become one
bookmarks.html, which any browser imports.

Not brought over: Wi-Fi passwords (Windows encrypts them with a key only that
Windows installation can use), programs (see Bottles, ADR 0034) and settings.
"""

from __future__ import annotations

import html
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from tulsi_i18n import _

# Windows' folder → the XDG user-dirs name of its counterpart here.
FOLDERS = {
    "Desktop": "DESKTOP",
    "Documents": "DOCUMENTS",
    "Pictures": "PICTURES",
    "Music": "MUSIC",
    "Videos": "VIDEOS",
    "Downloads": "DOWNLOAD",
}
# Accounts Windows makes for itself.
NOT_PEOPLE = {"public", "default", "default user", "all users", "defaultapppool", "wdagutilityaccount"}
# Chromium-based browsers' bookmark files, under a user's AppData\Local.
CHROMIUM = {
    "Edge": "Microsoft/Edge/User Data",
    "Chrome": "Google/Chrome/User Data",
    "Brave": "BraveSoftware/Brave-Browser/User Data",
}


@dataclass
class Partition:
    device: str
    fstype: str
    label: str = ""
    size: str = ""
    mountpoint: str = ""

    @property
    def locked(self) -> bool:
        """BitLocker: its files can't be read until Windows unlocks it."""
        return self.fstype.lower() == "bitlocker"


def partitions(lsblk_json: str | None = None) -> list[Partition]:
    """NTFS and BitLocker partitions, from `lsblk -J`."""
    if lsblk_json is None:
        lsblk_json = subprocess.run(
            ["lsblk", "-J", "-o", "PATH,FSTYPE,LABEL,SIZE,MOUNTPOINTS"],
            capture_output=True, text=True, check=False,
        ).stdout or "{}"
    out = []

    def walk(devices):
        for d in devices or []:
            fstype = (d.get("fstype") or "").lower()
            if fstype in ("ntfs", "ntfs3", "bitlocker"):
                mounts = [m for m in d.get("mountpoints") or [] if m]
                out.append(Partition(d.get("path", ""), fstype, d.get("label") or "",
                                     d.get("size") or "", mounts[0] if mounts else ""))
            walk(d.get("children"))

    walk(json.loads(lsblk_json).get("blockdevices"))
    return out


def fast_startup() -> str:
    return _(
    "Windows didn't really shut down: its Fast Startup (on by default) half-hibernates "
    "it and leaves its disk marked as in use, so it can't be opened from here. Start "
    "Windows, then either hold Shift while you click Shut down, or turn Fast Startup "
    "off (Control Panel › Power Options › Choose what the power buttons do › untick "
    "“Turn on fast startup”), and shut down.")


def mount_error(stderr: str, device: str) -> str:
    """Why a Windows partition didn't mount, for a person."""
    text = stderr.lower()
    if any(w in text for w in ("hibernat", "dirty", "unclean", "fast restart", "fast startup")):
        return fast_startup()
    return stderr or _("cannot mount {device}").format(device=device)


def is_windows(root: Path) -> bool:
    return (root / "Windows" / "System32").is_dir() and (root / "Users").is_dir()


def mount(part: Partition) -> Path:
    """Mounts it read-only for the person (udisks); returns where."""
    if part.mountpoint:
        return Path(part.mountpoint)
    out = subprocess.run(
        ["udisksctl", "mount", "--no-user-interaction", "-b", part.device, "-o", "ro"],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        # Ask through polkit's dialog (an internal disk needs the administrator).
        out = subprocess.run(["udisksctl", "mount", "-b", part.device, "-o", "ro"],
                             capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(mount_error(out.stderr.strip(), part.device))
    # "Mounted /dev/sda3 at /run/media/alice/Windows"
    return Path(out.stdout.strip().rsplit(" at ", 1)[-1].rstrip("."))


def people(root: Path) -> list[str]:
    """The Windows accounts with a folder of their own."""
    users = root / "Users"
    return sorted(
        p.name for p in users.iterdir()
        if p.is_dir() and not p.is_symlink() and p.name.lower() not in NOT_PEOPLE
    ) if users.is_dir() else []


def xdg_dir(name: str, home: Path) -> Path:
    """This person's folder for an XDG user-dirs name (Documents, Pictures…)."""
    try:
        out = subprocess.run(["xdg-user-dir", name], capture_output=True, text=True).stdout.strip()
    except OSError:
        out = ""
    if out and Path(out) != home:
        return Path(out)
    fallback = {"DOWNLOAD": "Downloads"}.get(name, name.capitalize())
    return home / fallback


@dataclass
class Plan:
    copies: list[tuple[Path, Path]] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)  # already here
    size: int = 0


def plan(user_dir: Path, folders: list[str], home: Path, where=xdg_dir) -> Plan:
    """What copying `folders` of a Windows user would do. Never overwrites: a file
    already here (same place, same name) is skipped."""
    result = Plan()
    for folder in folders:
        src_root = user_dir / folder
        if not src_root.is_dir():
            continue
        dst_root = where(FOLDERS[folder], home)
        for dirpath, dirnames, filenames in os.walk(src_root):
            # Windows' hidden helpers (desktop.ini, Thumbs.db) are not the person's.
            dirnames[:] = [d for d in dirnames if not (Path(dirpath) / d).is_symlink()]
            for name in filenames:
                if name.lower() in ("desktop.ini", "thumbs.db"):
                    continue
                src = Path(dirpath) / name
                if src.is_symlink():
                    continue
                dst = dst_root / src.relative_to(src_root)
                if dst.exists():
                    result.skipped.append(dst)
                    continue
                result.copies.append((src, dst))
                try:
                    result.size += src.stat().st_size
                except OSError:
                    pass
    return result


def free_bytes(path: Path) -> int:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize


def copy(p: Plan, progress=lambda done, total, path: None) -> list[str]:
    """Copies the plan; returns the files that failed (with why)."""
    failed, done = [], 0
    for src, dst in p.copies:
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists():
                shutil.copy2(src, dst)
            done += dst.stat().st_size
        except OSError as e:
            failed.append(f"{src}: {e.strerror or e}")
        progress(done, p.size, dst)
    return failed


# ------------------------------------------------------------------ bookmarks

@dataclass
class Bookmark:
    title: str
    url: str
    folder: tuple[str, ...] = ()


def chromium_bookmarks(data: dict) -> list[Bookmark]:
    """A Chromium `Bookmarks` file's links, with their folders."""
    out = []

    def walk(node, path):
        if node.get("type") == "url" and node.get("url", "").startswith(("http:", "https:")):
            out.append(Bookmark(node.get("name") or node["url"], node["url"], path))
        elif node.get("type") == "folder":
            for child in node.get("children") or []:
                walk(child, path + (node.get("name") or "",))

    for key, root in (data.get("roots") or {}).items():
        if isinstance(root, dict):
            for child in root.get("children") or []:
                walk(child, (root.get("name") or key,))
    return out


def firefox_bookmarks(places: Path) -> list[Bookmark]:
    """A Firefox profile's bookmarks, from a copy of places.sqlite (the original
    may be read-only, or locked by a Firefox that crashed)."""
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        copy_path = Path(tmp) / "places.sqlite"
        shutil.copy2(places, copy_path)
        con = sqlite3.connect(f"file:{copy_path}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT b.title, p.url, parent.title FROM moz_bookmarks b "
                "JOIN moz_places p ON p.id = b.fk "
                "LEFT JOIN moz_bookmarks parent ON parent.id = b.parent "
                "WHERE b.type = 1"
            ).fetchall()
        finally:
            con.close()
    for title, url, parent in rows:
        if url and url.startswith(("http:", "https:")):
            out.append(Bookmark(title or url, url, (parent,) if parent else ()))
    return out


def all_bookmarks(user_dir: Path) -> dict[str, list[Bookmark]]:
    """Each browser's bookmarks for a Windows user, by browser name."""
    found: dict[str, list[Bookmark]] = {}
    local = user_dir / "AppData" / "Local"
    for browser, rel in CHROMIUM.items():
        for f in sorted((local / rel).glob("*/Bookmarks")) if (local / rel).is_dir() else []:
            try:
                found.setdefault(browser, []).extend(chromium_bookmarks(json.loads(f.read_text("utf-8"))))
            except (OSError, ValueError):
                continue
    profiles = user_dir / "AppData" / "Roaming" / "Mozilla" / "Firefox" / "Profiles"
    for places in sorted(profiles.glob("*/places.sqlite")) if profiles.is_dir() else []:
        try:
            found.setdefault("Firefox", []).extend(firefox_bookmarks(places))
        except (OSError, sqlite3.Error):
            continue
    return {k: v for k, v in found.items() if v}


def bookmarks_html(by_browser: dict[str, list[Bookmark]]) -> str:
    """The Netscape bookmark file every browser imports, a folder per browser."""
    e = html.escape
    lines = [
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
        "<TITLE>Bookmarks from Windows</TITLE>",
        "<H1>Bookmarks from Windows</H1>",
        "<DL><p>",
    ]
    for browser, marks in by_browser.items():
        lines.append(f"    <DT><H3>{e(browser)} (Windows)</H3>")
        lines.append("    <DL><p>")
        for m in marks:
            lines.append(f'        <DT><A HREF="{e(m.url, quote=True)}">{e(m.title)}</A>')
        lines.append("    </DL><p>")
    lines.append("</DL><p>")
    return "\n".join(lines) + "\n"
