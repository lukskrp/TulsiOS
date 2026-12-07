"""tulsi-windows-box: the Windows Box app and its commands (ADR 0060).

  tulsi-windows-box                 the window (the setup wizard the first time)
  tulsi-windows-box --open FILE     run a Windows program (e.g. a downloaded setup.exe)
  tulsi-windows-box --run ID        a Windows program from the menu
  tulsi-windows-box --desktop       the whole Windows screen
  tulsi-windows-box --refresh-apps  put Windows' Start menu programs in TulsiOS's menu
  tulsi-windows-box --status        prints the state (exit 0 when Windows is ready)
  tulsi-windows-box --stop          shut Windows down
  tulsi-windows-box container-run   (the systemd user unit's ExecStart)
  tulsi-windows-box idle-check      (the timer: shut Windows down when unused)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import config, container, launchers, rdp, shares
from tulsi_i18n import _

START_TIMEOUT = 300          # a cold boot of an installed Windows


def notify(text: str) -> None:
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Windows Box", "-i", "computer", "Windows Box", text],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def state() -> str:
    """off: tulsi.windowsBox.enable is off; new: not set up; installing; stopped; ready;
    starting."""
    if config.system() is None:
        return "off"
    s = config.Settings.load()
    if s is None or not s.notice_accepted:
        return "new"
    port = config.ports()[0]
    if not s.installed:
        if container.installed(config.home()):
            s.installed = True
            s.save()
        else:
            return "installing" if container.running() else "stopped-installing"
    if not container.running():
        return "stopped"
    return "ready" if container.rdp_ready(port) else "starting"


def touch_used() -> None:
    p = config.home() / "last-used"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.touch()


def ensure_running() -> bool:
    """Starts Windows if needed and waits until it accepts connections."""
    port = config.ports()[0]
    if container.rdp_ready(port):
        return True
    if not container.running():
        notify(_("Starting Windows… the first program takes a minute."))
        container.start()
    return container.wait_ready(port, START_TIMEOUT)


def connect(target: rdp.Target | None, wait: bool = True, timeout: float | None = None) -> int:
    s = config.Settings.load()
    sysconf = config.system()
    if s is None or sysconf is None:
        return 3
    touch_used()
    if not ensure_running():
        notify(_("Windows didn't start. Open Windows Box to see why."))
        return 4
    found = session_shares(s)
    shares.ensure(found)
    lines = rdp.args(config.ports()[0], s.username, config.password(), target, rdp.scale_factor(),
                     shares.drive_args(found))
    proc = subprocess.Popen([sysconf.freerdp, "/args-from:stdin"], stdin=subprocess.PIPE, text=True)
    assert proc.stdin is not None
    proc.stdin.write("\n".join(lines) + "\n")
    proc.stdin.close()
    if not wait:
        return 0
    try:
        code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.terminate()
        code = 124
    touch_used()
    return code


def session_shares(s: config.Settings) -> list[shares.Share]:
    """The folders Windows sees in a session, from the person's choice."""
    return shares.shares(os.path.expanduser("~"), s.share_home, s.shared_folders, str(apps_dir()))


def open_file(path: str) -> int:
    path = os.path.abspath(path)
    s = config.Settings.load() or config.Settings()
    found = session_shares(s)
    try:
        win = shares.windows_path(path, found)
    except shares.PathError:
        # In a folder Windows can't see (not shared, a USB stick, /tmp): copy it
        # into ~/Downloads/Windows Box, which Windows always sees.
        dest_dir = Path(shares.inbox(os.path.expanduser("~")))
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / os.path.basename(path)
        if os.path.abspath(dest) != path:
            shutil.copy2(path, dest)
        win = shares.windows_path(str(dest), found)
    return connect(target_for(win, Path(path).stem))


def target_for(win_path: str, name: str) -> rdp.Target:
    """An .msi is installed by msiexec; anything else runs itself."""
    if win_path.lower().endswith(".msi"):
        return rdp.Target(program="C:\\Windows\\System32\\msiexec.exe", name=name,
                          cmd=f'/i "{win_path}"')
    return rdp.Target(program=win_path, name=name)


def apps_dir() -> Path:
    return config.home() / "apps"


def refresh_apps() -> int:
    """Runs tulsi-apps.ps1 in Windows (hidden), then adds every program to the menu
    that isn't there yet."""
    out = apps_dir()
    out.mkdir(parents=True, exist_ok=True)
    s = config.Settings.load() or config.Settings()
    win_out = shares.windows_path(str(out), session_shares(s))
    ps = "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
    cmd = (f"-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden "
           f"-File C:\\OEM\\tulsi-apps.ps1 -Out {win_out}")
    before = (out / "apps.json").stat().st_mtime if (out / "apps.json").exists() else 0
    code = connect(rdp.Target(program=ps, name="Windows Box", cmd=cmd), timeout=180)
    found = launchers.load(out)
    if (out / "apps.json").exists() and (out / "apps.json").stat().st_mtime > before:
        for app in found:
            launchers.add(app, out)
        return 0
    return code or 1


def idle_check() -> int:
    s = config.Settings.load()
    if s is None or not s.installed or not container.running():
        return 0
    mine = subprocess.run(["pgrep", "-u", str(os.getuid()), "-f",
                           r"tulsi-windows-box (--run|--open|--desktop|--refresh-apps)"],
                          capture_output=True, text=True).stdout.split()
    if any(pid != str(os.getpid()) for pid in mine):
        touch_used()
        return 0
    used = config.home() / "last-used"
    last = used.stat().st_mtime if used.exists() else 0
    if time.time() - last > s.idle_minutes * 60:
        container.stop()
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tulsi-windows-box", description="Windows Box (ADR 0060)")
    p.add_argument("command", nargs="?", choices=["container-run", "idle-check"])
    p.add_argument("--open", metavar="FILE")
    p.add_argument("--run", metavar="ID")
    p.add_argument("--desktop", action="store_true")
    p.add_argument("--refresh-apps", action="store_true")
    p.add_argument("--status", action="store_true")
    p.add_argument("--stop", action="store_true")
    a = p.parse_args(argv)

    if a.command == "container-run":
        return container.container_run()
    if a.command == "idle-check":
        return idle_check()
    if a.status:
        st = state()
        print(st)
        return 0 if st == "ready" else 1
    if a.stop:
        return 0 if container.stop() else 1

    ready = state() in ("ready", "stopped", "starting")
    if a.open and ready:
        return open_file(a.open)
    if a.run and ready:
        app = launchers.find(apps_dir(), a.run)
        if app is None:
            print(_("No Windows program {id!r}: open Windows Box and refresh its programs.").format(id=a.run),
                  file=sys.stderr)
            return 2
        return connect(rdp.Target(program=app.program, name=app.name, cmd=app.args))
    if a.desktop and ready:
        return connect(None)
    if a.refresh_apps and ready:
        return refresh_apps()

    # Not set up yet (or no command): the window, which finishes the setup and
    # then opens the file it was asked to.
    from . import window
    return window.main(open_after=a.open)


if __name__ == "__main__":
    sys.exit(main())
