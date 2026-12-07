"""One long command at a time (tulsi-home, tulsi-express), as the GTK version's
RunDialog (home_ui.py): its progress in a log under a busy indicator, a status
line from the program's own sentences, and Cancel as Ctrl+C (SIGINT), so
tulsi-home can put a change stopped part-way back as it was."""

from __future__ import annotations

import signal
import subprocess
import sys
import threading
from typing import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from tulsi_i18n import _

from .mainthread import MainThread

OnDone = Callable[[bool, str, str], None]


def log(text: str) -> None:
    print(f"software-center: {text}", file=sys.stderr, flush=True)


def status_of(line: str) -> str | None:
    """tulsi-home's own sentences ("Building neofetch…") make the status; pacman's lines don't."""
    text = line.strip()
    if text and (text.endswith("…") or text.startswith("tulsi home:")):
        return text.removeprefix("tulsi home: ")
    return None


def error_of(stderr: list[str], ok: bool) -> str:
    """The last thing tulsi-home said it couldn't do, or a general sentence."""
    errors = [line.strip().removeprefix("tulsi home: ") for line in stderr if line.startswith("tulsi home:")]
    return errors[-1] if errors else ("" if ok else _("It didn't work; see Details."))


class Runner(QObject):
    changed = Signal()
    lineAdded = Signal(str)
    logCleared = Signal()

    def __init__(self, main: MainThread):
        super().__init__()
        self._main = main
        self._proc: subprocess.Popen | None = None
        self._title = ""
        self._status = ""
        self._shown = False

    title = Property(str, lambda self: self._title, notify=changed)
    status = Property(str, lambda self: self._status, notify=changed)
    shown = Property(bool, lambda self: self._shown, notify=changed)
    running = Property(bool, lambda self: self._proc is not None and self._proc.poll() is None, notify=changed)

    def start(self, argv: list[str], title: str, doing: str, on_done: OnDone, json_out: bool = False) -> None:
        """Runs argv; on_done(ok, stdout, error) on the main thread. With json_out the
        standard output is the answer, not progress, and isn't shown."""
        self._title, self._status, self._shown = title, doing, True
        self.logCleared.emit()
        log("running: " + " ".join(argv))
        try:
            self._proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, text=True)
        except OSError as e:
            self._proc = None
            self._shown = False
            self.changed.emit()
            on_done(False, "", str(e))
            return
        self.changed.emit()
        proc, out, err = self._proc, [], []

        def read(stream, into: list[str], show: bool) -> None:
            for line in stream:
                into.append(line)
                if show:
                    self._main.post(lambda line=line: self._add(line))

        readers = [threading.Thread(target=read, args=(proc.stdout, out, not json_out), daemon=True),
                   threading.Thread(target=read, args=(proc.stderr, err, True), daemon=True)]
        for r in readers:
            r.start()

        def wait() -> None:
            proc.wait()
            for r in readers:
                r.join(timeout=5)
            ok = proc.returncode == 0
            self._main.post(lambda: self._finish(ok, "".join(out), error_of(err, ok), on_done))

        threading.Thread(target=wait, daemon=True).start()

    def _add(self, line: str) -> None:
        status = status_of(line)
        if status:
            self._status = status
            self.changed.emit()
        self.lineAdded.emit(line.rstrip("\n"))

    def _finish(self, ok: bool, out: str, error: str, on_done: OnDone) -> None:
        log(f"finished: ok={ok} {error}")
        self._proc = None
        self._shown = False
        self.changed.emit()
        on_done(ok, out, error)

    @Slot()
    def cancel(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._status = _("Stopping…")
            self.changed.emit()
            self._proc.send_signal(signal.SIGINT)
