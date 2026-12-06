"""The Qt Software Center's behaviour, as the GTK window's (ADR 0066), against a fake tulsid."""

from tulsi_software.model import ops_install


def asked(store):
    """Collects what the store asks QML (confirm, licence, error)."""
    seen = {"confirm": [], "license": [], "error": []}
    store.confirmRequested.connect(lambda *a: seen["confirm"].append(a))
    store.licenseRequested.connect(lambda *a: seen["license"].append(a))
    store.errorRequested.connect(lambda *a: seen["error"].append(a))
    return seen


def test_state_marks_installed_rows(store):
    assert store.installed == {"vlc"}
    featured = {r["attr"]: r for s in store.featured_sections for r in s.packages.rows()}
    assert featured["vlc"]["installed"] is True and featured["vlc"]["canTry"] is False
    assert store.extensions == [("firefox", "ublock@x")]


def test_install_asks_then_applies_then_offers_undo(store, fake):
    seen = asked(store)
    store.install("cowsay")
    assert seen["confirm"] == [("Install cowsay?", ["Install cowsay"], "Install")]
    assert "Apply" not in fake.names()
    store.answerConfirm(True)
    assert ("Apply", ops_install("cowsay")) in fake.calls
    assert store.busy and store.progressShown and store.progressRunning
    lines = []
    store.logAppended.connect(lines.append)
    fake.progress.emit(7, "building cowsay")
    fake.progress.emit(99, "someone else's job")
    assert lines == ["building cowsay"] and store.progressStatus == "building cowsay"
    fake.state["packages"].append("cowsay")
    fake.finished.emit(7, True, "")
    assert not store.busy and not store.progressRunning
    assert store.messageText == "cowsay was installed." and store.messageUndo
    assert "cowsay" in store.installed


def test_cancel_applies_nothing(store, fake):
    asked(store)
    store.install("cowsay")
    store.answerConfirm(False)
    assert "Apply" not in fake.names() and not store.busy


def test_one_change_at_a_time(store, fake):
    asked(store)
    store.install("cowsay")
    store.answerConfirm(True)
    store.remove("vlc")
    assert store.messageError and store.messageText == "Another change is still being applied."


def test_a_licence_is_accepted_before_the_change(store, fake):
    seen = asked(store)
    store.install("claude-code")
    assert seen["license"] == [("claude-code", "Anthropic terms", "https://x/terms")]
    assert seen["confirm"] == []
    store.answerLicense(True)
    assert seen["confirm"]
    plan = next(c for c in fake.calls if c[0] == "Plan")
    assert plan[1] == ops_install("claude-code", accept_license=True)


def test_refused_licence_changes_nothing(store, fake):
    asked(store)
    store.install("claude-code")
    store.answerLicense(False)
    assert "Plan" not in fake.names()


def test_a_failed_change_says_so(store, fake):
    seen = asked(store)
    store.install("cowsay")
    store.answerConfirm(True)
    fake.finished.emit(7, False, "error: build failed\nlong log")
    assert store.messageError and store.progressFailed
    assert seen["error"] == [("The change could not be applied", "error: build failed\nlong log", "")]


def test_not_authorized(store, fake):
    from sonic_software_center.client import TulsiError

    fake.error = TulsiError("NotAuthorized", "no")
    store.install("cowsay")
    assert store.messageText == "You are not allowed to change the system."


def test_undo_latest_and_one_change(store, fake):
    seen = asked(store)
    store.requestUndo()
    assert seen["confirm"][-1] == ("Undo the latest change?", ["Install cowsay"], "Undo")
    store.answerConfirm(True)
    assert "Undo" in fake.names()
    fake.finished.emit(7, True, "")
    assert not store.messageUndo  # an undo isn't offered to be undone
    store.undoChange("b2", "tulsi: install cowsay")
    assert seen["confirm"][-1] == ("Undo “Install cowsay”?", ["Remove cowsay"], "Undo")
    store.answerConfirm(True)
    assert ("UndoChange", "b2") in fake.calls


def test_history_rows(store, fake):
    store.showPage("history")
    rows = store.history_model.rows()
    assert [r["title"] for r in rows] == ["Install cowsay", "Initial"]
    # A short history ends where it starts: that one can't be undone.
    assert [r["canUndo"] for r in rows] == [True, False]
    assert "by alice" in rows[0]["meta"] and store.historyCanUndo


def test_search_and_windows_equivalents(store, fake):
    store.search("x")  # too short
    assert store.searchState == "hint"
    store.search("cowsay")
    assert store.searchState == "results"
    assert [r["attr"] for r in store.search_model.rows()] == ["cowsay"]
    fake.search_results = []
    store.search("photoshop")
    assert store.searchState == "results" and store.searchNote.startswith("Instead of")
    assert store.search_model.count >= 1


def test_all_software_pages(store, fake):
    store.showPage("all")
    assert ("Browse", 0, 50, "", True) in fake.calls
    assert store.browseState == "list" and store.browseCanNext and not store.browseCanPrevious
    store.browseTurn(1)
    assert fake.calls[-1] == ("Browse", 50, 50, "", True)
    store.browseLoad(0, "K")
    assert fake.calls[-1] == ("Browse", 0, 50, "k", True)
    store.setBrowseNested(True)
    assert fake.calls[-1] == ("Browse", 0, 50, "", False)


def test_pages_and_upgrade(store, fake):
    names = [r["name"] for r in store.pages_model.rows()]
    assert names[0] == "featured" and names[-6:] == ["search", "ai", "installed", "extensions", "updates", "history"]
    assert any(n.startswith("cat-") for n in names)
    category = next(n for n in names if n.startswith("cat-"))
    store.showPage(category)
    assert store.currentSection.page == category and store.pageTitle
    store.showPage("updates")
    assert store.updatesCanUpgrade and store.updatesTitle.startswith("TulsiOS 0.5.0")
    seen = asked(store)
    store.requestUpgrade()
    assert seen["confirm"][-1][2] == "Upgrade"
    store.answerConfirm(True)
    assert "Upgrade" in fake.names()


def test_extensions(store, fake):
    seen = asked(store)
    store.showPage("extensions")
    assert store.extensions_model.rows()[0]["extId"] == "ublock@x"
    store.addExtensionLink("https://chromewebstore.google.com/detail/x/abcdefghijklmnopabcdefghijklmnop")
    assert seen["confirm"] or store.messageError


def test_automatic_setting(store, tmp_path):
    assert store.automatic is False
    store.setAutomatic(True)
    assert store.automatic is True and (tmp_path / "config/tulsi/run-anyway-automatically").exists()
