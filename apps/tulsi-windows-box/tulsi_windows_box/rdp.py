"""FreeRDP 3 (the X11 client, xfreerdp): Windows programs as ordinary windows
(RemoteApp), or the whole Windows screen.

The arguments go in through `/args-from:stdin`, so the password never shows on a
command line. Windows sees only the folders the person shares (shares.py), each as
a drive for the session, which is how a downloaded setup.exe runs in place.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import PurePosixPath

from .shares import PathError  # noqa: F401  (re-exported: callers catch rdp.PathError)


@dataclass
class Target:
    program: str            # a Windows path, e.g. C:\\Program Files\\App\\app.exe
    name: str = ""
    cmd: str = ""


def wm_class(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "app"
    return f"tulsi-winbox-{slug}"


def args(port: int, username: str, password: str, target: Target | None,
         scale: int = 100, drives: list[str] | None = None) -> list[str]:
    """xfreerdp's arguments, one per line for /args-from:stdin (without the
    program name). target None: the whole Windows screen. DRIVES: the
    /drive: arguments of the folders Windows may see (shares.drive_args)."""
    out = [
        f"/v:127.0.0.1:{port}",
        f"/u:{username}",
        f"/p:{password}",
        "/cert:tofu",              # our own VM, re-made at install; trust it once
        *(drives or []),
        "+clipboard",
        "/sound:sys:pulse",
        "/microphone:sys:pulse",
        "+auto-reconnect",
    ]
    if scale and scale != 100:
        out.append(f"/scale-desktop:{scale}")
    if target is None:
        out += ["/dynamic-resolution", "/title:Windows Box", f"/wm-class:{wm_class('desktop')}"]
        return out
    for value in (target.program, target.name, target.cmd):
        if "," in value:
            raise PathError(f"{value}: FreeRDP can't pass a comma here")
    app = f"/app:program:{target.program}"
    if target.name:
        app += f",name:{target.name}"
    if target.cmd:
        app += f",cmd:{target.cmd}"
    out += [app, f"/wm-class:{wm_class(target.name or PurePosixPath(target.program.replace(chr(92), '/')).stem)}"]
    return out


def scale_factor() -> int:
    """The desktop's scale in percent, from GDK_SCALE or Xft.dpi (96 = 100%)."""
    try:
        gdk = int(os.environ.get("GDK_SCALE", "1"))
    except ValueError:
        gdk = 1
    if gdk > 1:
        return min(500, gdk * 100)
    try:
        res = subprocess.run(["xrdb", "-query"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return 100
    m = re.search(r"^Xft\.dpi:\s*(\d+)", res, re.M)
    if not m:
        return 100
    return max(100, min(500, round(int(m.group(1)) * 100 / 96)))
