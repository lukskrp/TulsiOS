"""What hardware this computer has, from /sys and /proc (ADR 0029).

Only what drivers depend on: graphics cards, Wi-Fi cards and the processor; and
the firmware's Secure Boot state (ADR 0063).
`detect(root)` reads below `root`, so tests use fake trees; `TULSI_DRIVERS_ROOT`
does the same for the apps (the Welcome window's VM test).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

VENDORS = {"10de": "NVIDIA", "1002": "AMD", "8086": "Intel", "14e4": "Broadcom"}

PCI_IDS = [
    Path(p)
    for p in (
        os.environ.get("TULSI_PCI_IDS", ""),
        "/run/current-system/sw/share/hwdata/pci.ids",
        "/usr/share/hwdata/pci.ids",
    )
    if p
]


@dataclass
class Device:
    slot: str  # "0000:01:00.0"
    kind: str  # "gpu" or "wifi"
    vendor_id: str  # "10de"
    device_id: str  # "2684"
    vendor: str
    name: str
    driver: str | None  # the kernel driver bound to it now
    boot_vga: bool = False  # the GPU the firmware showed the boot screen on

    @property
    def bus_id(self) -> str:
        """The slot as X and NixOS write it: decimal, "PCI:1:0:0"."""
        _domain, bus, rest = self.slot.split(":")
        dev, fn = rest.split(".")
        return f"PCI:{int(bus, 16)}:{int(dev, 16)}:{int(fn, 16)}"


@dataclass
class CPU:
    vendor: str  # "Intel", "AMD" or what /proc/cpuinfo says
    model: str
    microcode: str | None  # the revision loaded now


# EFI_GLOBAL_VARIABLE: the firmware's own variables, SecureBoot and SetupMode.
EFI_GLOBAL = "8be4df61-93ca-11d2-aa0d-00e098032b8c"


@dataclass
class Firmware:
    uefi: bool  # started in UEFI mode (not BIOS/legacy)
    secure_boot: bool = False  # the firmware checks signatures now
    setup_mode: bool = False  # no platform key: the next start can enroll keys
    keys: bool = False  # this computer's Secure Boot keys exist (tulsi.secureBoot)
    enroll_ready: bool = False  # and wait on the EFI partition for Setup Mode


@dataclass
class Hardware:
    devices: list[Device] = field(default_factory=list)
    cpu: CPU | None = None
    firmware: Firmware | None = None

    @property
    def gpus(self) -> list[Device]:
        return [d for d in self.devices if d.kind == "gpu"]

    @property
    def wifi(self) -> list[Device]:
        return [d for d in self.devices if d.kind == "wifi"]

    def to_json(self) -> dict:
        return {
            "devices": [asdict(d) | {"bus_id": d.bus_id} for d in self.devices],
            "cpu": asdict(self.cpu) if self.cpu else None,
            "firmware": asdict(self.firmware) if self.firmware else None,
        }


def _read(path: Path) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def _hex(value: str) -> str:
    return value.lower().removeprefix("0x").zfill(4)


def pci_names(vendor_id: str, device_id: str, ids_files: list[Path] | None = None) -> tuple[str, str]:
    """The vendor's and the device's names from hwdata's pci.ids."""
    vendor = VENDORS.get(vendor_id, f"Vendor {vendor_id}")
    name = ""
    for path in ids_files if ids_files is not None else PCI_IDS:
        try:
            with path.open(encoding="utf-8", errors="replace") as f:
                in_vendor = False
                for line in f:
                    if not line.strip() or line.startswith("#"):
                        continue
                    if not line[0].isspace():
                        if in_vendor:
                            break
                        if line[:4].lower() == vendor_id:
                            in_vendor = True
                            if vendor_id not in VENDORS:
                                vendor = line[4:].strip()
                    elif in_vendor and line.startswith("\t") and not line.startswith("\t\t"):
                        if line[1:5].lower() == device_id:
                            name = line[5:].strip()
                            break
        except OSError:
            continue
        break
    if not name:
        name = f"Device {device_id}"
    # "GA106 [GeForce RTX 3060 Lite Hash Rate]": the marketing name is the bracketed part.
    bracket = re.search(r"\[(.+)\]", name)
    if bracket:
        name = bracket.group(1)
    return vendor, name


def _kind(pci_class: str) -> str | None:
    cls = _hex(pci_class).zfill(6)
    if cls.startswith("03"):
        return "gpu"
    if cls.startswith("0280"):
        return "wifi"
    return None


def detect_devices(root: Path = Path("/"), ids_files: list[Path] | None = None) -> list[Device]:
    devices = []
    base = root / "sys/bus/pci/devices"
    try:
        entries = sorted(base.iterdir())
    except OSError:
        return devices
    for entry in entries:
        kind = _kind(_read(entry / "class"))
        if kind is None:
            continue
        vendor_id = _hex(_read(entry / "vendor"))
        device_id = _hex(_read(entry / "device"))
        vendor, name = pci_names(vendor_id, device_id, ids_files)
        driver_link = entry / "driver"
        driver = os.path.basename(os.readlink(driver_link)) if driver_link.is_symlink() else None
        devices.append(
            Device(
                slot=entry.name,
                kind=kind,
                vendor_id=vendor_id,
                device_id=device_id,
                vendor=vendor,
                name=name,
                driver=driver,
                boot_vga=_read(entry / "boot_vga") == "1",
            )
        )
    return devices


def detect_cpu(root: Path = Path("/")) -> CPU | None:
    info = _read(root / "proc/cpuinfo")
    if not info:
        return None
    fields: dict[str, str] = {}
    for line in info.splitlines():
        if not line.strip():
            break  # the first processor is enough
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    vendor = {"GenuineIntel": "Intel", "AuthenticAMD": "AMD"}.get(
        fields.get("vendor_id", ""), fields.get("vendor_id", "Unknown")
    )
    return CPU(
        vendor=vendor,
        model=fields.get("model name", "Unknown processor"),
        microcode=fields.get("microcode"),
    )


def _efi_flag(efivars: Path, name: str) -> bool:
    """A one-byte EFI variable (after its four bytes of attributes) is 1."""
    try:
        data = (efivars / f"{name}-{EFI_GLOBAL}").read_bytes()
    except OSError:
        return False
    return len(data) >= 5 and data[4] == 1


def detect_firmware(root: Path = Path("/")) -> Firmware:
    efi = root / "sys/firmware/efi"
    if not efi.is_dir():
        return Firmware(uefi=False)
    efivars = efi / "efivars"
    # Written at each start by tulsi.secureBoot's tulsi-secure-boot-status service.
    try:
        status = json.loads((root / "run/tulsi/secure-boot.json").read_text())
    except (OSError, ValueError):
        status = {}
    return Firmware(
        uefi=True,
        secure_boot=_efi_flag(efivars, "SecureBoot"),
        setup_mode=_efi_flag(efivars, "SetupMode"),
        keys=bool(status.get("keys")),
        enroll_ready=bool(status.get("enrollReady")),
    )


def detect(root: Path | None = None, ids_files: list[Path] | None = None) -> Hardware:
    if root is None:
        root = Path(os.environ.get("TULSI_DRIVERS_ROOT", "/"))
    return Hardware(
        devices=detect_devices(root, ids_files), cpu=detect_cpu(root), firmware=detect_firmware(root)
    )
