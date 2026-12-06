"""A Qt application for every test, and a tulsid stand-in the store can talk to."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from sonic_software_center.client import TulsiError  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


class FakeClient(QObject):
    """Answers like tulsid, at once. `calls` records what the store asked."""

    progress = Signal("qulonglong", str)
    finished = Signal("qulonglong", bool, str)

    def __init__(self):
        super().__init__()
        self.calls: list[tuple] = []
        self.state = {"packages": ["vlc"], "keepSources": [], "browserExtensions": {"firefox": ["ublock@x"]}}
        self.infos = {"claude-code": {"attr": "claude-code", "pname": "claude-code", "unfree": True,
                                      "license": {"name": "Anthropic terms", "url": "https://x/terms"}}}
        self.plan_reply = {"changes": ["+ package cowsay"]}
        self.next_job = 7
        self.history_entries = [
            {"commit": "b2", "summary": "tulsi: install cowsay", "time": 0, "by": "alice"},
            {"commit": "a1", "summary": "tulsi: initial", "time": 0, "by": "root"},
        ]
        self.search_results = [{"attr": "cowsay", "pname": "cowsay", "version": "3.8"}]
        self.error: TulsiError | None = None

    def _answer(self, name, on_ok, on_error, value):
        self.calls.append((name,))
        if self.error is not None:
            on_error(self.error)
        else:
            on_ok(value)

    def get_state(self, ok, err):
        self._answer("GetState", ok, err, self.state)

    def search(self, query, limit, ok, err):
        self.calls.append(("Search", query, limit))
        ok(self.search_results)

    def browse(self, offset, limit, start, top, ok, err):
        self.calls.append(("Browse", offset, limit, start, top))
        ok({"total": 120, "offset": offset, "packages": [{"attr": "a", "pname": "a"}]})

    def package_info(self, attr, ok, err):
        self.calls.append(("PackageInfo", attr))
        info = self.infos.get(attr)
        ok(info) if info else err(TulsiError("NotFound", attr))

    def plan(self, ops, ok, err):
        self.calls.append(("Plan", ops))
        if self.error is not None:
            err(self.error)
        else:
            ok(self.plan_reply)

    def apply(self, ops, ok, err):
        self.calls.append(("Apply", ops))
        ok(self.next_job)

    def undo(self, ok, err):
        self.calls.append(("Undo",))
        ok(self.next_job)

    def undo_change(self, commit, ok, err):
        self.calls.append(("UndoChange", commit))
        ok(self.next_job)

    def plan_undo(self, commit, ok, err):
        self.calls.append(("PlanUndo", commit))
        ok({"changes": ["- package cowsay"]})

    def history(self, limit, ok, err):
        self.calls.append(("History", limit))
        ok(self.history_entries[:limit])

    def check_upgrade(self, ok, err):
        self.calls.append(("CheckUpgrade",))
        ok({"following": "stable", "currentVersion": "0.4.0", "availableVersion": "0.5.0", "available": True})

    def upgrade(self, ok, err):
        self.calls.append(("Upgrade",))
        ok(self.next_job)

    def names(self):
        return [c[0] for c in self.calls]


@pytest.fixture
def fake():
    return FakeClient()


@pytest.fixture
def store(qapp, fake, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    from sonic_software_center.mainthread import MainThread
    from sonic_software_center.store import Store

    return Store(fake, MainThread())
