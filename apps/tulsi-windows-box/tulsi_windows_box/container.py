"""The virtual machine: dockur/windows in a rootless Podman container, run by the
systemd user unit tulsi-windows-box.service (nix/modules/windows-box.nix), whose
ExecStart is `tulsi-windows-box container-run`.

RDP and the install viewer listen on 127.0.0.1 only: nothing on the network can
reach this Windows.
"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import time
from importlib import resources
from pathlib import Path

from . import config

NAME = "tulsi-windows-box"
UNIT = "tulsi-windows-box.service"


def env_lines(s: config.Settings, password: str) -> list[str]:
    """dockur's settings, for an --env-file (0600), so the password isn't on a
    command line other people can read in `ps`."""
    lines = [
        f"VERSION={s.edition if s.edition != 'iso' else '11'}",
        f"RAM_SIZE={s.ram_gb}G",
        f"CPU_CORES={s.cores}",
        f"DISK_SIZE={s.disk_gb}G",
        f"USERNAME={s.username}",
        f"PASSWORD={password}",
    ]
    if s.language:
        lines.append(f"LANGUAGE={s.language}")
    return lines


def run_args(s: config.Settings, image: str, home: Path, env_file: Path,
             ports: tuple[int, int]) -> list[str]:
    """`podman run` for this person's Windows."""
    rdp, web = ports
    args = [
        "podman", "run", "--rm", "--replace", "--name", NAME,
        "--device", "/dev/kvm", "--device", "/dev/net/tun", "--cap-add", "NET_ADMIN",
        "-p", f"127.0.0.1:{rdp}:3389/tcp", "-p", f"127.0.0.1:{rdp}:3389/udp",
        "-p", f"127.0.0.1:{web}:8006/tcp",
        "--env-file", str(env_file),
        "-v", f"{home / 'storage'}:/storage",
        "-v", f"{home / 'oem'}:/oem",
        # dockur shares it with Windows as \\host.lan\Data; install.bat leaves
        # READY_MARKER there when the installation has really finished.
        "-v", f"{home / 'shared'}:/shared",
        "--stop-timeout", "120",
    ]
    if s.edition == "iso" and s.iso:
        args += ["-v", f"{s.iso}:/custom.iso:ro"]
    return args + [image]


READY_MARKER = ".tulsi-ready"


def installed(home: Path) -> bool:
    """Windows finished installing: install.bat, the last step of the unattended
    installation (at the first login), left its marker. RDP alone says nothing:
    Windows' listener answers already while setup still shows "Installing"."""
    return (home / "shared" / READY_MARKER).exists()


def write_oem(home: Path) -> None:
    """Our install.bat (RemoteApp on, the app lister) for dockur's /oem."""
    dest = home / "oem"
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("install.bat", "tulsi-apps.ps1"):
        text = resources.files(__package__).joinpath("oem", name).read_text()
        # Windows' cmd and PowerShell 5 want CRLF.
        (dest / name).write_bytes(text.replace("\r\n", "\n").replace("\n", "\r\n").encode())


def image_present(name: str) -> bool:
    return subprocess.run(["podman", "image", "exists", name],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def container_run() -> int:
    """The unit's ExecStart: load the pinned image if needed, then run Windows in
    the foreground (systemd stops it with `podman stop`)."""
    s = config.Settings.load()
    sysconf = config.system()
    if s is None or sysconf is None or not s.notice_accepted:
        # The person accepts the licence notice in the wizard; nothing downloads
        # Windows before that.
        print("Windows Box isn't set up: open Windows Box from the menu.", flush=True)
        return 1
    if not image_present(sysconf.image_name):
        print(f"Loading {sysconf.image_name}…", flush=True)
        subprocess.run(["podman", "load", "-i", sysconf.image_archive], check=True)
    home = config.home()
    (home / "storage").mkdir(parents=True, exist_ok=True)
    (home / "shared").mkdir(parents=True, exist_ok=True)
    write_oem(home)
    env_file = home / "container.env"
    fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(env_lines(s, config.password())) + "\n")
    args = run_args(s, sysconf.image_name, home, env_file, config.ports())
    podman = shutil.which("podman") or "podman"
    os.execv(podman, args)
    return 0  # not reached


def systemctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def running() -> bool:
    return systemctl("is-active", "--quiet", UNIT).returncode == 0


def start() -> bool:
    return systemctl("start", "--no-block", UNIT).returncode == 0


def stop() -> bool:
    return systemctl("stop", UNIT).returncode == 0


def last_log(lines: int = 1) -> str:
    """What dockur said last (the wizard's progress text)."""
    out = subprocess.run(["journalctl", "--user", "-u", UNIT, "-n", str(lines), "-o", "cat",
                          "--no-pager"], capture_output=True, text=True)
    return plain(out.stdout)


def plain(text: str) -> str:
    """dockur's log without its colours and arrows: "Downloading Windows 11..."."""
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)
    return "\n".join(line.lstrip("❯ ").strip() for line in text.strip().splitlines())


# An RDP Connection Request (TPKT + X.224 + RDP_NEG_REQ for TLS and CredSSP).
# Windows answers with a TPKT header; Podman's port forwarder alone just closes,
# so this tells "Windows is installed and listening" from "the container is up".
RDP_PROBE = bytes.fromhex("030000130ee000000000000100080003000000")


def rdp_ready(port: int, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(RDP_PROBE)
            reply = sock.recv(4)
    except OSError:
        return False
    return reply[:2] == b"\x03\x00"


def wait_ready(port: int, timeout: float, poll: float = 3.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if rdp_ready(port):
            return True
        time.sleep(poll)
    return False


def remove(home: Path) -> None:
    """Stops Windows and deletes its disk and our files (the wizard asks first)."""
    stop()
    subprocess.run(["podman", "rm", "-f", NAME], capture_output=True)
    # Files the container made may belong to the person's subordinate ids.
    subprocess.run(["podman", "unshare", "rm", "-rf", str(home / "storage"), str(home / "shared")],
                   capture_output=True)
    shutil.rmtree(home, ignore_errors=True)
    # FreeRDP remembered this Windows' certificate (/cert:tofu); a new Windows has
    # another, which FreeRDP would refuse as "changed".
    rdp_port = config.ports()[0]
    Path(os.path.expanduser(f"~/.config/freerdp/server/127.0.0.1_{rdp_port}.pem")).unlink(missing_ok=True)
