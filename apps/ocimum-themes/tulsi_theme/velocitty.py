"""The palette as a Velocitty palette (Ocimum's terminal since ADR 0068).

Velocitty reads palettes from ~/.local/share/velocitty/palettes/<name>.palette, a
key file: a [Palette] section (used for both light and dark) with the text and
window colours, the 16 terminal colours (Color1-Color16, in the same order as
GNOME Terminal's palette, see terminal.ansi) and the colours tabs can be given.
The palette in use is the gsettings key org.x.velocitty palette
(/org/x/velocitty/palette in dconf).
"""

from __future__ import annotations

import os
from pathlib import Path

from . import run
from .palette import Palette
from .terminal import ansi

KEY = "/org/x/velocitty/palette"  # org.x.velocitty's palette key
NAME = "tulsios-theme"  # the file name, without .palette: one file of our own


def palette_file() -> Path:
    data = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(data) / "velocitty" / "palettes" / f"{NAME}.palette"


def text(p: Palette, name: str) -> str:
    colours = {
        "Foreground": p["foreground"],
        "Background": p["background"],
        "Titlebar": p["dark_background"],
        **{f"Color{i}": c for i, c in enumerate(ansi(p), 1)},
        # Tabs: root and remote sessions, and the colours a person can give a tab.
        "Admin": p["red"],
        "Remote": p["blue"],
        "Blue": p["blue"],
        "Turquoise": p["bright_cyan"],
        "Teal": p["cyan"],
        "Green": p["green"],
        "Red": p["red"],
        "Purple": p["magenta"],
        "Pink": p["bright_magenta"],
        "Orange": p["orange"],
        "Yellow": p["yellow"],
    }
    lines = ["[Palette]", f"Name=TulsiOS theme ({name})"]
    lines += [f"{key}={value}" for key, value in colours.items()]
    return "\n".join(lines) + "\n"


def apply(p: Palette, name: str) -> None:
    path = palette_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text(p, name))
    # dconf, as for GNOME Terminal: on NixOS Velocitty's schema is only in its own
    # wrapper's search path, so gsettings (outside it) doesn't know the key.
    if run.have("dconf"):
        run.run("dconf", "write", KEY, run.gvariant_str(NAME))


def reset() -> None:
    """Back to Velocitty's own palette, unless the person has picked another one since."""
    palette_file().unlink(missing_ok=True)
    if not run.have("dconf"):
        return
    if run.run("dconf", "read", KEY).strip().strip("'\"") in (NAME, ""):
        run.run("dconf", "reset", KEY)
