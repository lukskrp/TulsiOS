"""Recipes in tulsi-adopt (ADR 0018): package a download from a tested template,
without a model, when TulsiOS has nothing for it.

`tulsi recipe plan FILE` says which recipe fits and suggests answers; the person
confirms a few of them; `tulsi recipe build FILE …` builds and tries the package
(its log is shown as it runs); the Software Center installs it as a local package,
with its usual confirmation and Undo. When a recipe cannot help, or fails, the
Assistant can take over, given what the recipe learned.

Which way to use when nothing matches is remembered in
~/.config/tulsi/packaging.json ({"whenNoPackage": "ask" | "recipe" | "assistant" |
"home"}), which Starah's window also sets.

This is the toolkit-free part, shared with SonicDE's Qt wizard (ADR 0066). "home": install Arch Linux's or the AUR's
package just for the person, in their home system (ADR 0064), when there is one.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

CHOICES = ("ask", "recipe", "assistant", "home")
MAX_LOG_LINES = 2000


def packaging_file() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "tulsi", "packaging.json")


def packaging_default() -> str:
    """What to do when TulsiOS has no package: ask, recipe or assistant."""
    try:
        with open(packaging_file(), encoding="utf-8") as f:
            choice = json.load(f).get("whenNoPackage", "ask")
    except (OSError, ValueError, AttributeError):
        return "ask"
    return choice if choice in CHOICES else "ask"


def save_packaging_default(choice: str) -> None:
    if choice not in CHOICES:
        raise ValueError(choice)
    path = packaging_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data: dict = {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    data["whenNoPackage"] = choice
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def keep_sources_default() -> bool:
    """Keep downloads that local packages are built from (the last choice; on at first)."""
    try:
        with open(packaging_file(), encoding="utf-8") as f:
            return bool(json.load(f).get("keepSources", True))
    except (OSError, ValueError, AttributeError):
        return True


def save_keep_sources_default(keep: bool) -> None:
    path = packaging_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data: dict = {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    data["keepSources"] = bool(keep)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def size_text(path: str) -> str:
    try:
        size = os.path.getsize(path)
    except OSError:
        return ""
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024
    return ""


def assistant_state(keyring_has_key=lambda: False) -> tuple[bool, bool]:
    """(the Assistant is installed, it has a model to work with). `keyring_has_key`:
    whether the keyring holds its API key (each front end asks it its own way)."""
    installed = shutil.which("ocimum-assistant") is not None
    if not installed:
        return False, False
    ready = bool(os.environ.get("OCIMUM_ASSISTANT_PROVIDER") or os.environ.get("ANTHROPIC_API_KEY")
                 or keyring_has_key())
    return True, ready


def recipe_plan(path: str) -> dict:
    """`tulsi recipe plan PATH`; {} when it cannot be run."""
    tulsi = shutil.which("tulsi")
    if not tulsi or not path or not os.path.isfile(path):
        return {}
    try:
        out = subprocess.run([tulsi, "recipe", "plan", path], check=True, capture_output=True,
                             text=True, timeout=120).stdout
        return json.loads(out)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        print(f"tulsi-adopt: no recipe plan for {path}: {e}", file=sys.stderr, flush=True)
        return {}


def build_command(path: str, answers: dict) -> list[str]:
    cmd = [shutil.which("tulsi") or "tulsi", "recipe", "build", path,
           "--name", answers["name"], "--version", answers["version"] or "0"]
    if answers.get("program"):
        cmd += ["--program", answers["program"]]
    if answers.get("description"):
        cmd += ["--description", answers["description"]]
    cmd.append("--unfree" if answers.get("unfree") else "--free")
    cmd.append("--menu" if answers.get("menu") else "--no-menu")
    cmd.append("--keep-source" if answers.get("keep_source", True) else "--no-keep-source")
    return cmd


def local_ops(outcome: dict, unfree: bool) -> list[dict]:
    """The tulsid ops that install a built recipe as a local package."""
    ops = []
    if unfree:
        # A person accepts the licence of software made on this computer (ADR 0012).
        ops.append({"op": "acceptLicense", "name": outcome["name"]})
    ops.append({
        "op": "addLocalPackage",
        "name": outcome["name"],
        "expression": outcome["expression"],
        "version": outcome.get("version", ""),
        "description": outcome.get("description", ""),
        "origin": outcome.get("origin", ""),
        "keepSource": bool(outcome.get("keepSource", True)),
    })
    return ops


def edit_command(outcome: dict) -> list[str]:
    """Opens a failed recipe's draft in the Nix Editor (ADR 0019); [] without one."""
    draft = outcome.get("draft") or ""
    editor = shutil.which("ocimum-nix-editor")
    if not editor or not draft or not os.path.isfile(draft):
        return []
    return [editor, "--draft", os.path.dirname(draft)]


def failure_prompt(file: str, plan: dict, outcome: dict) -> str:
    """What the Assistant gets when a recipe failed: the draft and the build log."""
    parts = [
        f"Please package \"{outcome.get('name') or plan.get('name')}\" for TulsiOS from "
        f"{os.path.basename(file)}.",
        f"TulsiOS's recipe \"{plan.get('title', '')}\" could not finish: {outcome.get('error', '')}",
    ]
    if outcome.get("draft"):
        parts.append(f"Its draft is {outcome['draft']}:\n{outcome.get('expression', '')}")
    if outcome.get("logTail"):
        parts.append(f"The end of the build log:\n{outcome['logTail']}")
    return "\n\n".join(parts)
