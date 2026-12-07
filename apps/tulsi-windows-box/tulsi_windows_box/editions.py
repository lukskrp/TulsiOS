"""The Windows editions the wizard offers, and what the machine needs.

dockur downloads the chosen edition from Microsoft's own servers on this computer
(its VERSION values). TulsiOS never ships Windows. Offered on purpose: current
Windows only; no modified builds (Tiny10/11) and no third-party mirrors.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from tulsi_i18n import _


@dataclass(frozen=True)
class Edition:
    key: str        # dockur's VERSION
    name: str
    download_gb: float
    note: str


EDITIONS = [
    Edition("11", "Windows 11 Pro", 7.9, _("The current Windows. Most programs expect it.")),
    Edition("10", "Windows 10 Pro", 5.7, _("For programs that need Windows 10.")),
    Edition("11l", "Windows 11 LTSC", 4.7,
            _("A smaller Windows 11 without the Store and its apps; licensed to businesses.")),
    Edition("10l", "Windows 10 LTSC", 4.6,
            _("A smaller Windows 10 without the Store and its apps; licensed to businesses.")),
]
OWN_ISO = "iso"


def edition(key: str) -> Edition | None:
    return next((e for e in EDITIONS if e.key == key), None)


NOTICE = _(
    "Windows is Microsoft's software. Windows Box downloads it from Microsoft on this "
    "computer; TulsiOS doesn't include it and isn't affiliated with Microsoft.\n\n"
    "You need a Windows licence to use it: enter your product key in Windows "
    "(Settings → System → Activation). Without one Windows still works, with a reminder "
    "to activate it and some personal settings locked."
)

# The person must tick this themselves: an agent can't accept it (like the unfree
# licences of ADR 0054).
NOTICE_CHECK = _("I'll use Windows under a licence of my own (or unactivated)")


@dataclass
class Check:
    ok: bool
    title: str
    detail: str
    blocking: bool = True


MIN_RAM_GB = 8          # the whole computer: Windows gets 4 GB of it by default
GOOD_RAM_GB = 16
MIN_FREE_GB = 64 + 10   # the virtual disk, plus room for the download


def total_ram_gb(meminfo: str | None = None) -> float:
    if meminfo is None:
        try:
            meminfo = Path("/proc/meminfo").read_text()
        except OSError:
            return 0.0
    for line in meminfo.splitlines():
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) / (1024 * 1024)
    return 0.0


def free_gb(path: Path) -> float:
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return shutil.disk_usage(probe).free / 1e9


def kvm_usable(dev: str = "/dev/kvm") -> bool:
    return os.path.exists(dev) and os.access(dev, os.R_OK | os.W_OK)


def checks(kvm: bool, ram_gb: float, free: float, disk_gb: int = 64) -> list[Check]:
    """What this computer can do, worded for the wizard's first page."""
    out = []
    out.append(Check(
        kvm, _("Virtualisation"),
        _("Available.") if kvm else
        _("Not available. Turn on virtualisation (Intel VT-x or AMD-V, sometimes called SVM) "
          "in your computer's firmware settings, then try again."),
    ))
    if ram_gb >= GOOD_RAM_GB:
        out.append(Check(True, _("Memory"), _("{ram:.0f} GB: enough.").format(ram=ram_gb)))
    elif ram_gb >= MIN_RAM_GB:
        out.append(Check(True, _("Memory"),
                         _("{ram:.0f} GB: enough, but close other programs while Windows runs.").format(ram=ram_gb),
                         blocking=False))
    else:
        out.append(Check(False, _("Memory"),
                         _("{ram:.0f} GB: Windows Box needs a computer with at least {min_ram} GB of memory.").format(
                             ram=ram_gb, min_ram=MIN_RAM_GB)))
    need = disk_gb + 10
    out.append(Check(
        free >= need, _("Disk space"),
        _("{free:.0f} GB free: enough.").format(free=free) if free >= need else
        _("{free:.0f} GB free: Windows Box needs about {need} GB. Free some space first "
          "(the TulsiOS Wiki's “Disk space” page helps).").format(free=free, need=need),
    ))
    return out


def ready(found: list[Check]) -> bool:
    return all(c.ok or not c.blocking for c in found)


def default_resources(ram_gb: float, cpus: int | None = None) -> tuple[int, int]:
    """RAM (GB) and cores to give Windows: a quarter of the memory (4 to 8 GB) and
    half the cores (2 to 4)."""
    cpus = cpus or os.cpu_count() or 2
    ram = int(max(4, min(8, ram_gb // 4)))
    cores = int(max(2, min(4, cpus // 2)))
    return ram, cores
