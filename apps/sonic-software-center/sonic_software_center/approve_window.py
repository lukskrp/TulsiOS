"""ocimum-approve, SonicDE's window (ADR 0066): asks the person to approve a system
change an AI agent requested (used by tulsi-mcp). As the GTK one (approve.py): the
request on stdin, exit 0 approved, 1 rejected or closed, 2 invalid input. Reject is
the default: Enter never approves by accident."""

from __future__ import annotations

import os
import sys
from importlib import resources

from PySide6.QtCore import Property, QObject, Slot

from tulsi_software.approval import APPROVED, INVALID, REJECTED, diff_lines, parse_request
from tulsi_software.model import describe_change


class Request(QObject):
    def __init__(self, request: dict):
        super().__init__()
        self._r = request
        self.result = REJECTED

    title = Property(str, lambda self: self._r["title"], constant=True)
    requester = Property(str, lambda self: self._r["requester"], constant=True)
    reason = Property(str, lambda self: self._r["reason"], constant=True)
    changes = Property(list, lambda self: [describe_change(c) for c in self._r["changes"]], constant=True)
    diff = Property(list, lambda self: [{"text": t, "kind": k} for t, k in diff_lines(self._r["diff"] or "")],
                    constant=True)

    @Slot()
    def approve(self) -> None:
        self.result = APPROVED


def main() -> int:
    try:
        request = parse_request(sys.stdin.read())
    except ValueError as e:
        print(f"ocimum-approve: invalid request: {e}", file=sys.stderr)
        return INVALID
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QIcon
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv[:1])
    app.setWindowIcon(QIcon.fromTheme("dialog-warning"))
    if not os.environ.get("QT_QUICK_CONTROLS_STYLE"):
        QQuickStyle.setStyle("org.kde.desktop")
    req = Request(request)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("request", req)
    engine.load(QUrl.fromLocalFile(str(resources.files(__package__).joinpath("qml", "Approve.qml"))))
    if not engine.rootObjects():
        return REJECTED
    app.exec()
    return req.result
