"""Where Windows Box keeps things, its settings, and what the system provides.

Per person (each person who sets it up gets their own Windows):
  ~/.local/share/tulsi/windows-box/
    settings.json   the edition, resources and ports chosen in the wizard
    password        the Windows account's password (0600; FreeRDP 3.9+ needs one)
    storage/        the virtual disk (dockur's /storage)
    oem/            our first-boot script and app lister (dockur copies it to C:\\OEM)
    apps/           what the app lister found: apps.json and icons

From the system (tulsi.windowsBox.enable, nix/modules/windows-box.nix):
  /etc/tulsi/windows-box.json   the pinned container image and FreeRDP

Tests point TULSI_WINDOWS_BOX_HOME and TULSI_WINDOWS_BOX_SYSTEM elsewhere, and
TULSI_WINDOWS_BOX_IMAGE / TULSI_WINDOWS_BOX_FREERDP at stand-ins.
"""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import asdict, dataclass, field
from pathlib import Path

SYSTEM_CONFIG = Path("/etc/tulsi/windows-box.json")
SETTING = "tulsi.windowsBox.enable"


def home() -> Path:
    env = os.environ.get("TULSI_WINDOWS_BOX_HOME")
    if env:
        return Path(env)
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return Path(data) / "tulsi" / "windows-box"


def ports(uid: int | None = None) -> tuple[int, int]:
    """This person's RDP port and install-viewer port, on 127.0.0.1 only. Each
    person has their own, so two people's boxes don't collide."""
    uid = os.getuid() if uid is None else uid
    rdp = 40000 + (uid % 10000) * 2
    return rdp, rdp + 1


def _default_folders() -> list:
    from .shares import default_folders
    return default_folders(os.path.expanduser("~"))


@dataclass
class Settings:
    edition: str = "11"          # a key of editions.EDITIONS, or "iso"
    iso: str = ""                # the person's own ISO, when edition == "iso"
    ram_gb: int = 4
    cores: int = 2
    disk_gb: int = 64
    username: str = "tulsi"
    language: str = ""           # dockur's LANGUAGE ("" = English)
    notice_accepted: str = ""    # the date the person accepted the licence notice
    installed: bool = False      # Windows finished installing at least once
    idle_minutes: int = 30       # stop the virtual machine after this long unused
    # What Windows may see (shares.py): the chosen folders, or the whole home folder.
    share_home: bool = False
    shared_folders: list = field(default_factory=lambda: _default_folders())
    extra: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings | None":
        path = path or home() / "settings.json"
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            return None
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self, path: Path | None = None) -> None:
        path = path or home() / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2) + "\n")
        tmp.replace(path)


def password(path: Path | None = None) -> str:
    """The Windows account's password, made on first use. It only ever travels to
    127.0.0.1 (RDP is not reachable from the network)."""
    path = path or home() / "password"
    try:
        return path.read_text().strip()
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    value = secrets.token_urlsafe(18)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(value + "\n")
    return value


@dataclass
class System:
    image_name: str = ""
    image_archive: str = ""
    freerdp: str = "xfreerdp"


def system(path: Path | None = None) -> System | None:
    """What tulsi.windowsBox.enable provides, or None while it is off."""
    path = path or Path(os.environ.get("TULSI_WINDOWS_BOX_SYSTEM", SYSTEM_CONFIG))
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    out = System(
        image_name=data.get("image", {}).get("name", ""),
        image_archive=data.get("image", {}).get("archive", ""),
        freerdp=data.get("freerdp", "xfreerdp"),
    )
    out.image_name = os.environ.get("TULSI_WINDOWS_BOX_IMAGE", out.image_name)
    out.freerdp = os.environ.get("TULSI_WINDOWS_BOX_FREERDP", out.freerdp)
    return out
