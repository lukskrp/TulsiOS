"""Everything the main window does, for QML (ADR 0066). Ported from the GTK window
(ocimum_software_center/window.py), page by page and with the same change flow:

    Plan -> "Confirm Changes" -> Apply -> the progress panel follows Progress
    signals -> on Finished refresh everything and offer Undo.

GTK's dialogs block until answered; here the store asks QML with a signal
(confirmRequested, licenseRequested) and continues in answerConfirm/answerLicense.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Any, Callable

from PySide6.QtCore import Property, QFileSystemWatcher, QObject, QTimer, Signal, Slot

from tulsi_i18n import _, ngettext
from tulsi_software import adopt_settings, categories, equivalents, featured, webapps
from tulsi_software.links import LinkError, firefox_extension_id, parse_extension_link
from tulsi_software.model import (
    BROWSER_TITLES,
    MAX_RESULTS,
    JobTracker,
    Package,
    describe_change,
    done_text,
    extensions_of,
    history_by,
    history_title,
    normalize_query,
    ops_add_extension,
    ops_enable_service,
    ops_install,
    ops_keep_source,
    ops_remove,
    ops_remove_extension,
    relative_time,
    upgrade_status,
)

from .client import Client, TulsiError
from .express import Express
from .home import HomeSystem, Review
from .mainthread import MainThread
from .models import PackageModel, RowModel
from .prompts import Prompts
from .runner import Runner

HISTORY_LIMIT = 50
# The pages of the GTK window, in its order; None draws a line in the sidebar.
# Express and My Home System only when their programs are installed. Icon names are
# Breeze's (SonicDE's theme), which lacks some of the GTK version's -symbolic ones.
FIXED_PAGES_AFTER = [
    None,
    ("search", _("Search"), "system-search-symbolic"),
    ("ai", _("AI Agents"), "org.tulsi.AIAgents"),
    ("express", _("Express"), "media-seek-forward"),
    ("home-system", _("My Home System"), "user-home"),
    ("installed", _("Installed"), "emblem-ok-symbolic"),
    ("extensions", _("Extensions"), "preferences-plugin"),
    ("updates", _("Updates"), "system-software-update"),
    ("history", _("History"), "view-history"),
]


def _gpu_kind() -> str:
    """This computer's graphics, for an engine's build (as the GTK window does)."""
    from tulsi_software import ai_check

    try:
        return ai_check.gpu_kind(ai_check.detect(use_nvidia_smi=False))
    except Exception:  # noqa: BLE001 - a guess failing must not stop the window
        return ""


class Section(QObject):
    """A heading, its intro and its packages (Featured, a category, an AI Agents section)."""

    def __init__(self, title: str, intro: str, icon: str = "", page: str = "", parent=None,
                 kind: str = "", newest: QObject | None = None):
        super().__init__(parent)
        self._title, self._intro, self._icon, self._page = title, intro, icon, page
        self._kind, self._newest = kind, newest
        self.packages = PackageModel(self)

    @Property(str, constant=True)
    def kind(self) -> str:
        return self._kind

    @Property(QObject, constant=True)
    def newest(self) -> QObject | None:
        """Express's "Newest now" for the section's agents (ADR 0061), or None."""
        return self._newest

    @Property(str, constant=True)
    def title(self) -> str:
        return self._title

    @Property(str, constant=True)
    def intro(self) -> str:
        return self._intro

    @Property(str, constant=True)
    def icon(self) -> str:
        return self._icon

    @Property(str, constant=True)
    def page(self) -> str:
        return self._page

    @Property(QObject, constant=True)
    def items(self) -> QObject:
        return self.packages


class Store(QObject):
    # Asks QML; the answer comes back through answerConfirm / answerLicense.
    confirmRequested = Signal(str, list, str)
    licenseRequested = Signal(str, str, str)
    errorRequested = Signal(str, str, str)
    raiseRequested = Signal()
    logReset = Signal()
    logAppended = Signal(str)

    pageChanged = Signal()
    aiChanged = Signal()
    busyChanged = Signal()
    messageChanged = Signal()
    progressChanged = Signal()
    browseChanged = Signal()
    searchChanged = Signal()
    installedChanged = Signal()
    extensionsChanged = Signal()
    historyChanged = Signal()
    updatesChanged = Signal()
    settingsChanged = Signal()

    def __init__(self, client: Client, main: MainThread):
        super().__init__()
        self.client = client
        self.main = main
        self.jobs = JobTracker()
        self.installed: set[str] = set()
        self.kept: set[str] = set()
        self.extensions: list[tuple[str, str]] = []
        self._page = "featured"
        self._last_change_was_undo = False
        self._pending: Callable[[bool], None] | None = None
        self._pending_license: Callable[[bool], None] | None = None
        self._message = {"text": "", "error": False, "undo": False, "shown": False}
        self._progress = {"shown": False, "running": False, "status": "", "failed": False}
        self._browse = {"offset": 0, "total": 0, "serial": 0, "loaded": False, "state": "loading",
                        "empty": _("Nothing here"), "label": "", "status": "", "nested": False}
        self._search = {"serial": 0, "state": "hint", "empty": "", "note": "", "text": ""}
        self._history_can_undo = False
        self._updates = {"title": "TulsiOS", "detail": "", "checking": False, "canUpgrade": False}
        self._upgrade_info: dict = {}
        self._gpu: str | None = None

        client.progress.connect(self._on_progress)
        client.finished.connect(self._on_finished)

        # Long commands, questions, PKGBUILD reviews: the home system and Express (ADR 0064, 0061).
        self.runner = Runner(main)
        self.prompts = Prompts()
        self.review = Review()
        self.home = HomeSystem(main, self.runner, self.prompts, self.review)
        self.express = Express(main, self.prompts)
        for part in (self.home, self.express):
            part.message.connect(lambda text, error: self.show_message(text, error=error))

        self.browse_model = PackageModel(self)
        self.search_model = PackageModel(self)
        self.installed_model = PackageModel(self)
        self.extensions_model = RowModel(("browser", "extId", "browserTitle"), self)
        self.history_model = RowModel(("title", "meta", "commit", "summary", "canUndo"), self)
        self.webapps_model = RowModel(("name", "blurb", "url", "category", "added", "working"), self)
        self.pages_model = RowModel(("name", "title", "iconName", "lineBefore"), self)

        self.featured_sections = [Section(s.title, s.intro, parent=self) for s in featured.load()]
        for section, data in zip(self.featured_sections, featured.load()):
            section.packages.set_packages(
                [Package(attr=a.attr, pname=a.name, description=a.blurb) for a in data.apps], set())
        self.category_sections = []
        for c in categories.load():
            section = Section(c.title, c.intro, c.icon, c.page, self)
            section.packages.set_packages([self._category_package(c, a) for a in c.apps], set())
            self.category_sections.append(section)
        self._load_webapps()
        self._build_ai()
        self._build_pages()
        self.refresh_state()

    # ---------------------------------------------------------------- pages

    def _build_pages(self) -> None:
        rows = [{"name": "featured", "title": _("Featured"), "iconName": "starred-symbolic", "lineBefore": False}]
        rows += [{"name": s.page, "title": s.title, "iconName": s.icon, "lineBefore": False}
                 for s in self.category_sections]
        rows.append({"name": "all", "title": _("All Software"), "iconName": "view-list-details", "lineBefore": False})
        line = False
        for page in FIXED_PAGES_AFTER:
            if page is None:
                line = True
                continue
            name, title, icon = page
            if (name == "express" and not self.express.available) or                     (name == "home-system" and not self.home.available):
                continue
            rows.append({"name": name, "title": title, "iconName": icon, "lineBefore": line})
            line = False
        self.pages_model.reset(rows)

    def _category_package(self, category, app) -> Package:
        if app.variants:
            if self._gpu is None:
                self._gpu = _gpu_kind()
            attr = app.attr_for(self._gpu)
        else:
            attr = app.attr
        description = app.blurb + (_(" Needs: {needs}.").format(needs=app.needs) if app.needs else "")
        return Package(attr=attr, pname=app.name, description=description, unfree=category.unfree)

    @Property(QObject, constant=True)
    def pages(self) -> QObject:
        return self.pages_model

    @Property(list, constant=True)
    def featuredSections(self) -> list:  # noqa: N802 - QML name
        return self.featured_sections

    @Property(list, constant=True)
    def categorySections(self) -> list:  # noqa: N802
        return self.category_sections

    @Property(str, notify=pageChanged)
    def page(self) -> str:
        return self._page

    @Property(str, notify=pageChanged)
    def pageTitle(self) -> str:  # noqa: N802
        i = self.pages_model.find("name", self._page)
        return self.pages_model.rows()[i]["title"] if i >= 0 else ""

    @Property(QObject, notify=pageChanged)
    def currentSection(self) -> QObject | None:  # noqa: N802
        """The category on show, when the page is one (they share one QML page)."""
        return next((s for s in self.category_sections if s.page == self._page), None)

    def has_page(self, name: str) -> bool:
        return self.pages_model.find("name", name) >= 0

    @Slot(str)
    def showPage(self, name: str) -> None:  # noqa: N802
        if not self.has_page(name) or name == self._page:
            if name == self._page:
                self._page_opened(name)
            return
        self._page = name
        self.pageChanged.emit()
        self._page_opened(name)

    def _page_opened(self, name: str) -> None:
        if name == "all" and not self._browse["loaded"]:
            self.browseLoad(0, "")
        elif name == "ai":
            self.aiChanged.emit()
            self.express.refresh()
        elif name == "express":
            self.express.refresh()
        elif name == "home-system":
            self.home.refresh()
        elif name == "updates":
            self.checkUpdates()
        elif name == "installed":
            self.refresh_installed()
        elif name == "extensions":
            self.refresh_extensions()
        elif name == "history":
            self.refresh_history()

    # ---------------------------------------------------------- state

    def refresh_state(self) -> None:
        def done(state: dict) -> None:
            self.installed = set(state.get("packages", []))
            self.kept = set(state.get("keepSources", []))
            self.extensions = extensions_of(state)
            self._sync_rows()
            if self._page == "installed":
                self.refresh_installed()
            elif self._page == "extensions":
                self.refresh_extensions()

        self.client.get_state(done, lambda e: self.show_message(e.message, error=True))

    def _all_package_models(self) -> list[PackageModel]:
        return [self.browse_model, self.search_model, self.installed_model,
                *(s.packages for s in self.featured_sections),
                *(s.packages for s in self.category_sections),
                *(s.packages for s in self.ai_sections)]

    def _sync_rows(self) -> None:
        for model in self._all_package_models():
            model.sync(self.installed, self.kept)

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        return self.jobs.busy

    # ---------------------------------------------------------- All Software

    @Property(QObject, constant=True)
    def browseModel(self) -> QObject:  # noqa: N802
        return self.browse_model

    @Property(list, constant=True)
    def letters(self) -> list:
        return list(categories.LETTERS)

    def _browse_value(key):  # noqa: N805 - a property factory
        return lambda self: self._browse[key]

    browseState = Property(str, _browse_value("state"), notify=browseChanged)
    browseEmptyText = Property(str, _browse_value("empty"), notify=browseChanged)
    browsePageLabel = Property(str, _browse_value("label"), notify=browseChanged)
    browseStatus = Property(str, _browse_value("status"), notify=browseChanged)
    browseNested = Property(bool, _browse_value("nested"), notify=browseChanged)

    @Property(bool, notify=browseChanged)
    def browseCanPrevious(self) -> bool:  # noqa: N802
        return self._browse["state"] != "loading" and self._browse["offset"] > 0

    @Property(bool, notify=browseChanged)
    def browseCanNext(self) -> bool:  # noqa: N802
        return (self._browse["state"] != "loading"
                and categories.next_offset(self._browse["offset"], self._browse["total"]) is not None)

    @Slot(bool)
    def setBrowseNested(self, nested: bool) -> None:  # noqa: N802
        if nested != self._browse["nested"]:
            self._browse["nested"] = nested
            self.browseLoad(0, "")

    @Slot(int)
    def browseTurn(self, direction: int) -> None:  # noqa: N802
        offset, total = self._browse["offset"], self._browse["total"]
        target = (categories.previous_offset(offset) if direction < 0
                  else categories.next_offset(offset, total))
        if target is not None:
            self.browseLoad(target, "")

    @Slot(int, str)
    def browseLoad(self, offset: int, start: str) -> None:  # noqa: N802
        """A page of All Software: from `offset`, or from the letter `start`."""
        self._browse["serial"] += 1
        serial = self._browse["serial"]
        self._browse.update(loaded=True, state="loading")
        self.browseChanged.emit()

        def done(page: dict) -> None:
            if serial != self._browse["serial"]:
                return  # a newer page was asked for
            total, first = page.get("total", 0), page.get("offset", 0)
            packages = [Package.from_json(p) for p in page.get("packages", [])]
            self.browse_model.set_packages(packages, self.installed, self.kept)
            self._browse.update(offset=first, total=total, label=categories.page_label(first, total),
                                status=ngettext("{count:,} package", "{count:,} packages", total).format(count=total),
                                state="list" if packages else "empty",
                                empty=_("There are no more packages."))
            self.browseChanged.emit()

        def failed(error: TulsiError) -> None:
            if serial == self._browse["serial"]:
                self._browse.update(state="empty", empty=error.message)
                self.browseChanged.emit()

        self.client.browse(offset, categories.PAGE_SIZE, start.lower(), not self._browse["nested"],
                           done, failed)

    # ---------------------------------------------------------------- search

    @Property(QObject, constant=True)
    def searchModel(self) -> QObject:  # noqa: N802
        return self.search_model

    searchState = Property(str, lambda self: self._search["state"], notify=searchChanged)
    searchEmptyText = Property(str, lambda self: self._search["empty"], notify=searchChanged)
    searchNote = Property(str, lambda self: self._search["note"], notify=searchChanged)
    searchText = Property(str, lambda self: self._search["text"], notify=searchChanged)

    @Slot(str)
    def search(self, text: str) -> None:
        self._search["serial"] += 1
        serial = self._search["serial"]
        self._search["text"] = text
        query = normalize_query(text)
        if query is None:
            self._search.update(state="hint", note="")
            self.home.results.reset([])
            self.searchChanged.emit()
            return
        self._search["state"] = "loading"
        self.searchChanged.emit()

        def done(results: list[dict]) -> None:
            if serial == self._search["serial"]:
                self._show_results([Package.from_json(r) for r in results], query, serial)

        def failed(error: TulsiError) -> None:
            if serial == self._search["serial"]:
                self._search.update(state="empty", empty=error.message, note="")
                self.searchChanged.emit()

        self.client.search(query, MAX_RESULTS, done, failed)

    @Slot(str)
    def showSearch(self, text: str) -> None:  # noqa: N802
        """The `search` action: the Search page with this text."""
        self.showPage("search")
        self.search(text)

    def _show_results(self, packages: list[Package], query: str, serial: int) -> None:
        # A Windows program's name: its free equivalents first (ADR 0058).
        windows = equivalents.match(query)
        if not packages and windows is None:
            self.search_model.set_packages([], self.installed)
            self._search.update(state="empty", empty=_("Nothing matches “{query}”.").format(query=query), note="")
            self.searchChanged.emit()

            def home_found() -> None:
                # Arch Linux or the AUR may have it, for the person alone (ADR 0064).
                self._search.update(state="results",
                                    note=_("TulsiOS has nothing that matches “{query}”.").format(query=query))
                self.searchChanged.emit()

            self.home.search_under(query, lambda: serial == self._search["serial"], home_found)
            return
        self.home.search_under(query, lambda: serial == self._search["serial"], lambda: None)
        note = ""
        if windows is not None:
            note = _("Instead of {title}, these free programs do the same job:").format(title=windows.title)
            packages = [p for p in packages if p.attr not in windows.attrs]
            packages = [Package(attr=a) for a in windows.attrs] + packages
        self.search_model.set_packages(packages, self.installed, self.kept)
        self._search.update(state="results", note=note)
        self.searchChanged.emit()
        for attr in (windows.attrs if windows is not None else []):
            def add(info: dict | None, attr=attr) -> None:
                if serial == self._search["serial"] and info:
                    self.search_model.replace_package(attr, Package.from_json(info), self.installed, self.kept)

            self.client.package_info(attr, add, lambda _e: None)

    # -------------------------------------------------------------- AI Agents

    def _build_ai(self) -> None:
        """Agent CLIs and local model runners (ai-agents.json, ADR 0023), each section
        with Express's "Newest now" for its agents (ADR 0061)."""
        from tulsi_software import ai_agents, ai_check

        runner = ai_check.last_runner()
        self.ai_sections = []
        for s in ai_agents.load():
            newest = self.express.agents_model([a.attr for a in s.agents]) if s.kind == "cloud-cli" else None
            section = Section(s.title, s.intro, parent=self, kind=s.kind, newest=newest)
            packages = []
            for agent in s.agents:
                # The hardware check's pick (ollama-cuda, …) in place of the plain runner.
                attr = runner if runner in agent.variants.values() else agent.attr
                packages.append(Package(attr=attr, pname=agent.name,
                                        description=_("{vendor} · {blurb} Needs: {needs}.").format(
                                            vendor=agent.vendor, blurb=agent.blurb, needs=agent.needs)))
            section.packages.set_packages(packages, self.installed)
            self.ai_sections.append(section)
        # The check (in a terminal) writes its result; show it when it does.
        self._ai_watch = QFileSystemWatcher(self)
        cache = ai_check.cache_file()
        cache.parent.mkdir(parents=True, exist_ok=True)
        self._ai_watch.addPath(str(cache.parent))
        self._ai_watch.directoryChanged.connect(lambda _p: self.aiChanged.emit())
        self._ai_watch.fileChanged.connect(lambda _p: self.aiChanged.emit())

    @Property(list, constant=True)
    def aiSections(self) -> list:  # noqa: N802
        return self.ai_sections

    @Property(str, notify=aiChanged)
    def aiVerdict(self) -> str:  # noqa: N802
        from tulsi_software import ai_check

        verdict = ai_check.last_verdict()
        if verdict:
            return _("Last hardware check: {verdict}").format(verdict=verdict)
        return _("Not sure what your computer can run? Check it first.")

    @Property(bool, constant=True)
    def hasLocalAi(self) -> bool:  # noqa: N802
        """Every other engine (Strata, Basalt, vLLM, …) is in the Local AI category."""
        return self.has_page("cat-local-ai")

    @Slot()
    def runAiCheck(self) -> None:  # noqa: N802
        """tulsi-ai-check in the desktop's terminal, kept open to read."""
        if not self._spawn(["tulsi-terminal", "--hold", "--", "tulsi-ai-check"]):
            self.show_message(_("tulsi-terminal is not installed."), error=True)

    @Property(QObject, constant=True)
    def homeSystem(self) -> QObject:  # noqa: N802
        return self.home

    @Property(QObject, constant=True)
    def expressTools(self) -> QObject:  # noqa: N802
        return self.express

    @Property(QObject, constant=True)
    def commands(self) -> QObject:
        """The long-command runner (its dialog shows it)."""
        return self.runner

    @Property(QObject, constant=True)
    def questions(self) -> QObject:
        return self.prompts

    @Property(QObject, constant=True)
    def pkgbuildReview(self) -> QObject:  # noqa: N802
        return self.review

    # ------------------------------------------------------------- installed

    @Property(QObject, constant=True)
    def installedModel(self) -> QObject:  # noqa: N802
        return self.installed_model

    def refresh_installed(self) -> None:
        # The names first, sorted; each row gets its details when they arrive.
        rows = [Package(attr=a, installed=True) for a in sorted(self.installed)]
        self.installed_model.set_packages(rows, self.installed, self.kept)
        self.installedChanged.emit()
        for attr in sorted(self.installed):
            def add(info: dict | None, attr=attr) -> None:
                if info:
                    self.installed_model.replace_package(attr, Package.from_json(info), self.installed, self.kept)

            self.client.package_info(attr, add, lambda _e: None)

    @Slot(str, bool)
    def setKept(self, attr: str, keep: bool) -> None:  # noqa: N802
        label = (_("Keeping the download of {attr}") if keep else _("Releasing the download of {attr}")).format(attr=attr)
        self.request_change(ops_keep_source(attr, keep), label, _("Apply"))

    # ------------------------------------------------------------ extensions

    @Property(QObject, constant=True)
    def extensionsModel(self) -> QObject:  # noqa: N802
        return self.extensions_model

    def refresh_extensions(self) -> None:
        self.extensions_model.reset([{"browser": b, "extId": i, "browserTitle": BROWSER_TITLES.get(b, b)}
                                     for b, i in self.extensions])
        self.extensionsChanged.emit()

    @Slot(str, str)
    def removeExtension(self, browser: str, ext_id: str) -> None:  # noqa: N802
        self.request_change(ops_remove_extension(browser, ext_id), _("Removing {ext_id}").format(ext_id=ext_id),
                            _("Remove"))

    @Slot(str)
    def addExtensionLink(self, url: str) -> None:  # noqa: N802
        """Adds the extension a store link points at (looked up for Firefox)."""
        url = url.strip()
        if not url:
            return
        try:
            browser, ref, lookup = parse_extension_link(url)
        except LinkError as e:
            self.show_message(str(e), error=True)
            return

        def add(ext_id: str) -> None:
            self.request_change(ops_add_extension(browser, ext_id), _("Adding {ext_id}").format(ext_id=ext_id),
                                _("Add"))

        if not lookup:
            add(ref)
            return
        self.main.background(lambda: firefox_extension_id(ref), add,
                             lambda e: self.show_message(str(e), error=True))

    # ---------------------------------------------------------------- history

    @Property(QObject, constant=True)
    def historyModel(self) -> QObject:  # noqa: N802
        return self.history_model

    historyCanUndo = Property(bool, lambda self: self._history_can_undo and not self.jobs.busy,
                              notify=historyChanged)

    def refresh_history(self) -> None:
        def done(entries: list[dict]) -> None:
            # A short history ends where it starts, which cannot be undone.
            complete = len(entries) < HISTORY_LIMIT
            rows = []
            for i, entry in enumerate(entries):
                parts = [relative_time(entry["time"]), history_by(entry.get("by", "")), entry["commit"]]
                rows.append({"title": history_title(entry["summary"]),
                             "meta": " · ".join(p for p in parts if p),
                             "commit": entry["commit"], "summary": entry["summary"],
                             "canUndo": not (complete and i == len(entries) - 1)})
            self.history_model.reset(rows)
            self._history_can_undo = len(entries) > 1
            self.historyChanged.emit()

        self.client.history(HISTORY_LIMIT, done, lambda e: self.show_message(e.message, error=True))

    @Slot()
    def showHistory(self) -> None:  # noqa: N802
        if self._page == "history":
            self.refresh_history()
        else:
            self.showPage("history")
        self.raiseRequested.emit()

    # ---------------------------------------------------------------- updates

    updatesTitle = Property(str, lambda self: self._updates["title"], notify=updatesChanged)
    updatesDetail = Property(str, lambda self: self._updates["detail"], notify=updatesChanged)
    updatesChecking = Property(bool, lambda self: self._updates["checking"], notify=updatesChanged)
    updatesCanUpgrade = Property(bool, lambda self: self._updates["canUpgrade"], notify=updatesChanged)

    @Slot()
    def checkUpdates(self) -> None:  # noqa: N802
        self._updates.update(title=_("Checking for a newer TulsiOS…"), detail="", checking=True, canUpgrade=False)
        self.updatesChanged.emit()

        def show(info: dict) -> None:
            self._upgrade_info = info
            title, detail, can_upgrade = upgrade_status(info)
            self._updates.update(title=title, detail=detail, checking=False, canUpgrade=can_upgrade)
            self.updatesChanged.emit()

        self.client.check_upgrade(show, lambda e: show({"following": "?", "error": e.message}))

    @Slot()
    def showUpdates(self) -> None:  # noqa: N802
        """The Updates page, checked afresh (the upgrade notification opens it)."""
        if self._page == "updates":
            self.checkUpdates()
        else:
            self.showPage("updates")
        self.raiseRequested.emit()

    @Slot()
    def requestUpgrade(self) -> None:  # noqa: N802
        if self.jobs.busy:
            self.show_message(_("Another change is still being applied."), error=True)
            return
        info = self._upgrade_info
        new = info.get("availableVersion") or _("the newest release")
        lines = [_("From TulsiOS {current} to {new}").format(
                     current=info.get("currentVersion") or _("unknown"), new=new),
                 _("Your apps, files and settings stay as they are"),
                 _("Undo it any time in History; restart afterwards to finish")]
        self._ask(_("Upgrade to TulsiOS {version}?").format(version=new), lines, _("Upgrade"),
                  lambda yes: yes and self._start(self.client.upgrade,
                                                  _("Upgrading TulsiOS to {version}").format(version=new)))

    # ---------------------------------------------------------------- web apps

    @Property(QObject, constant=True)
    def webappsModel(self) -> QObject:  # noqa: N802
        return self.webapps_model

    def _load_webapps(self) -> None:
        self.webapps_model.reset([{"name": s.name, "blurb": s.blurb, "url": s.url, "category": s.category,
                                   "added": webapps.find(s.url) is not None, "working": False}
                                  for s in webapps.suggestions()])

    @Slot(str)
    def toggleWebapp(self, url: str) -> None:  # noqa: N802
        """Adds a suggested web app to the menu, or removes it (ADR 0036)."""
        i = self.webapps_model.find("url", url)
        if i < 0:
            return
        row = self.webapps_model.rows()[i]
        self.webapps_model.update(i, {"working": True})
        existing = webapps.find(url)

        def work() -> None:
            if existing:
                webapps.remove(existing)
            else:
                webapps.add(row["name"], url, row["category"])

        def done(_result=None, error: str = "") -> None:
            self.webapps_model.update(i, {"working": False, "added": webapps.find(url) is not None})
            if error:
                self.errorRequested.emit(_("Could not change the {name} web app").format(name=row["name"]), error, "")

        self.main.background(work, done, lambda e: done(error=str(e)))

    # --------------------------------------------------------------- settings

    automaticLabel = Property(str, lambda self: adopt_settings.AUTOMATIC_LABEL, constant=True)
    automaticExplanation = Property(str, lambda self: adopt_settings.AUTOMATIC_EXPLANATION, constant=True)
    automaticAvailable = Property(bool, lambda self: adopt_settings.run_anyway_program() is not None,
                                  constant=True)
    automatic = Property(bool, lambda self: adopt_settings.automatic_enabled(), notify=settingsChanged)

    @Slot(bool)
    def setAutomatic(self, on: bool) -> None:  # noqa: N802
        if on != adopt_settings.automatic_enabled():
            adopt_settings.set_automatic(on)
        self.settingsChanged.emit()

    @Slot()
    def refreshSettings(self) -> None:  # noqa: N802
        self.settingsChanged.emit()

    @Slot(str)
    def openWiki(self, page: str) -> None:  # noqa: N802
        self._spawn(["tulsi-wiki", page])

    # ----------------------------------------------------------- other windows

    @Slot(str, str)
    def tryPackage(self, attr: str, program: str) -> None:  # noqa: N802
        """Runs it without installing (ADR 0057), in its own window."""
        if not self._spawn(["tulsi-try", attr, program]):
            self.show_message(_("Cannot try {attr}: tulsi-try is not installed.").format(attr=attr), error=True)

    @Slot(str, str)
    def openAdopt(self, kind: str, value: str) -> None:  # noqa: N802
        """tulsi-adopt --file PATH or --url LINK, in its own process."""
        value = value.strip()
        if kind == "file" and value.startswith("file://"):
            from urllib.parse import unquote, urlparse

            value = unquote(urlparse(value).path)
        if not value:
            return
        if not self._spawn(["tulsi-adopt", "--file" if kind == "file" else "--url", value]):
            self.show_message(_("tulsi-adopt is not installed."), error=True)

    @Property(str, constant=True)
    def downloadsFolder(self) -> str:  # noqa: N802
        from PySide6.QtCore import QStandardPaths, QUrl

        folder = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        return QUrl.fromLocalFile(folder).toString() if folder and os.path.isdir(folder) else ""

    def _spawn(self, argv: list[str]) -> bool:
        program = shutil.which(argv[0])
        if not program:
            return False
        try:
            subprocess.Popen([program, *argv[1:]], start_new_session=True, stdin=subprocess.DEVNULL)
        except OSError:
            return False
        return True

    # ----------------------------------------------------------- change flow

    @Slot(str)
    def install(self, attr: str) -> None:
        """Installs `attr`; for an allow-listed unfree package, asks to accept its licence first."""

        def with_info(info: dict | None) -> None:
            package = Package.from_json(info) if info else Package(attr=attr)
            if package.needs_license:
                def answered(accept: bool) -> None:
                    if accept:
                        self.request_change(ops_install(attr, accept_license=True),
                                            _("Installing {attr}").format(attr=attr), _("Install"))

                self._pending_license = answered
                self.licenseRequested.emit(package.title, package.license_name, package.license_url)
                return
            self.request_change(ops_install(attr), _("Installing {attr}").format(attr=attr), _("Install"))

        self.client.package_info(attr, with_info, lambda _e: with_info(None))

    @Slot(str)
    def remove(self, attr: str) -> None:
        self.request_change(ops_remove(attr), _("Removing {attr}").format(attr=attr), _("Remove"))

    @Slot(str)
    def enableService(self, name: str) -> None:  # noqa: N802
        """Turns on the NixOS service `name` (services.<name>.enable)."""
        self.request_change(ops_enable_service(name), _("Enabling {name}").format(name=name), _("Turn On"))

    def apply_ops(self, ops: list[dict], label: str) -> None:
        self.showPage("installed")
        self.request_change(ops, label, _("Install"))

    def request_change(self, ops: list[dict], label: str, apply_label: str) -> None:
        if self.jobs.busy:
            self.show_message(_("Another change is still being applied."), error=True)
            return

        def planned(plan: dict) -> None:
            changes = [describe_change(c) for c in plan.get("changes", [])]
            if not changes:
                self.show_message(_("Nothing to change."))
                return
            heading = _("Apply these changes?") if len(changes) > 1 else _("{change}?").format(change=changes[0])

            def answered(yes: bool) -> None:
                if yes:
                    self._start(lambda ok, err: self.client.apply(ops, ok, err), label)
                else:
                    # Controls that started the change (a checkbox) show the state again.
                    self.refresh_state()

            self._ask(heading, changes, apply_label, answered)

        self.client.plan(ops, planned, self._on_request_error)

    @Slot()
    def requestUndo(self) -> None:  # noqa: N802
        if self.jobs.busy:
            self.show_message(_("Another change is still being applied."), error=True)
            return

        def got_history(entries: list[dict]) -> None:
            if len(entries) < 2:
                self.show_message(_("There is nothing to undo."))
                return
            latest = history_title(entries[0]["summary"])
            self._ask(_("Undo the latest change?"), [latest], _("Undo"),
                      lambda yes: yes and self._start(self.client.undo,
                                                      _("Undoing “{title}”").format(title=latest), is_undo=True))

        self.client.history(2, got_history, self._on_request_error)

    @Slot(str, str)
    def undoChange(self, commit: str, summary: str) -> None:  # noqa: N802
        """Undo one earlier change (History, or Agent Activity's undo-change); later ones stay."""
        if self.jobs.busy:
            self.show_message(_("Another change is still being applied."), error=True)
            return
        title = history_title(summary or _("change {commit}").format(commit=commit))

        def planned(plan: dict) -> None:
            changes = [describe_change(c) for c in plan.get("changes", [])] or [title]
            self._ask(_("Undo “{title}”?").format(title=title), changes, _("Undo"),
                      lambda yes: yes and self._start(lambda ok, err: self.client.undo_change(commit, ok, err),
                                                      _("Undoing “{title}”").format(title=title), is_undo=True))

        # tulsid works out what it means today, or explains why it cannot.
        self.client.plan_undo(commit, planned, self._on_request_error)

    def _ask(self, heading: str, changes: list[str], apply_label: str, then: Callable[[bool], Any]) -> None:
        self._pending = then
        self.confirmRequested.emit(heading, changes, apply_label)

    @Slot(bool)
    def answerConfirm(self, yes: bool) -> None:  # noqa: N802
        pending, self._pending = self._pending, None
        if pending is not None:
            pending(yes)

    @Slot(bool)
    def answerLicense(self, accept: bool) -> None:  # noqa: N802
        pending, self._pending_license = self._pending_license, None
        if pending is not None:
            pending(accept)

    def _start(self, call, label: str, *, is_undo: bool = False) -> None:
        self._last_change_was_undo = is_undo
        self.jobs.begin(label)
        self._busy_changed()
        self._progress.update(shown=True, running=True, status=_("{label}…").format(label=label), failed=False)
        self.progressChanged.emit()
        self.logReset.emit()

        def started(job: int) -> None:
            if job == 0:
                self.jobs.cancel()
                self._busy_changed()
                self._finish_progress(True, _("Nothing to change."))
                return
            lines, result = self.jobs.started(job)
            for line in lines:
                self._append(line)
            if result is not None:
                self._job_done(*result)

        def failed(error: TulsiError) -> None:
            self.jobs.cancel()
            self._busy_changed()
            self._finish_progress(False, error.message)
            self._on_request_error(error)

        call(started, failed)

    def _on_progress(self, job: int, line: str) -> None:
        if self.jobs.progress(job, line):
            self._append(line)

    def _on_finished(self, job: int, success: bool, message: str) -> None:
        if self.jobs.finished(job, success, message):
            self._job_done(success, message)
        else:
            # Someone else (the CLI, another window, an agent) changed the system.
            self.refresh_state()

    def _job_done(self, success: bool, message: str) -> None:
        self._busy_changed()
        label = self.jobs.label
        if success:
            self._finish_progress(True, _("Done."))
            self.show_message(done_text(label), undo=not self._last_change_was_undo)
        else:
            self._finish_progress(False, _("The change failed; nothing was changed."))
            self.show_message(_("The change failed; your system was left as it was."), error=True)
            self.errorRequested.emit(_("The change could not be applied"), message, "")
        self.refresh_state()
        if self._page == "history":
            self.refresh_history()

    def _busy_changed(self) -> None:
        self.busyChanged.emit()
        self.historyChanged.emit()
        self.updatesChanged.emit()

    def _on_request_error(self, error: TulsiError) -> None:
        if error.kind == "NotAuthorized":
            self.show_message(_("You are not allowed to change the system."), error=True)
        else:
            self.errorRequested.emit(_("The change could not be made"), error.message, "")

    # ---------------------------------------------------------- progress panel

    progressShown = Property(bool, lambda self: self._progress["shown"], notify=progressChanged)
    progressRunning = Property(bool, lambda self: self._progress["running"], notify=progressChanged)
    progressStatus = Property(str, lambda self: self._progress["status"], notify=progressChanged)
    progressFailed = Property(bool, lambda self: self._progress["failed"], notify=progressChanged)

    def _append(self, line: str) -> None:
        if line.strip():
            self._progress["status"] = line.strip()
            self.progressChanged.emit()
        self.logAppended.emit(line)

    def _finish_progress(self, success: bool, text: str) -> None:
        self._progress.update(running=False, status=text, failed=not success)
        self.progressChanged.emit()
        if success:
            # Leave the log for a moment, then get out of the way.
            QTimer.singleShot(2000, self._hide_progress)

    def _hide_progress(self) -> None:
        if not self._progress["running"] and not self._progress["failed"]:
            self._progress["shown"] = False
            self.progressChanged.emit()

    @Slot()
    def closeProgress(self) -> None:  # noqa: N802
        if not self._progress["running"]:
            self._progress.update(shown=False, failed=False)
            self.progressChanged.emit()

    # ---------------------------------------------------------------- messages

    messageText = Property(str, lambda self: self._message["text"], notify=messageChanged)
    messageError = Property(bool, lambda self: self._message["error"], notify=messageChanged)
    messageUndo = Property(bool, lambda self: self._message["undo"], notify=messageChanged)
    messageShown = Property(bool, lambda self: self._message["shown"], notify=messageChanged)

    def show_message(self, text: str, *, error: bool = False, undo: bool = False) -> None:
        self._message.update(text=text, error=error, undo=undo, shown=True)
        self.messageChanged.emit()

    @Slot()
    def closeMessage(self) -> None:  # noqa: N802
        self._message["shown"] = False
        self.messageChanged.emit()
