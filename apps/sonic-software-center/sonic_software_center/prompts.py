"""Questions and messages for QML from anywhere in the app (the home system, Express,
the wizard later): one "ask" (Cancel or an action, Cancel the default) and one
"tell" (a message, maybe an error), answered back here. GTK's dialogs block; these
continue in the callback."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Signal, Slot


class Prompts(QObject):
    # title, text, action label (Cancel is the other button and the default)
    askRequested = Signal(str, str, str)
    # title, text, is an error
    tellRequested = Signal(str, str, bool)

    def __init__(self):
        super().__init__()
        self._then: Callable[[bool], None] | None = None

    def ask(self, title: str, text: str, action: str, then: Callable[[bool], None]) -> None:
        self._then = then
        self.askRequested.emit(title, text, action)

    @Slot(bool)
    def answer(self, yes: bool) -> None:
        then, self._then = self._then, None
        if then is not None:
            then(yes)

    def tell(self, title: str, text: str = "", error: bool = False) -> None:
        self.tellRequested.emit(title, text, error)
