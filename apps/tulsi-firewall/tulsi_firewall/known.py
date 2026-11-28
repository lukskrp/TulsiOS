"""Apps the Firewall app can allow by name: firewalld services (ADR 0048).

Each is a service firewalld ships (its ports are in firewalld's own service file),
so the rule says "kdeconnect", not a port range people would have to look up.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class KnownApp:
    service: str
    name: str
    blurb: str


KNOWN_APPS: tuple[KnownApp, ...] = (
    KnownApp("kdeconnect", "KDE Connect / GSConnect", "Your phone: files, notifications and the clipboard."),
    KnownApp("syncthing", "Syncthing", "Keeps folders in sync between your devices."),
    KnownApp("ssh", "Remote login (SSH)", "Log in to this computer from another one."),
    KnownApp("steam-streaming", "Steam Remote Play", "Play games from this computer on another screen."),
    KnownApp("samba", "Windows file sharing (Samba)", "Share folders with Windows computers."),
    KnownApp("http", "Web server (HTTP)", "A website or web app running on this computer."),
    KnownApp("https", "Web server (HTTPS)", "A secure website or web app running on this computer."),
)


def by_service(service: str) -> KnownApp | None:
    return next((a for a in KNOWN_APPS if a.service == service), None)
