"""Try a package without installing it (ADR 0057), SonicDE's window (ADR 0066).

usage: tulsi-try ATTR PROGRAM

As the GTK one (try_app.py): Nix fetches the package into the store, links nothing,
and runs PROGRAM from it (a program without a window in a terminal); Install hands it
to the Software Center's own install, with its confirmation and licence.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from importlib import resources
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from tulsi_i18n import _
from tulsi_software.trying import build_command, run_command, store_path

from .mainthread import MainThread


def fetch(attr: str, on_line) -> tuple[bool, str]:
    """Runs nix (in a worker thread); (True, store path) or (False, why). Its progress
    lines go to on_line as they come."""
    try:
        proc = subprocess.Popen(build_command(attr), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    except OSError as e:
        return False, str(e)
    lines: list[str] = []

    def read_err() -> None:
        for line in proc.stderr:
            lines.append(line.rstrip())
            on_line(line.strip()[:200])

    reader = threading.Thread(target=read_err, daemon=True)
    reader.start()
    out = proc.stdout.read()
    proc.wait()
    reader.join(timeout=2)
    path = store_path(out)
    if proc.returncode != 0 or path is None:
        return False, "\n".join(lines[-3:]) or _("Nix could not get it.")
    return True, str(path)


class Trial(QObject):
    changed = Signal()
    closeRequested = Signal()

    def __init__(self, attr: str, program: str, main: MainThread):
        super().__init__()
        self._attr, self._program, self._main = attr, program, main
        self._heading = _("Getting {attr} to try…").format(attr=attr)
        self._text = _("Nothing is installed.")
        self._detail = ""
        self._busy = True
        self._can_install = False

    attr = Property(str, lambda self: self._attr, constant=True)
    heading = Property(str, lambda self: self._heading, notify=changed)
    text = Property(str, lambda self: self._text, notify=changed)
    detail = Property(str, lambda self: self._detail, notify=changed)
    busy = Property(bool, lambda self: self._busy, notify=changed)
    canInstall = Property(bool, lambda self: self._can_install, notify=changed)

    def _set(self, **values) -> None:
        for k, v in values.items():
            setattr(self, "_" + k, v)
        self.changed.emit()

    def start(self) -> None:
        def line(text: str) -> None:
            self._main.post(lambda: self._set(detail=text))

        self._main.background(lambda: fetch(self._attr, line), self._fetched)

    def _fetched(self, result: tuple[bool, str]) -> None:
        ok, value = result
        if not ok:
            return self._failed(value)
        out = Path(value)
        cmd = run_command(out, self._program)
        if cmd is None or not (out / "bin" / self._program).exists():
            return self._failed(_("{program} isn't in the package.").format(program=self._program))
        subprocess.Popen(cmd, start_new_session=True)
        self._set(heading=_("Trying {attr}.").format(attr=self._attr),
                  text=_("It isn't installed: when you close it, it's gone (the download is cleaned up "
                         "later). Like it? Install it."),
                  detail="", busy=False, can_install=True)

    def _failed(self, why: str) -> None:
        self._set(heading=_("{attr} can't be tried.").format(attr=self._attr), text="", detail=why, busy=False)

    @Slot()
    def install(self) -> None:
        """The Software Center's own install, with its confirmation (and licence); it
        is started first if it was closed meanwhile."""
        from .actions import forward

        def work() -> None:
            for attempt in range(40):
                if forward("install", self._attr):
                    return
                if attempt == 0:
                    subprocess.Popen(["ocimum-software-center"], start_new_session=True)
                time.sleep(0.25)

        self._main.background(work, lambda _r: self.closeRequested.emit())


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QIcon
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv[:1])
    app.setWindowIcon(QIcon.fromTheme("system-software-install"))
    if not os.environ.get("QT_QUICK_CONTROLS_STYLE"):
        QQuickStyle.setStyle("org.kde.desktop")
    trial = Trial(sys.argv[1], sys.argv[2], MainThread())
    trial.closeRequested.connect(app.quit)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("trial", trial)
    engine.load(QUrl.fromLocalFile(str(resources.files(__package__).joinpath("qml", "Try.qml"))))
    if not engine.rootObjects():
        return 1
    trial.start()
    app.exec()
    return 0
