"""Host-mediated --sudo bridge for `tulsi home yay` (ADR 0064).

`yay` must run in rootless `user` mode (where `makepkg` refuses uid 0 and /usr
is read-only), yet invokes `sudo pacman ...` to install repo dependencies and
built `.pkg.tar.*` packages. This module provides:

- `SudoBridge`: a host-side Unix socket server (0600, inside $XDG_RUNTIME_DIR
  or /tmp, both bind-mounted into `user` mode) that receives `pacman` requests
  plus TTY file descriptors via `SCM_RIGHTS`, allowlists `pacman` only, binds
  local `-U` package directories into `admin` mode, and runs `core.admin_argv`.
- Standalone CLI client (`if __name__ == "__main__"`): uses Python stdlib only
  so it runs cleanly inside `user` mode without `PYTHONPATH`.
"""

from __future__ import annotations

import array
import json
import os
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Callable

SOCK_ENV = "TULSI_HOME_SUDO_SOCK"
_SUDO_BOOL_FLAGS = {"-A", "-E", "-H", "-K", "-k", "-n", "-s", "-v"}
_SUDO_VALUE_FLAGS = {"-C", "-D", "-R", "-T", "-U", "-g", "-h", "-p", "-r", "-t", "-u"}
_URL_PREFIXES = ("http://", "https://", "ftp://", "file://")


def strip_sudo_flags(argv: list[str]) -> list[str]:
    """Strip leading sudo options that `yay` passes (e.g. `sudo -v`, `sudo --`).

    Returns the underlying command argv, or `[]` for pure credential checks
    like `sudo -v` / `sudo -n -v`.
    """
    i = 0
    n = len(argv)
    while i < n:
        arg = argv[i]
        if arg == "--":
            i += 1
            break
        if arg in _SUDO_BOOL_FLAGS:
            i += 1
        elif arg in _SUDO_VALUE_FLAGS:
            i += 2
        elif arg.startswith("-") and len(arg) > 2 and all(f"-{c}" in _SUDO_BOOL_FLAGS for c in arg[1:]):
            i += 1
        else:
            break
    return argv[i:]


def validate_command(argv: list[str]) -> list[str]:
    """Allow only `pacman` invocations through the bridge."""
    if not argv:
        raise ValueError("empty command")
    if argv[0] not in ("pacman", "/usr/bin/pacman"):
        raise ValueError(f"only pacman is allowed via tulsi-home-sudo (got {argv[0]!r})")
    return ["pacman", *argv[1:]]


def _is_upgrade_cmd(cmd: list[str]) -> bool:
    for arg in cmd[1:]:
        if arg == "--":
            break
        if arg == "--upgrade":
            return True
        if arg.startswith("-") and not arg.startswith("--") and "U" in arg[1:]:
            return True
    return False


def extract_local_binds(root: Path, pkgcache: Path, cmd: list[str], cwd: str = "") -> tuple[list[str], list[tuple[str, str]]]:
    """Resolve local package paths in `pacman -U` and compute bind mounts.

    Returns `(rewritten_cmd, binds)` where any existing local package files
    outside `root` and `pkgcache` have their parent directories bound at the
    same absolute path inside `admin` mode.
    """
    if not _is_upgrade_cmd(cmd):
        return cmd, []
    root_res = root.resolve()
    cache_res = pkgcache.resolve()
    binds: list[tuple[str, str]] = []
    seen: set[str] = set()
    out = [cmd[0]]
    after_dd = False
    for arg in cmd[1:]:
        if not after_dd and arg == "--":
            after_dd = True
            out.append(arg)
            continue
        if (not after_dd and arg.startswith("-")) or arg.startswith(_URL_PREFIXES):
            out.append(arg)
            continue
        candidate = Path(arg)
        if not candidate.is_absolute() and cwd:
            candidate = Path(cwd) / candidate
        if candidate.is_file():
            resolved = candidate.resolve()
            parent = resolved.parent
            pstr = str(parent)
            if (pstr not in seen
                    and parent != root_res and root_res not in parent.parents
                    and parent != cache_res and cache_res not in parent.parents):
                seen.add(pstr)
                binds.append((pstr, pstr))
            out.append(str(resolved))
        else:
            out.append(arg)
    return out, binds


def _runtime_base() -> Path:
    xdg = os.environ.get("XDG_RUNTIME_DIR", "")
    if xdg and os.path.isdir(xdg) and os.access(xdg, os.W_OK):
        return Path(xdg)
    return Path("/tmp")


