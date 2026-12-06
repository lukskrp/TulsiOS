"""Trying a package without installing it (ADR 0057), free of any toolkit: the nix
command that fetches it, where it landed, and how to run it. Both `tulsi-try`
windows (GTK and Qt) use these.

The package comes from the system's own nixpkgs (the `nixpkgs` flake registry entry
NixOS pins to the system's source), so it is the version Install would give.
`TULSI_TRY_NIX` replaces the `nix` command (tests).
"""

from __future__ import annotations

import os
import shlex
import shutil
from pathlib import Path

# Terminals of the TulsiOS desktops (Ocimum, SonicDE, dwm), then the usual.
TERMINALS = (
    ("velocitty", ["--new-window", "--"]),
    ("gnome-terminal", ["--"]),
    ("konsole", ["-e"]),
    ("st", ["-e"]),
    ("xterm", ["-e"]),
)


def build_command(attr: str, nix: str | None = None) -> list[str]:
    """Fetches (or builds) `attr` and prints its store path; links nothing."""
    nix = nix or os.environ.get("TULSI_TRY_NIX") or "nix"
    return [
        nix, "--extra-experimental-features", "nix-command flakes",
        "build", "--no-link", "--print-out-paths", f"nixpkgs#{attr}",
    ]


def store_path(output: str) -> Path | None:
    """The package's store path from `nix build --print-out-paths` (the first
    output, the one with the programs)."""
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("/nix/store/"):
            return Path(line)
    return None


def has_window(out: Path) -> bool:
    """A package with a menu entry is a desktop app; otherwise a terminal program."""
    apps = out / "share" / "applications"
    return apps.is_dir() and any(p.suffix == ".desktop" for p in apps.iterdir())


def run_command(out: Path, program: str, which=shutil.which) -> list[str] | None:
    """How to run it: directly, or in a terminal that waits for Enter at the end."""
    exe = out / "bin" / program
    if has_window(out):
        return [str(exe)]
    shell = f"{shlex.quote(str(exe))}; echo; read -r -p 'Press Enter to close. ' _"
    for terminal, args in TERMINALS:
        if which(terminal):
            return [terminal, *args, "bash", "-c", shell]
    return None
