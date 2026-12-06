"""Every page loads with Kirigami, without QML warnings, and the window is titled as
the GTK one ("Software Center"), which the VM tests and window rules look for."""

from __future__ import annotations

from importlib import resources

import pytest

from PySide6.QtCore import QtMsgType, QUrl, qInstallMessageHandler


@pytest.fixture
def engine(qapp, store):
    from PySide6.QtQml import QQmlApplicationEngine

    warnings: list[str] = []

    def handler(kind, _context, text):
        if kind != QtMsgType.QtDebugMsg and ("qml" in text.lower() or "file:" in text):
            warnings.append(text)

    previous = qInstallMessageHandler(handler)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("store", store)
    engine.rootContext().setContextProperty("windowTitle", "Software Center")
    engine.load(QUrl.fromLocalFile(str(resources.files("sonic_software_center").joinpath("qml", "Main.qml"))))
    yield engine, warnings
    qInstallMessageHandler(previous)
    for root in engine.rootObjects():
        root.deleteLater()


def test_main_window_loads(engine, store, qapp):
    engine, warnings = engine
    roots = engine.rootObjects()
    assert roots, warnings
    window = roots[0]
    assert window.property("title") == "Software Center"
    for page in [r["name"] for r in store.pages_model.rows()]:
        store.showPage(page)
        qapp.processEvents()
    store.search("cowsay")
    store.confirmRequested.emit("Install cowsay?", ["Install cowsay"], "Install")
    store.licenseRequested.emit("x", "y", "https://z")
    store.errorRequested.emit("It failed", "first line\nmore", "")
    # Milestone 2's pages and dialogs: every page is in the stack even when its program
    # isn't installed here (it is then not in the sidebar).
    for page in ("ai", "express", "home-system"):
        store._page = page
        store.pageChanged.emit()
        qapp.processEvents()
    store.prompts.ask("Arch Linux doesn't have everything it needs", "libfoo", "Install Anyway", lambda _y: None)
    store.prompts.tell("Express's history", "No changes yet.")
    store.review.ask({"builds": [{"base": "neofetch", "from": "aur", "explicit": ["neofetch"],
                                  "commit": "c", "pkgbuild": "pkgname=neofetch"}]}, lambda _b: None)
    store.home.generationsReady.emit("btrfs", [{"n": 1, "when": "2026-12-05 10:00", "before": "install x"}])
    qapp.processEvents()
    assert warnings == []


@pytest.mark.parametrize("qml,context", [
    ("Try.qml", "trial"),
    ("Approve.qml", "request"),
])
def test_try_and_approve_windows_load(qapp, qml, context):
    import json

    from PySide6.QtQml import QQmlApplicationEngine

    from sonic_software_center.approve_window import Request
    from sonic_software_center.mainthread import MainThread
    from sonic_software_center.try_window import Trial
    from tulsi_software.approval import parse_request

    warnings: list[str] = []
    previous = qInstallMessageHandler(
        lambda kind, _c, text: warnings.append(text) if kind != QtMsgType.QtDebugMsg else None)
    objects = {"trial": lambda: Trial("sl", "sl", MainThread()),
               "request": lambda: Request(parse_request(json.dumps({"changes": ["+ package vlc"], "diff": "+a"})))}
    engine = QQmlApplicationEngine()
    obj = objects[context]()
    engine.rootContext().setContextProperty(context, obj)
    engine.load(QUrl.fromLocalFile(str(resources.files("sonic_software_center").joinpath("qml", qml))))
    qapp.processEvents()
    qInstallMessageHandler(previous)
    roots = engine.rootObjects()
    assert roots, warnings
    assert roots[0].property("title") == {"trial": "Try sl", "request": "Approve System Change"}[context]
    assert [w for w in warnings if "qml" in w.lower() or "file:" in w] == []
    for root in roots:
        root.deleteLater()
