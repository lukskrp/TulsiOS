"""Entry point of the Qt Software Center (ADR 0066), the same as the GTK one's:

    ocimum-software-center [--page NAME | --history | --upgrade | --version]

One instance: it owns org.tulsi.SoftwareCenter on the session bus and answers
org.gtk.Actions (actions.py). A second start hands its request to the first and
exits, as Gtk.Application does.
"""

from __future__ import annotations

import json
import os
import sys
from importlib import resources

from . import APP_ID, __version__
from tulsi_i18n import _
from .actions import Actions, forward

WINDOW_TITLE = _("Software Center")


def requested(argv: list[str]) -> tuple[str, str | None] | None:
    """The action the command line asks for: --page NAME, --history or --upgrade."""
    if "--page" in argv:
        i = argv.index("--page")
        if i + 1 < len(argv):
            return "show-page", argv[i + 1]
    if "--history" in argv:
        return "history", None
    if "--upgrade" in argv:
        return "upgrade", None
    return None


def main() -> int:
    if "--version" in sys.argv:
        print(f"ocimum-software-center {__version__} (Qt)")
        return 0
    request = requested(sys.argv)

    from PySide6.QtCore import QCoreApplication, QUrl
    from PySide6.QtGui import QIcon
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtWidgets import QApplication

    QCoreApplication.setOrganizationName("TulsiOS")
    QCoreApplication.setApplicationName(APP_ID)
    app = QApplication(sys.argv)
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QIcon.fromTheme("system-software-install"))
    # Plasma's look (SonicDE's own controls), unless the environment chose one.
    if not os.environ.get("QT_QUICK_CONTROLS_STYLE"):
        QQuickStyle.setStyle("org.kde.desktop")

    store_ref: dict = {}

    def handle(action: str, value: str | None) -> None:
        store = store_ref.get("store")
        if store is None:
            return
        if action == "install":
            store.install(value)
        elif action == "remove":
            store.remove(value)
        elif action == "service":
            store.enableService(value)
        elif action == "add-extension":
            store.showPage("extensions")
            store.addExtensionLink(value)
        elif action == "apply-ops":
            try:
                data = json.loads(value)
                ops, label = data["ops"], data.get("label") or _("Applying changes")
            except (ValueError, KeyError, TypeError) as e:
                store.show_message(_("Invalid change request: {error}").format(error=e), error=True)
                return
            store.apply_ops(ops, label)
        elif action == "install-file":
            store.openAdopt("file", value)
        elif action == "search":
            store.showSearch(value)
        elif action == "show-page":
            if store.has_page(value):
                store.showPage(value)
        elif action == "undo":
            store.requestUndo()
        elif action == "undo-change":
            commit, _unused, summary = value.partition(" ")
            store.undoChange(commit, summary)
        elif action == "history":
            store.showHistory()
        elif action == "upgrade":
            store.showUpdates()
        elif action == "quit":
            app.quit()
            return
        store.raiseRequested.emit()

    actions = Actions(handle)
    if not actions.register():
        # Another Software Center runs: give it the request (or just show it).
        action, value = request or ("show-page", "")
        return 0 if forward(action, value) else 1

    from .client import Client
    from .mainthread import MainThread
    from .store import Store

    main_thread = MainThread()
    try:
        client = Client(main=main_thread)
    except Exception as e:  # noqa: BLE001 - shown, then quit
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.critical(None, _("Cannot connect to the system bus"), str(e))
        return 1
    store = Store(client, main_thread)
    store_ref["store"] = store

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("store", store)
    engine.rootContext().setContextProperty("windowTitle", WINDOW_TITLE)
    qml = resources.files(__package__).joinpath("qml", "Main.qml")
    engine.load(QUrl.fromLocalFile(str(qml)))
    if not engine.rootObjects():
        return 1
    if request is not None:
        handle(*request)
    return app.exec()