Runner = Callable[[object, list[str], list[tuple[str, str]], int, int, int], int]


def _default_runner(p, cmd: list[str], binds: list[tuple[str, str]],
                    in_fd: int, out_fd: int, err_fd: int) -> int:
    from . import core
    p.pkgcache.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(core.admin_argv(p, cmd, binds=binds),
                          stdin=in_fd, stdout=out_fd, stderr=err_fd)
    return proc.returncode


class SudoBridge:
    """Host-side Unix socket server mediating `yay`'s `pacman` calls."""

    def __init__(self, paths, runner: Runner = _default_runner) -> None:
        self.paths = paths
        self._runner = runner
        self._dir: Path | None = None
        self.sock_path: Path | None = None
        self.shim: Path | None = None
        self._sock: socket.socket | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def env(self) -> dict[str, str]:
        assert self.sock_path is not None
        return {SOCK_ENV: str(self.sock_path)}

    def __enter__(self) -> "SudoBridge":
        self._dir = Path(tempfile.mkdtemp(prefix="tulsi-home-sudo-", dir=str(_runtime_base())))
        os.chmod(self._dir, 0o700)
        self.sock_path = self._dir / "sudo.sock"
        self.shim = self._dir / "tulsi-home-sudo"
        script_path = Path(__file__).resolve()
        self.shim.write_text(
            f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(script_path))} \"$@\"\n"
        )
        os.chmod(self.shim, 0o700)

        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(self.sock_path))
        os.chmod(self.sock_path, 0o600)
        sock.listen(8)
        sock.settimeout(0.2)
        self._sock = sock
        self._stop.clear()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        if self._dir is not None:
            shutil.rmtree(self._dir, ignore_errors=True)

    def _serve(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                conn, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                self._handle(conn)

    def _handle(self, conn: socket.socket) -> None:
        fds = array.array("i")
        try:
            data, ancdata, _flags, _addr = conn.recvmsg(
                65536, socket.CMSG_SPACE(3 * fds.itemsize)
            )
            for cmsg_level, cmsg_type, cmsg_data in ancdata:
                if cmsg_level == socket.SOL_SOCKET and cmsg_type == socket.SCM_RIGHTS:
                    fds.frombytes(cmsg_data[:len(cmsg_data) - (len(cmsg_data) % fds.itemsize)])
            if not data or len(fds) != 3:
                conn.sendall(struct.pack("!i", 126))
                return
            in_fd, out_fd, err_fd = int(fds[0]), int(fds[1]), int(fds[2])
            req = json.loads(data.decode("utf-8"))
            argv = req.get("argv", [])
            cwd = req.get("cwd", "")
            try:
                cmd = validate_command(argv)
            except ValueError as e:
                os.write(err_fd, f"tulsi-home-sudo: {e}\n".encode("utf-8"))
                conn.sendall(struct.pack("!i", 126))
                return
            cmd, binds = extract_local_binds(self.paths.root, self.paths.pkgcache, cmd, cwd=cwd)
            rc = self._runner(self.paths, cmd, binds, in_fd, out_fd, err_fd)
            conn.sendall(struct.pack("!i", int(rc)))
        except Exception as e:
            if len(fds) == 3:
                try:
                    os.write(int(fds[2]), f"tulsi-home-sudo: {e}\n".encode("utf-8"))
                except OSError:
                    pass
            try:
                conn.sendall(struct.pack("!i", 126))
            except OSError:
                pass
        finally:
            for fd in fds:
                try:
                    os.close(fd)
                except OSError:
                    pass


def client_main(argv: list[str]) -> int:
    cmd = strip_sudo_flags(argv)
    if not cmd:
        return 0
    sock_path = os.environ.get(SOCK_ENV, "")
    if not sock_path:
        sys.stderr.write("tulsi-home-sudo: no active tulsi-home bridge socket\n")
        return 126
    payload = json.dumps({"argv": cmd, "cwd": os.getcwd()}).encode("utf-8")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.connect(sock_path)
        sock.sendmsg(
            [payload],
            [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [0, 1, 2]))],
        )
        buf = b""
        while len(buf) < 4:
            chunk = sock.recv(4 - len(buf))
            if not chunk:
                return 126
            buf += chunk
        (rc,) = struct.unpack("!i", buf)
        return rc


if __name__ == "__main__":
    sys.exit(client_main(sys.argv[1:]))