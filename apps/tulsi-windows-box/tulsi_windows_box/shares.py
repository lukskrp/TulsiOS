"""What Windows sees of this computer while a Windows program is open.

By default only the folders the person chose (Documents, Downloads, Pictures and
Desktop to start with); or, if they say so, the whole home folder. Each is a
FreeRDP drive (`/drive:NAME,PATH`), in Windows as \\\\tsclient\\NAME and under
This PC. Two more are always there:
  WindowsBox  ~/Downloads/Windows Box: files opened with Windows Box from a folder
              Windows can't see are copied here first;
  TulsiBox    Windows Box's own folder for the program list (apps.json).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from tulsi_i18n import _

DEFAULT_FOLDERS = ("Documents", "Downloads", "Pictures", "Desktop")
INBOX_NAME = "WindowsBox"
APPS_NAME = "TulsiBox"


class PathError(ValueError):
    pass


@dataclass(frozen=True)
class Share:
    name: str       # the drive's name in Windows
    path: str       # the folder on this computer


def default_folders(home: str) -> list[str]:
    return [os.path.join(home, d) for d in DEFAULT_FOLDERS]


def inbox(home: str) -> str:
    return os.path.join(home, "Downloads", "Windows Box")


def usable(path: str) -> str | None:
    """Why PATH can't be shared, or None. FreeRDP separates its settings with
    commas, so a folder with one in its path can't be a drive."""
    if "," in path:
        return _("Its path has a comma, which Windows Box can't pass to Windows. Rename it first.")
    if not os.path.isdir(path):
        return _("It isn't a folder.")
    return None


def _name(path: str, taken: set[str]) -> str:
    base = re.sub(r"[^A-Za-z0-9 _.-]+", "", PurePosixPath(path).name).strip() or "Folder"
    name, n = base, 2
    while name.lower() in taken:
        name, n = f"{base} {n}", n + 1
    taken.add(name.lower())
    return name


def shares(home: str, share_home: bool, folders: list[str], apps_dir: str) -> list[Share]:
    """The drives for a session, in order. Folders that are gone are left out."""
    taken = {INBOX_NAME.lower(), APPS_NAME.lower()}
    out: list[Share] = []
    if share_home:
        taken.add("home")
        out.append(Share("home", home))
    else:
        for folder in folders:
            folder = os.path.normpath(os.path.expanduser(folder))
            if usable(folder) is None and folder not in (s.path for s in out):
                out.append(Share(_name(folder, taken), folder))
    out.append(Share(INBOX_NAME, inbox(home)))
    out.append(Share(APPS_NAME, apps_dir))
    return out


def drive_args(found: list[Share]) -> list[str]:
    return [f"/drive:{s.name},{s.path}" for s in found]


def windows_path(path: str, found: list[Share]) -> str:
    """PATH as Windows sees it during a session: \\\\tsclient\\NAME\\rest, through
    the innermost share holding it. PathError if no share does."""
    p = PurePosixPath(os.path.normpath(path))
    best: tuple[int, Share, PurePosixPath] | None = None
    for s in found:
        try:
            rel = p.relative_to(PurePosixPath(os.path.normpath(s.path)))
        except ValueError:
            continue
        depth = len(PurePosixPath(s.path).parts)
        if best is None or depth > best[0]:
            best = (depth, s, rel)
    if best is None:
        raise PathError(f"{path} isn't in a folder Windows can see")
    _unused, share, rel = best
    if "," in str(rel):
        raise PathError(f"{path}: rename it without commas first")
    return "\\\\tsclient\\" + "\\".join((share.name, *rel.parts))


def ensure(found: list[Share]) -> None:
    """The always-there folders exist (FreeRDP skips a drive whose folder doesn't)."""
    for s in found:
        if s.name in (INBOX_NAME, APPS_NAME):
            Path(s.path).mkdir(parents=True, exist_ok=True)
