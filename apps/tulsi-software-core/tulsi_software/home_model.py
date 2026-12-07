"""The home system (ADR 0064) for the Software Center, free of GTK for tests: what's
installed in ~/.local/system, what Arch Linux and the AUR have, and the tulsi-home
commands. The work is tulsi-home's; the windows only show it and run it."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field

from tulsi_i18n import _, ngettext

# Shown wherever the home system offers software: it isn't TulsiOS's.
NOT_CHECKED = _("Not checked by TulsiOS")
INTRO = _(
    "Software just for you, from Arch Linux and the AUR, installed in your home folder "
    "(~/.local/system). TulsiOS doesn't check it, and doesn't depend on it; every change "
    "can be rolled back."
)
AUR_WARNING = _(
    "AUR packages are written by anyone, and TulsiOS hasn't checked this one. Its "
    "PKGBUILD runs as you while it is built, so it can do anything you can. Look at "
    "where it downloads from (source=) and what it runs."
)
FIRST_TIME = _(
    "The first time, TulsiOS sets up your home system: it downloads Arch Linux "
    "(about 200 MB; about 600 MB on disk)."
)
BUILD_TOOLS = "Building it needs Arch's build tools first (about 700 MB, once)."


@dataclass
class HomePackage:
    name: str
    version: str
    source: str                      # arch, aur, folder, deb, rpm
    apps: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)

    @property
    def where(self) -> str:
        return {"arch": "Arch Linux", "aur": "the AUR", "folder": _("your PKGBUILD"),
                "deb": _("a .deb file"), "rpm": _("an .rpm file")}.get(self.source, self.source)


def program() -> str | None:
    found = shutil.which("tulsi-home")
    if found:
        return found
    system = "/run/current-system/sw/bin/tulsi-home"
    return system if os.path.exists(system) else None


def is_set_up(home: str | None = None) -> bool:
    home = home or os.path.expanduser("~")
    return os.path.exists(os.path.join(home, ".local", "system", "usr", "bin", "pacman"))


def command(action: str, *args: str, prog: str | None = None) -> list[str]:
    return [prog or program() or "tulsi-home", action, *args]


def run(argv: list[str]) -> tuple[bool, str, str]:
    out = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return out.returncode == 0, out.stdout, out.stderr


def parse_list(text: str) -> list[HomePackage]:
    data = json.loads(text or "{}")
    return [HomePackage(r["name"], r["version"], r.get("from", "arch"),
                        list(r.get("exports", {}).get("desktop", [])),
                        list(r.get("exports", {}).get("bin", [])))
            for r in data.get("packages", [])]


def installed(prog: str | None = None) -> list[HomePackage]:
    prog = prog or program()
    if not prog or not is_set_up():
        return []
    ok, out, _err = run([prog, "list", "--json"])
    try:
        return parse_list(out) if ok else []
    except (ValueError, KeyError):
        return []


def parse_search(text: str, limit: int = 0) -> list[dict]:
    """Arch's results first (signed and checked by Arch), then the AUR's by popularity."""
    data = json.loads(text or "{}")
    rows = [dict(r, **{"from": "arch"}) for r in data.get("arch", [])]
    rows += [dict(r, **{"from": "aur"}) for r in data.get("aur", [])]
    return rows[:limit] if limit else rows


def search(query: str, limit: int = 0, prog: str | None = None) -> list[dict]:
    prog = prog or program()
    if not prog or len(query.strip()) < 2:
        return []
    ok, out, _err = run([prog, "search", query.strip(), "--json"])
    try:
        return parse_search(out, limit) if ok else []
    except ValueError:
        return []


def find(names: list[str], prog: str | None = None) -> list[dict] | None:
    """Exact names in Arch Linux or the AUR; None if they couldn't be asked."""
    prog = prog or program()
    names = [n for n in names if n]
    if not prog or not names:
        return [] if prog else None
    ok, out, _err = run([prog, "find", *names])
    if not ok:
        return None
    try:
        return json.loads(out).get("found", [])
    except ValueError:
        return None


def describe(row: dict) -> str:
    """One line on where a result comes from."""
    if row.get("from") == "arch":
        return f"Arch Linux ({row['repo']})" if row.get("repo") else "Arch Linux"
    votes = row.get("votes")
    flag = _(", flagged out of date") if row.get("outOfDate") else ""
    return _("the AUR ({votes} votes{flag})").format(votes=votes, flag=flag) if votes is not None else "the AUR"


def needs_review(plan: dict) -> list[dict]:
    """The PKGBUILDs to show before anything is built: the AUR's (one's own folder
    is the person's already)."""
    return [b for b in plan.get("builds", []) if b.get("from") == "aur"]


def run_command(plan: dict, prog: str | None = None) -> list[str]:
    """`install` (or `update`) for exactly what the person looked at (the AUR
    commits reviewed)."""
    if plan.get("update"):
        argv = command("update", prog=prog)
    else:
        argv = command("install", *plan.get("targets", []), prog=prog)
    reviewed = [f"{b['base']}@{b['commit']}" for b in needs_review(plan)]
    if reviewed:
        argv.append("--reviewed=" + ",".join(reviewed))
    return argv


def summary(plan: dict) -> str:
    """What installing will do, in a sentence or three."""
    parts = []
    if plan.get("repo"):
        parts.append(_("From Arch Linux: {list}.").format(list=", ".join(plan["repo"])))
    aur = [b for b in plan.get("builds", []) if b.get("from") == "aur"]
    own = [b for b in plan.get("builds", []) if b.get("from") == "folder"]
    asked = [b["base"] for b in aur if b.get("explicit")]
    deps = [b["base"] for b in aur if not b.get("explicit")]
    if asked:
        parts.append(_("Built from the AUR: {list}").format(list=", ".join(asked))
                     + (_(" (and {deps}, which it needs)").format(deps=", ".join(deps)) if deps else "") + ".")
    elif deps:
        parts.append(_("Built from the AUR, as dependencies: {list}.").format(list=", ".join(deps)))
    if own:
        parts.append(_("Built from your PKGBUILD: {list}.").format(list=", ".join(b["base"] for b in own)))
    for b in plan.get("builds", []):
        if b.get("from") in ("deb", "rpm"):
            parts.append(_("Made into an Arch package from {file} ({base}); what it needs comes from Arch Linux. "
                           "Its own install scripts aren't run.").format(
                file=os.path.basename(b.get("file", "")) or _("the file"), base=b["base"]))
    if plan.get("dependencies"):
        parts.append(ngettext("Plus {count} package from Arch Linux they need.",
                              "Plus {count} packages from Arch Linux they need.",
                              len(plan["dependencies"])).format(count=len(plan["dependencies"])))
    if plan.get("buildTools"):
        parts.append(_("Building it needs Arch's build tools first (about 700 MB, once)."))
    return " ".join(parts) or _("Nothing to install: it's there already.")


FILE_KINDS = (".deb", ".rpm")


def missing(plan: dict) -> list[str]:
    """Libraries a .deb's or .rpm's programs need that Arch Linux doesn't have."""
    return sorted({m for b in plan.get("builds", []) for m in b.get("missing", [])})


def is_package_file(path: str) -> bool:
    """A .deb or .rpm the home system can make an Arch package of."""
    return path.lower().endswith(FILE_KINDS) and os.path.isfile(path)


def parse_generations(text: str) -> tuple[str, list[dict]]:
    data = json.loads(text or "{}")
    return data.get("kind", "none"), list(data.get("generations", []))


def parse_check(text: str) -> list[str]:
    data = json.loads(text or "{}")
    return list(data.get("repo", [])) + list(data.get("aur", []))
