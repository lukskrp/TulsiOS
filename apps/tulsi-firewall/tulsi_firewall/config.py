"""The firewall block in configuration.nix (ADR 0048).

The Firewall app keeps its settings in one marked block, so it can read them back
and replace them without touching anything else the person wrote:

      # Firewall (from the Firewall app; change it there or with tulsi-firewall).
      tulsi.firewall.allowed = [
        { name = "Web server"; port = 8080; protocol = "tcp"; profiles = [ "home" ]; }
        { name = "SSH"; service = "ssh"; profiles = [ "home" "public" ]; }
      ];
      # End of firewall.

Turning the firewall off adds `tulsi.firewall.active = false;`. The options are
defined by TulsiOS's firewall module (nix/modules/firewall.nix).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

BEGIN = "# Firewall (from the Firewall app; change it there or with tulsi-firewall)."
END = "# End of firewall."
INDENT = "  "
PROFILES = ("home", "public")
PROTOCOLS = ("tcp", "udp")

_BLOCK = re.compile(rf"^[ \t]*{re.escape(BEGIN)}\n(.*?)^[ \t]*{re.escape(END)}\n?", re.M | re.S)


@dataclass(frozen=True)
class Rule:
    name: str
    port: int | None = None
    protocol: str = "tcp"
    service: str | None = None
    profiles: tuple[str, ...] = ("home",)

    def __post_init__(self):
        if (self.port is None) == (self.service is None):
            raise ValueError("a rule opens either a port or a service")
        if self.port is not None and not 1 <= self.port <= 65535:
            raise ValueError(f"no such port: {self.port}")
        if self.protocol not in PROTOCOLS:
            raise ValueError(f"unknown protocol: {self.protocol}")
        if not self.profiles or any(p not in PROFILES for p in self.profiles):
            raise ValueError(f"profiles must be among {PROFILES}")
        if self.service is not None and not re.fullmatch(r"[A-Za-z0-9_.-]+", self.service):
            raise ValueError(f"not a firewalld service name: {self.service}")

    @property
    def what(self) -> str:
        """"8080/tcp" or the service name."""
        return f"{self.port}/{self.protocol}" if self.port is not None else str(self.service)


@dataclass(frozen=True)
class Settings:
    active: bool = True
    rules: tuple[Rule, ...] = field(default_factory=tuple)


def _nix_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("${", "\\${") + '"'


def _rule_line(r: Rule) -> str:
    parts = [f"name = {_nix_str(r.name)};"]
    if r.port is not None:
        parts += [f"port = {r.port};", f"protocol = {_nix_str(r.protocol)};"]
    else:
        parts.append(f"service = {_nix_str(r.service)};")
    parts.append("profiles = [ " + " ".join(_nix_str(p) for p in r.profiles) + " ];")
    return "{ " + " ".join(parts) + " }"


def render(settings: Settings) -> list[str]:
    """The block's lines (without indentation), or [] when there is nothing to say."""
    lines = []
    if not settings.active:
        lines.append("tulsi.firewall.active = false;")
    if settings.rules:
        lines.append("tulsi.firewall.allowed = [")
        lines += [INDENT + _rule_line(r) for r in settings.rules]
        lines.append("];")
    return lines


def _str_attr(body: str, name: str) -> str | None:
    m = re.search(rf'\b{name}\s*=\s*"((?:[^"\\]|\\.)*)"\s*;', body)
    if not m:
        return None
    return m.group(1).replace('\\"', '"').replace("\\${", "${").replace("\\\\", "\\")


def parse(config: str) -> Settings:
    """The settings in configuration.nix's firewall block (defaults when there is none)."""
    m = _BLOCK.search(config)
    if not m:
        return Settings()
    body = m.group(1)
    active = re.search(r"tulsi\.firewall\.active\s*=\s*false\s*;", body) is None
    rules = []
    allowed = re.search(r"tulsi\.firewall\.allowed\s*=\s*\[(.*)\]\s*;", body, re.S)
    if allowed:
        for entry in re.findall(r"\{([^{}]*)\}", allowed.group(1)):
            port = re.search(r"\bport\s*=\s*(\d+)\s*;", entry)
            profiles = re.search(r"\bprofiles\s*=\s*\[([^\]]*)\]", entry)
            rules.append(Rule(
                name=_str_attr(entry, "name") or "",
                port=int(port.group(1)) if port else None,
                protocol=_str_attr(entry, "protocol") or "tcp",
                service=_str_attr(entry, "service"),
                profiles=tuple(re.findall(r'"(\w+)"', profiles.group(1))) if profiles else ("home",),
            ))
    return Settings(active=active, rules=tuple(rules))


def with_settings(config: str, settings: Settings) -> str:
    """configuration.nix with the firewall block replaced (or added, or removed)."""
    without = _BLOCK.sub("", config)
    lines = render(settings)
    m = _BLOCK.search(config)
    if not lines:
        return _tidy(re.sub(r"\n[ \t]*\n(\s*\}\s*)$", r"\n\1", without))
    block = INDENT + BEGIN + "\n" + "".join(INDENT + line + "\n" for line in lines) + INDENT + END + "\n"
    if m:
        return config[: m.start()] + block + config[m.end() :]
    if not without.strip():
        return "{ config, lib, pkgs, ... }:\n{\n" + block + "}\n"
    end = without.rstrip().rfind("}")
    if end < 0:
        raise ValueError("configuration.nix has no closing brace")
    head = without[:end].rstrip("\n")
    return head + "\n\n" + block + without[end:].rstrip() + "\n"


def _tidy(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text)


def add(settings: Settings, rule: Rule) -> Settings:
    """With the rule (replacing one that opens the same thing)."""
    kept = tuple(r for r in settings.rules if r.what != rule.what)
    return Settings(active=settings.active, rules=kept + (rule,))


def remove(settings: Settings, what: str) -> Settings:
    """Without the rules matching `what`: a name, a service, "8080" or "8080/tcp"."""
    def matches(r: Rule) -> bool:
        return what in (r.name, r.what) or (r.port is not None and what == str(r.port))
    return Settings(active=settings.active, rules=tuple(r for r in settings.rules if not matches(r)))


def summary(old: Settings, new: Settings) -> str:
    """One line for History."""
    parts = []
    if old.active != new.active:
        parts.append("turned on" if new.active else "turned off")
    old_rules, new_rules = set(old.rules), set(new.rules)
    parts += [f"allowed {r.name} ({r.what}, {'/'.join(r.profiles)})" for r in new.rules if r not in old_rules]
    parts += [f"no longer allowed {r.name} ({r.what})" for r in old.rules if r not in new_rules]
    return "Firewall: " + (", ".join(parts) if parts else "no change")
