"""Exports (ADR 0064): the home system's programs in the menu and on PATH.

A package's .desktop files are copied to ~/.local/share/applications as
`tulsi-home-NAME.desktop`, their Exec lines run through `tulsi-home run`, and their
icons point into ~/.local/system. Its commands get small scripts in ~/.local/bin,
unless TulsiOS already has a command of that name: the system's stays the one used.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from . import core

DESKTOP_KEY = "X-TulsiHome-Package"
PREFIX = "tulsi-home-"


def find_icon(root: Path, name: str) -> str | None:
    """The best icon file in the home system for icon name `name`."""
    if not name or "/" in name:
        return None
    share = root / "usr" / "share"
    hicolor = share / "icons" / "hicolor"
    svg = hicolor / "scalable" / "apps" / f"{name}.svg"
    if svg.exists():
        return str(svg)
    best: tuple[int, Path] | None = None
    if hicolor.is_dir():
        for d in hicolor.iterdir():
            m = re.fullmatch(r"(\d+)x\d+(?:@\d+)?", d.name)
            f = d / "apps" / f"{name}.png"
            if m and f.exists() and (best is None or int(m.group(1)) > best[0]):
                best = (int(m.group(1)), f)
    if best:
        return str(best[1])
    for ext in ("svg", "png", "xpm"):
        f = share / "pixmaps" / f"{name}.{ext}"
        if f.exists():
            return str(f)
    return None


def rewrite_desktop(text: str, package: str, root: Path, self_cmd: str | None = None) -> str:
    """A .desktop file from the home system, made to start there."""
    self_cmd = self_cmd or core.SELF
    out = []
    for line in text.splitlines():
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key == "Exec":
            line = f"Exec={self_cmd} run -- {line.split('=', 1)[1].strip()}"
        elif key in ("TryExec", "DBusActivatable"):
            continue  # the host can't find or D-Bus-start what's in the home system
        elif key == "Icon":
            icon = find_icon(root, line.split("=", 1)[1].strip())
            if icon:
                line = f"Icon={icon}"
        out.append(line)
        if line.strip() == "[Desktop Entry]":
            out.append(f"{DESKTOP_KEY}={package}")
    return "\n".join(out) + "\n"


def bin_script(package: str, command: str, self_cmd: str | None = None) -> str:
    self_cmd = self_cmd or core.SELF
    return (f"#!/bin/sh\n# {core.MARK}: {command} from {package}, in your home system\n"
            f'exec {self_cmd} run -- /usr/bin/{command} "$@"\n')


def ours(path: Path) -> bool:
    try:
        return core.MARK in path.read_text(errors="replace")[:300]
    except OSError:
        return False


def shadows_system(command: str, p: core.Paths) -> bool:
    """Whether TulsiOS (or anything else on PATH) already has `command`."""
    return shutil.which(command, path=os.pathsep.join(core.host_path(os.environ, p))) is not None


def export(p: core.Paths, package: str, files: list[str], commands: bool = True) -> dict:
    """Exports `package`'s apps (and commands): {"desktop": […], "bin": […], "skipped": […]}."""
    root = p.root
    result: dict[str, list[str]] = {"desktop": [], "bin": [], "skipped": []}
    for f in files:
        if f.startswith("/usr/share/applications/") and f.endswith(".desktop"):
            src = root / f.lstrip("/")
            try:
                text = src.read_text(errors="replace")
            except OSError:
                continue
            p.applications.mkdir(parents=True, exist_ok=True)
            name = PREFIX + Path(f).name
            (p.applications / name).write_text(rewrite_desktop(text, package, root))
            result["desktop"].append(name)
        elif commands and re.fullmatch(r"/usr/bin/[^/]+", f):
            command = f.rsplit("/", 1)[1]
            target = p.bin / command
            if shadows_system(command, p) or (target.exists() and not ours(target)):
                result["skipped"].append(command)
                continue
            p.bin.mkdir(parents=True, exist_ok=True)
            target.write_text(bin_script(package, command))
            target.chmod(0o755)
            result["bin"].append(command)
    refresh_menus(p)
    return result


def unexport(p: core.Paths, record: dict) -> None:
    for name in record.get("desktop", []):
        f = p.applications / name
        if f.name.startswith(PREFIX):
            f.unlink(missing_ok=True)
    for command in record.get("bin", []):
        f = p.bin / command
        if ours(f):
            f.unlink(missing_ok=True)
    refresh_menus(p)


def refresh_menus(p: core.Paths) -> None:
    tool = shutil.which("update-desktop-database")
    if tool and p.applications.is_dir():
        subprocess.run([tool, str(p.applications)], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
