"""Desktop sessions the greeter offers: `.desktop` files from NixOS's
wayland-sessions and/or xsessions directories
(services.displayManager.sessionData.desktops/share/{wayland-sessions,xsessions})."""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Session:
    id: str  # file name without .desktop, as in services.displayManager.defaultSession
    name: str
    exec: str
    desktop_names: tuple[str, ...]
    session_type: str = "x11"  # "wayland" or "x11"

    def environment(self) -> list[str]:
        """Variables the session is started with, as greetd's "K=V" list."""
        env = [f"XDG_SESSION_TYPE={self.session_type}", f"XDG_SESSION_DESKTOP={self.id}"]
        if self.desktop_names:
            env.append("XDG_CURRENT_DESKTOP=" + ":".join(self.desktop_names))
        return env


def read_session(path: Path, session_type: str = "x11") -> Session | None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str  # keys are case-sensitive
    try:
        parser.read(path, encoding="utf-8")
        entry = parser["Desktop Entry"]
    except (configparser.Error, KeyError, UnicodeDecodeError):
        return None
    if entry.get("Hidden", "false").lower() == "true" or entry.get("NoDisplay", "false").lower() == "true":
        return None
    exec_line = entry.get("Exec", "").strip()
    if not exec_line:
        return None
    names = tuple(n for n in entry.get("DesktopNames", "").split(";") if n)
    session_id = path.name[: -len(".desktop")]
    return Session(session_id, entry.get("Name", session_id), exec_line, names, session_type)


def _scan_dir(directory: str | Path | None, session_type: str) -> list[Session]:
    if not directory:
        return []
    root = Path(directory)
    if not root.is_dir():
        return []
    found = []
    for path in sorted(root.glob("*.desktop")):
        session = read_session(path, session_type=session_type)
        if session is not None:
            found.append(session)
    return found


def find_sessions(
    directory: str | Path | None = None,
    default: str | None = None,
    *,
    wayland_dir: str | Path | None = None,
    x11_dir: str | Path | None = None,
) -> list[Session]:
    """All valid sessions from Wayland and/or X11 session dirs, default first."""
    sessions: list[Session] = []
    if wayland_dir is not None or x11_dir is not None:
        sessions.extend(_scan_dir(wayland_dir, "wayland"))
        sessions.extend(_scan_dir(x11_dir, "x11"))
    elif directory is not None:
        sessions.extend(_scan_dir(directory, "x11"))
    sessions.sort(key=lambda s: (s.id != default, s.session_type != "wayland", s.name.lower()))
    return sessions
