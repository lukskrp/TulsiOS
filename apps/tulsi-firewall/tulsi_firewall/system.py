"""The firewall as it is, and changing it (ADR 0048).

- Rules and On/Off are a `tulsi config` edit (the marked block, config.py), applied
  right away: in History, undoable, and asked about by Starah when an agent does it.
- A network's profile (Home or Public) is the NetworkManager connection's firewalld
  zone, like its Wi-Fi password: per-network data, changed with nmcli and applied
  to the running connection with `nmcli device reapply`.
- What is open now is read from firewalld (`firewall-cmd`, which needs no password
  for reading).
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import config
from tulsi_i18n import _

# Ports TulsiOS's own features open (nix/modules/*), shown with their reason.
REASONS = {
    "53317/tcp": _("LocalSend"),
    "53317/udp": _("LocalSend"),
    "631/tcp": _("Printers (CUPS)"),
    "631/udp": _("Printers (CUPS)"),
    "5353/udp": _("Finding printers and devices (mDNS)"),
    "6566/tcp": _("Scanners (SANE)"),
    "8612/udp": _("Scanners (SANE)"),
    "7236/tcp": _("Network Displays (Miracast)"),
    "7237/tcp": _("Network Displays (Chromecast)"),
}


def _run(*cmd: str, timeout: float | None = 30) -> subprocess.CompletedProcess:
    """Runs a command; a missing program, or one that hangs (a firewalld call waiting
    for a password nobody types), is a failure, not a crash or a hang."""
    try:
        return subprocess.run(list(cmd), capture_output=True, text=True, timeout=timeout)
    except OSError as e:
        return subprocess.CompletedProcess(list(cmd), 127, "", f"{cmd[0]}: {e.strerror}")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(list(cmd), 124, "", f"{cmd[0]}: no answer within {timeout} s")


def state_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    return Path(base) / "tulsi"


# configuration.nix ---------------------------------------------------------

def read_config() -> str:
    show = _run("tulsi", "config", "show")
    if show.returncode != 0:
        raise RuntimeError(show.stderr.strip() or "tulsi config show failed")
    return show.stdout


def current_settings() -> config.Settings:
    return config.parse(read_config())


def apply(new: config.Settings) -> tuple[bool, str]:
    """Write the firewall block and apply it now. Returns (ok, output)."""
    text = read_config()
    old = config.parse(text)
    updated = config.with_settings(text, new)
    if updated == text:
        return True, _("Nothing to change.")
    path = state_dir() / "firewall-configuration.nix"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(updated)
    # A rebuild: no time limit.
    applied = _run("tulsi", "-q", "config", "apply", str(path), "--summary", config.summary(old, new),
                   timeout=None)
    return applied.returncode == 0, (applied.stdout + applied.stderr).strip()


# firewalld ---------------------------------------------------------------------

def running() -> bool:
    # Asked of systemd: `firewall-cmd --state` can wait on a polkit password prompt.
    return _run("systemctl", "is-active", "--quiet", "firewalld.service", timeout=10).returncode == 0


def open_in(zone: str) -> tuple[list[str], list[str]]:
    """(ports like "8080/tcp", services) open in the zone right now."""
    ports = _run("firewall-cmd", f"--zone={zone}", "--list-ports", timeout=10).stdout.split()
    services = _run("firewall-cmd", f"--zone={zone}", "--list-services", timeout=10).stdout.split()
    return ports, services


def opened_by_tulsios(settings: config.Settings) -> list[tuple[str, str]]:
    """[(port, reason)] open on home networks that the person's rules don't explain."""
    ports, _unused = open_in("home")
    own = {r.what for r in settings.rules}
    return [(p, REASONS.get(p, "TulsiOS")) for p in ports if p not in own]


# NetworkManager ------------------------------------------------------------

@dataclass(frozen=True)
class Network:
    uuid: str
    name: str
    kind: str
    device: str
    # "home", "public", or "unset": nobody has said yet, so it is public (firewalld's
    # default zone) and the Firewall prompt asks.
    profile: str


# NetworkManager connections that aren't networks people join.
SKIP_KINDS = {"loopback", "bridge", "tun", "wireguard", "vpn", "dummy"}


def _nmcli(*args: str) -> subprocess.CompletedProcess:
    return _run("nmcli", *args)


def profile_of_zone(zone: str) -> str:
    return zone if zone in config.PROFILES else "unset"


def split_terse(line: str) -> list[str]:
    """A line of `nmcli -t` output: fields split on ':', with '\\:' kept as ':'."""
    return [f.replace("\x00", ":") for f in line.replace("\\:", "\x00").split(":")]


def networks() -> list[Network]:
    """The active connections people join (not loopback, bridges or VPNs), with their profile."""
    out = _nmcli("-t", "-f", "UUID,NAME,TYPE,DEVICE", "connection", "show", "--active").stdout
    result = []
    for line in out.splitlines():
        fields = split_terse(line)
        if len(fields) < 4 or fields[2] in SKIP_KINDS or fields[3] == "lo":
            continue
        uuid, name, kind, device = fields[:4]
        zone = _nmcli("-g", "connection.zone", "connection", "show", uuid).stdout.strip()
        result.append(Network(uuid, name, kind, device, profile_of_zone(zone)))
    return result


def set_profile(network: str, profile: str) -> tuple[bool, str]:
    """Put a connection (name or UUID) in the home or public profile, now and from now on."""
    if profile not in config.PROFILES:
        return False, _("Unknown profile {profile!r}: home or public.").format(profile=profile)
    changed = _nmcli("connection", "modify", network, "connection.zone", profile)
    if changed.returncode != 0:
        return False, (changed.stderr or changed.stdout).strip()
    device = _nmcli("-g", "GENERAL.DEVICES", "connection", "show", network).stdout.strip()
    if device:
        _nmcli("device", "reapply", device)
    return True, f"{network}: {profile}"


def open_advanced() -> None:
    subprocess.Popen(["firewall-config"])
