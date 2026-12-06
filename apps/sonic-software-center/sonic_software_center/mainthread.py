"""Running work off the UI thread and its result back on it.

The GTK version uses threads plus GLib.idle_add; here a signal emitted from the
worker reaches a QObject that lives in the main thread, which Qt queues."""

from __future__ import annotations

import threading
from typing import Any, Callable

from PySide6.QtCore import QObject, Signal, Slot


class MainThread(QObject):
    _posted = Signal(object)

    def __init__(self):
        super().__init__()
        self._posted.connect(self._run)

    @Slot(object)
    def _run(self, fn: Callable[[], Any]) -> None:
        fn()

    def post(self, fn: Callable[[], Any]) -> None:
        """Runs fn() on the main thread, soon (safe to call from any thread)."""
        self._posted.emit(fn)

    def background(self, work: Callable[[], Any], done: Callable[[Any], None],
                   failed: Callable[[Exception], None] | None = None) -> None:
        """work() in a thread; done(result) or failed(error) on the main thread."""

        def run() -> None:
            try:
                result = work()
            except Exception as e:  # noqa: BLE001 - reported to the caller
                if failed is not None:
                    self.post(lambda: failed(e))
                return
            self.post(lambda: done(result))

        threading.Thread(target=run, daemon=True).start()
