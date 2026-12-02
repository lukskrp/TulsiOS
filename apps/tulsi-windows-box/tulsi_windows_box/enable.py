"""Turning Windows Box on for the computer: `tulsi.windowsBox.enable = true;` in
TulsiOS's configuration.nix through `tulsi config` (it asks for an administrator's
password, and History can undo it). The same way the Welcome window turns on the
codecs (ADR 0035)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .config import SETTING

COMMENT = "Windows Box: a Windows virtual machine for programs Bottles can't run (ADR 0060)."
SUMMARY = "Turn on Windows Box"


def with_setting(config: str, value: bool = True, setting: str = SETTING,
                 comment: str = COMMENT) -> str:
    """configuration.nix with `SETTING = VALUE;`, changing the line if there is
    one, else adding it before the final `}`."""
    line = f"{setting} = {'true' if value else 'false'};"
    pattern = re.compile(rf"^(\s*){re.escape(setting)}\s*=\s*\w+\s*;", re.M)
    if pattern.search(config):
        return pattern.sub(lambda m: m.group(1) + line, config, count=1)
    if not config.strip():
        return "{ config, lib, pkgs, ... }:\n{\n  " + line + "\n}\n"
    end = config.rstrip().rfind("}")
    if end < 0:
        raise ValueError("configuration.nix has no closing brace")
    head = config[:end].rstrip("\n")
    return head + f"\n\n  # {comment}\n  " + line + "\n" + config[end:].rstrip() + "\n"


def turn_on() -> tuple[bool, str]:
    show = subprocess.run(["tulsi", "config", "show"], capture_output=True, text=True)
    if show.returncode != 0:
        return False, show.stderr.strip() or "tulsi config show failed"
    new = with_setting(show.stdout, True)
    cache = Path(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")) / "tulsi"
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / "windows-box-configuration.nix"
    path.write_text(new)
    applied = subprocess.run(
        ["tulsi", "-q", "config", "apply", str(path), "--summary", SUMMARY],
        capture_output=True, text=True,
    )
    return applied.returncode == 0, (applied.stdout + applied.stderr).strip()
