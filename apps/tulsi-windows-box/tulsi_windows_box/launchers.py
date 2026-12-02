"""Windows programs in TulsiOS's menus: apps.json (from tulsi-apps.ps1 in
Windows) becomes ~/.local/share/applications/tulsi-winbox-ID.desktop files, which
every desktop's menu shows (Ocimum, SonicDE, dwm's launcher)."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

PREFIX = "tulsi-winbox-"


@dataclass
class WinApp:
    id: str
    name: str
    program: str
    args: str = ""
    icon: str = ""      # relative to the apps folder


def parse(text: str) -> list[WinApp]:
    """apps.json as tulsi-apps.ps1 writes it. Bad entries are skipped."""
    data = json.loads(text.lstrip("﻿"))
    raw = data.get("apps", []) if isinstance(data, dict) else []
    if isinstance(raw, dict):       # PowerShell 5 turns a one-item array into an object
        raw = [raw]
    out, seen = [], set()
    for a in raw:
        if not isinstance(a, dict):
            continue
        ident = re.sub(r"[^a-z0-9-]", "", str(a.get("id", "")).lower())
        name = str(a.get("name", "")).strip()
        program = str(a.get("program", "")).strip()
        if not ident or not name or not program or ident in seen:
            continue
        seen.add(ident)
        out.append(WinApp(ident, name, program, str(a.get("args") or ""), str(a.get("icon") or "")))
    return sorted(out, key=lambda a: a.name.lower())


def load(apps_dir: Path) -> list[WinApp]:
    try:
        return parse((apps_dir / "apps.json").read_text("utf-8"))
    except (OSError, ValueError):
        return []


def find(apps_dir: Path, ident: str) -> WinApp | None:
    return next((a for a in load(apps_dir) if a.id == ident), None)


def applications_dir() -> Path:
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return Path(data) / "applications"


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", " ")


def desktop_entry(app: WinApp, apps_dir: Path) -> str:
    icon = str(apps_dir / app.icon) if app.icon else "computer"
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={_escape(app.name)}\n"
        "Comment=A Windows program, in Windows Box\n"
        f"Exec=tulsi-windows-box --run {app.id}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "Categories=WindowsBox;\n"
        f"StartupWMClass={PREFIX}{app.id}\n"
        "X-Tulsi-WindowsBox=true\n"
    )


def installed(dest: Path | None = None) -> set[str]:
    dest = dest or applications_dir()
    return {p.name[len(PREFIX):-len(".desktop")] for p in dest.glob(f"{PREFIX}*.desktop")}


def add(app: WinApp, apps_dir: Path, dest: Path | None = None) -> Path:
    dest = dest or applications_dir()
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / f"{PREFIX}{app.id}.desktop"
    path.write_text(desktop_entry(app, apps_dir))
    return path


def remove(ident: str, dest: Path | None = None) -> None:
    dest = dest or applications_dir()
    (dest / f"{PREFIX}{ident}.desktop").unlink(missing_ok=True)


def remove_all(dest: Path | None = None) -> None:
    for ident in installed(dest):
        remove(ident, dest)
