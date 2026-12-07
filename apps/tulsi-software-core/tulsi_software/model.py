"""View-model logic for the Software Center.

Deliberately free of GTK and D-Bus so it can be unit tested anywhere.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from tulsi_i18n import _, ngettext

MIN_QUERY_LENGTH = 2
MAX_RESULTS = 200
MAX_LOG_LINES = 2000


def _donations() -> dict:
    import json
    from importlib import resources

    try:
        data = json.loads(
            resources.files(__package__).joinpath("donations.json").read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if not k.startswith("_")}


DONATIONS = _donations()
# Variants of one project share its donation page.
_VARIANT_SUFFIXES = ("-unwrapped", "-stable", "-still", "-fresh", "-qt6", "-qt")


def donation(package: "Package") -> dict | None:
    """{url, who} of the project behind a package, if it asks for donations."""
    for name in (package.pname, package.attr.rsplit(".", 1)[-1]):
        name = (name or "").lower()
        while name and name not in DONATIONS:
            stripped = next((name[: -len(x)] for x in _VARIANT_SUFFIXES if name.endswith(x)), None)
            if stripped is None:
                break
            name = stripped
        if name in DONATIONS:
            return DONATIONS[name]
    return None


@dataclass
class Package:
    attr: str
    pname: str = ""
    version: str = ""
    description: str = ""
    unfree: bool = False
    installed: bool = False
    # Unfree agents on tulsid's allow-list: the licence to accept before installing.
    license_name: str = ""
    license_url: str = ""
    license_accepted: bool = False
    # Made on this computer (a local package), and where it came from.
    local: bool = False
    origin: str = ""
    # The program it runs as (meta.mainProgram), for Try (ADR 0057).
    main_program: str = ""

    @classmethod
    def from_json(cls, data: dict) -> "Package":
        return cls(
            attr=data["attr"],
            pname=data.get("pname") or "",
            version=data.get("version") or "",
            description=data.get("description") or "",
            unfree=bool(data.get("unfree")),
            installed=bool(data.get("installed")),
            license_name=(data.get("license") or {}).get("name", ""),
            license_url=(data.get("license") or {}).get("url", ""),
            license_accepted=bool(data.get("license_accepted")),
            local=bool(data.get("local")),
            origin=data.get("origin") or "",
            main_program=data.get("mainProgram") or "",
        )

    @property
    def can_try(self) -> bool:
        """Free, from nixpkgs, not installed, and says which program to run (ADR 0057).
        Unfree packages keep their licence step: they are installed, not tried."""
        return bool(self.main_program) and not (self.installed or self.unfree or self.local)

    @property
    def needs_license(self) -> bool:
        """An allow-listed unfree package whose licence nobody accepted yet."""
        return bool(self.license_name) and not self.license_accepted

    @property
    def title(self) -> str:
        return self.pname or self.attr

    @property
    def subtitle(self) -> str:
        """Version, plus the attribute when it differs from the name."""
        parts = []
        if self.version:
            parts.append(self.version)
        if self.attr != self.title:
            parts.append(self.attr)
        if self.unfree:
            parts.append(_("unfree"))
        if self.local:
            parts.append(_("made on this computer"))
        return " · ".join(parts)


def normalize_query(text: str) -> str | None:
    """Collapses whitespace; returns None when the query is too short to search."""
    query = " ".join(text.split())
    return query if len(query) >= MIN_QUERY_LENGTH else None


def ops_install(attr: str, accept_license: bool = False) -> list[dict]:
    ops = [{"op": "addPackage", "name": attr}]
    if accept_license:
        ops.insert(0, {"op": "acceptLicense", "name": attr})
    return ops


def ops_remove(attr: str) -> list[dict]:
    return [{"op": "removePackage", "name": attr}]


def ops_remove_extension(browser: str, ext_id: str) -> list[dict]:
    return [{"op": "removeExtension", "browser": browser, "id": ext_id}]


def ops_add_extension(browser: str, ext_id: str) -> list[dict]:
    return [{"op": "addExtension", "browser": browser, "id": ext_id}]


def ops_keep_source(name: str, keep: bool) -> list[dict]:
    return [{"op": "keepSource", "name": name, "keep": keep}]


def ops_enable_service(name: str) -> list[dict]:
    return [{"op": "setService", "name": name, "enable": True}]


BROWSER_TITLES = {"firefox": "Firefox", "chromium": "Chromium, Chrome and Brave"}


def extensions_of(state: dict) -> list[tuple[str, str]]:
    """(browser, id) pairs from a state.json dict, Firefox first."""
    exts = state.get("browserExtensions") or {}
    return [(b, i) for b in ("firefox", "chromium") for i in sorted(exts.get(b) or [])]


_CHANGE_WORDS = {
    ("+", "licence accepted:"): _("Accept the licence of"),
    ("+", "local package"): _("Add the package made on this computer:"),
    ("-", "local package"): _("Remove the package made on this computer:"),
    ("+", "kept download:"): _("Keep the downloaded file of"),
    ("-", "kept download:"): _("Stop keeping the downloaded file of"),
    ("+", "package"): _("Install"),
    ("-", "package"): _("Remove"),
    ("+", "firefox extension"): _("Add Firefox extension"),
    ("-", "firefox extension"): _("Remove Firefox extension"),
    ("+", "chromium extension"): _("Add Chromium extension"),
    ("-", "chromium extension"): _("Remove Chromium extension"),
}


def describe_change(line: str) -> str:
    """Turns a tulsid plan line ("+ package vlc") into a sentence ("Install vlc")."""
    sign, _unused, rest = line.partition(" ")
    for (want_sign, kind), verb in _CHANGE_WORDS.items():
        if sign == want_sign and rest.startswith(kind + " "):
            return f"{verb} {rest[len(kind) + 1:]}"
    if sign in "+-" and rest.startswith("service "):
        name, _unused, what = rest[len("service "):].partition(" ")
        verb = {"enabled": _("Enable"), "disabled": _("Disable")}.get(what, _("Stop managing"))
        return _("{verb} service {name}").format(verb=verb, name=name)
    return line


def history_title(summary: str) -> str:
    """'tulsi: undo install cowsay' -> 'Undo: install cowsay'."""
    text = summary.removeprefix("tulsi: ")
    if text.startswith("undo "):
        return _("Undo: ") + text[len("undo "):]
    return text[:1].upper() + text[1:]


def history_by(by: str) -> str:
    """Who made a change: 'starah-assistant' -> 'by the Assistant', 'alice' -> 'by alice'."""
    if not by:
        return ""
    if by == "starah-assistant":
        return _("by the Assistant")
    if by.startswith("starah-"):
        return _("by agent {name}").format(name=by.removeprefix("starah-"))
    if by == "root":
        return _("by the system")
    return _("by {who}").format(who=by)


def done_text(label: str) -> str:
    """'Installing vlc' -> 'vlc was installed.'"""
    verb, _unused, rest = label.partition(" ")
    past = {"Installing": _("installed"), "Removing": _("removed"), "Adding": _("added"),
            "Enabling": _("turned on")}.get(verb)
    if past and rest:
        return _("{name} was {state}.").format(name=rest, state=past)
    if verb == "Undoing":
        return _("The change was undone.")
    if verb == "Upgrading":
        return _("TulsiOS was upgraded. Restart the computer to finish.")
    return _("Done.")


def upgrade_status(info: dict) -> tuple[str, str, bool]:
    """The Updates page for a CheckUpgrade reply: (title, detail, can upgrade)."""
    current = info.get("currentVersion") or _("unknown")
    if not info.get("following"):
        return (
            _("TulsiOS {version}").format(version=current),
            _("This system uses a local copy of TulsiOS, so there are no releases to "
            "upgrade to."),
            False,
        )
    if info.get("error"):
        return (
            _("TulsiOS {version}").format(version=current),
            _("Could not check for a newer release. Check the network connection and try "
            "again.\n({error})").format(error=info["error"]),
            False,
        )
    if info.get("available"):
        new = info.get("availableVersion") or _("a newer version")
        if new == current:
            detail = _("A newer build of TulsiOS {version} is available, with fixes.").format(version=current)
        else:
            detail = _("TulsiOS {new} is available. You have {current}.").format(new=new, current=current)
        return (
            _("TulsiOS {version} is available").format(version=new),
            detail + _(" Your apps, files and settings stay as they are, and you can "
            "undo the upgrade in History."),
            True,
        )
    return (_("TulsiOS {version}").format(version=current), _("This is the newest release."), False)


def relative_time(timestamp: int, now: float | None = None) -> str:
    now = time.time() if now is None else now
    seconds = max(0, int(now - timestamp))
    if seconds < 60:
        return _("just now")
    minutes = seconds // 60
    if minutes < 60:
        return ngettext("{count} minute ago", "{count} minutes ago", minutes).format(count=minutes)
    hours = minutes // 60
    if hours < 24:
        return ngettext("{count} hour ago", "{count} hours ago", hours).format(count=hours)
    days = hours // 24
    if days == 1:
        return _("yesterday")
    if days < 7:
        return ngettext("{count} day ago", "{count} days ago", days).format(count=days)
    return time.strftime("%Y-%m-%d", time.localtime(timestamp))


@dataclass
class JobTracker:
    """Follows the one change this window started.

    tulsid may emit Progress/Finished for a job before the Apply reply that
    carries its id arrives, so signals are buffered while a start is pending.
    """

    job: int | None = None
    label: str = ""
    pending: bool = False
    lines: list[str] = field(default_factory=list)
    _early_lines: dict[int, list[str]] = field(default_factory=dict)
    _early_finish: dict[int, tuple[bool, str]] = field(default_factory=dict)

    @property
    def busy(self) -> bool:
        return self.pending or self.job is not None

    def begin(self, label: str) -> None:
        """A request was sent; the job id is not known yet."""
        self.pending = True
        self.label = label
        self.lines = []
        self._early_lines.clear()
        self._early_finish.clear()

    def cancel(self) -> None:
        """The request failed before a job started."""
        self.pending = False
        self.job = None

    def started(self, job: int) -> tuple[list[str], tuple[bool, str] | None]:
        """Records the job id; returns buffered lines and a buffered result."""
        self.pending = False
        self.job = job
        early = self._early_lines.pop(job, [])
        self._remember(early)
        result = self._early_finish.pop(job, None)
        if result is not None:
            self.job = None
        return early, result

    def progress(self, job: int, line: str) -> bool:
        """True if the line belongs to our job and should be shown now."""
        if self.job == job:
            self._remember([line])
            return True
        if self.pending:
            self._early_lines.setdefault(job, []).append(line)
        return False

    def finished(self, job: int, success: bool, message: str) -> bool:
        """True if our job just finished."""
        if self.job == job:
            self.job = None
            return True
        if self.pending:
            self._early_finish[job] = (success, message)
        return False

    def _remember(self, lines: list[str]) -> None:
        self.lines.extend(lines)
        del self.lines[:-MAX_LOG_LINES]
