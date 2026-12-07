"""The home system (ADR 0064) in the Qt Software Center: the My Home System page,
Arch Linux's and the AUR's results under Search, and the install flow, ported from
home_ui.py:

    `tulsi-home plan …` -> each AUR PKGBUILD shown before anything is built ->
    "Install Anyway?" if a .deb's or .rpm's libraries are missing in Arch ->
    exactly that installed (`--reviewed`).

The work is tulsi-home's; this shows it and runs it. The install wizard (milestone 3)
uses the same flow (plan_then_run)."""

from __future__ import annotations

import json
import time
from typing import Callable

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

from tulsi_i18n import _
from tulsi_software import home_model as hm

from .mainthread import MainThread
from .models import RowModel
from .prompts import Prompts
from .runner import Runner

OnFinish = Callable[[bool, str], None]


class Review(QObject):
    """The PKGBUILDs to look at before building (the review dialog asks this)."""

    requested = Signal(str, str, list)   # summary, warning, [{label, pkgbuild, also}]

    def __init__(self):
        super().__init__()
        self._then: Callable[[bool], None] | None = None

    def ask(self, plan: dict, then: Callable[[bool], None]) -> None:
        self._then = then
        builds = [{"label": b["base"] + ("" if b.get("explicit") else _(" (needed)")),
                   "pkgbuild": b.get("pkgbuild", ""),
                   "also": (_("Also in it: {files} (in {folder})").format(
                       files=", ".join(b["files"]), folder=b["folder"]) if b.get("files") else "")}
                  for b in hm.needs_review(plan)]
        self.requested.emit(hm.summary(plan), hm.AUR_WARNING, builds)

    @Slot(bool)
    def answer(self, build: bool) -> None:
        then, self._then = self._then, None
        if then is not None:
            then(build)


def plan_then_run(runner: Runner, prompts: Prompts, review: Review, plan_argv: list[str],
                  title: str, looking: str, doing: str, on_done: OnFinish | None = None) -> None:
    """`tulsi-home plan …`, the AUR's PKGBUILDs shown, then exactly that installed
    (or updated): on_done(ok, message)."""

    def finish(ok: bool, text: str) -> None:
        if on_done:
            on_done(ok, text)

    def planned(ok: bool, out: str, error: str) -> None:
        if not ok:
            prompts.tell(_("{title}: it can't be done").format(title=title), error, error=True)
            return finish(False, error)
        try:
            plan = json.loads(out)
        except ValueError:
            return finish(False, _("tulsi-home's answer could not be read"))

        def reviewed(build: bool) -> None:
            if not build:
                return finish(False, _("Nothing was changed."))
            lacking = hm.missing(plan)
            if lacking:
                prompts.ask(_("Arch Linux doesn't have everything it needs"),
                            _("It may not start, or part of it may not work, without: {packages}. "
                              "Install it anyway?").format(packages=", ".join(lacking)),
                            _("Install Anyway"),
                            lambda yes: run() if yes else finish(False, _("Nothing was changed.")))
            else:
                run()

        def run() -> None:
            def ran(ok2: bool, out2: str, error2: str) -> None:
                last = out2.strip().splitlines()[-1] if out2.strip() else ""
                if not ok2:
                    prompts.tell(_("It didn't work"),
                                 _("{error} Your home system is as it was.").format(error=error2), error=True)
                finish(ok2, last if ok2 else error2)

            runner.start(hm.run_command(plan), title, doing, ran)

        if hm.needs_review(plan):
            review.ask(plan, reviewed)
        else:
            reviewed(True)

    runner.start(plan_argv, title, looking, planned, json_out=True)


def install(runner: Runner, prompts: Prompts, review: Review, targets: list[str],
            on_done: OnFinish | None = None) -> None:
    """Looks it up, shows what will be built, installs it: on_done(ok, message)."""
    first = "" if hm.is_set_up() else " " + hm.FIRST_TIME
    names = ", ".join(targets)
    plan_then_run(runner, prompts, review, hm.command("plan", *targets), _("Installing in your home system"),
                  _("Looking for {names}…{first}").format(names=names, first=first),
                  _("Installing {names}…").format(names=names), on_done)


class HomeSystem(QObject):
    """My Home System, and the home results under Search."""

    changed = Signal()
    generationsReady = Signal(str, list)      # kind, [{n, when, before}]
    message = Signal(str, bool)               # for the window's message bar: text, error

    def __init__(self, main: MainThread, runner: Runner, prompts: Prompts, review: Review):
        super().__init__()
        self.main, self.runner, self.prompts, self.review = main, runner, prompts, review
        self._status = ""
        self.rows = RowModel(("name", "version", "detail"), self)
        self.found = RowModel(("name", "version", "where", "about"), self)
        self.results = RowModel(("name", "version", "where", "about", "installed"), self)
        self._search_serial = 0
        self._found_serial = 0

    @Property(bool, constant=True)
    def available(self) -> bool:
        return hm.program() is not None

    @Property(str, constant=True)
    def intro(self) -> str:
        return hm.INTRO

    @Property(str, constant=True)
    def notChecked(self) -> str:  # noqa: N802
        return hm.NOT_CHECKED

    status = Property(str, lambda self: self._status, notify=changed)

    @Property(QObject, constant=True)
    def installedModel(self) -> QObject:  # noqa: N802
        return self.rows

    @Property(QObject, constant=True)
    def foundModel(self) -> QObject:  # noqa: N802
        """The Install… dialog's search results."""
        return self.found

    @Property(QObject, constant=True)
    def resultsModel(self) -> QObject:  # noqa: N802
        """Under the Software Center's search results."""
        return self.results

    def _say(self, text: str) -> None:
        self._status = text
        self.changed.emit()

    @Slot()
    def refresh(self) -> None:
        def show(packages: list[hm.HomePackage]) -> None:
            rows = []
            for p in packages:
                extra = []
                if p.apps:
                    extra.append(_("in the menu"))
                if p.commands:
                    extra.append(_("commands: {commands}").format(
                        commands=" ".join(p.commands[:5]) + (" …" if len(p.commands) > 5 else "")))
                rows.append({"name": p.name, "version": p.version,
                             "detail": " · ".join([_("from {where}").format(where=p.where), *extra])})
            self.rows.reset(rows)

        self.main.background(hm.installed, show, lambda _e: self.rows.reset([]))

    def _run(self, argv: list[str], title: str, doing: str) -> None:
        def done(ok: bool, out: str, error: str) -> None:
            last = out.strip().splitlines()[-1] if out.strip() else ""
            self._say(last if ok else error)
            if not ok:
                self.message.emit(_("Home system: {error}").format(error=error), True)
            self.refresh()

        self.runner.start(argv, title, doing, done)

    @Slot(str)
    def install(self, name: str) -> None:
        def done(ok: bool, text: str) -> None:
            self._say(text)
            if ok:
                self.message.emit(text, False)
            self.refresh()

        install(self.runner, self.prompts, self.review, [name], done)

    @Slot(str)
    def installFile(self, url: str) -> None:  # noqa: N802
        """A downloaded .deb or .rpm, made an Arch package (ADR 0064 milestone 3)."""
        path = QUrl(url).toLocalFile() if url.startswith("file:") else url
        if path:
            self.install(path)

    @Slot(str)
    def remove(self, name: str) -> None:
        self._run(hm.command("remove", name), _("Removing from your home system"),
                  _("Removing {name}…").format(name=name))

    @Slot()
    def update(self) -> None:
        if not hm.is_set_up():
            self._say(_("Your home system is empty: nothing to update."))
            return

        def done(ok: bool, text: str) -> None:
            self._say(text)
            self.refresh()

        plan_then_run(self.runner, self.prompts, self.review, hm.command("plan", "--update"),
                      _("Updating your home system"), _("Looking for updates…"),
                      _("Updating everything in your home system…"), done)

    @Slot()
    def undo(self) -> None:
        self.rollback(-1)

    @Slot(int)
    def rollback(self, n: int) -> None:
        """Back to earlier state N, or (-1) to before the last change."""
        self._run(hm.command("rollback", *([str(n)] if n >= 0 else [])),
                  _("Undoing"), _("Putting your home system back…"))

    @Slot()
    def loadGenerations(self) -> None:  # noqa: N802
        def show(result) -> None:
            ok, out, _err = result
            kind, gens = hm.parse_generations(out) if ok else ("none", [])
            rows = [{"n": g["n"], "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(g["time"])),
                     "before": g["before"]} for g in reversed(gens)]
            self.generationsReady.emit(kind, rows)

        self.main.background(lambda: hm.run(hm.command("generations", "--json")), show)

    @Slot(str)
    def find(self, query: str) -> None:
        """The Install… dialog: Arch Linux and the AUR, searched as you type."""
        self._found_serial += 1
        serial = self._found_serial

        def show(rows: list[dict]) -> None:
            if serial == self._found_serial:
                self.found.reset([{"name": r["name"], "version": r.get("version", ""),
                                   "where": hm.describe(r), "about": r.get("description", "")} for r in rows])

        self.main.background(lambda: hm.search(query, 60), show)

    def search_under(self, query: str, still_current: Callable[[], bool], shown: Callable[[], None]) -> None:
        """Arch Linux's and the AUR's matches under TulsiOS's, if the search is still the one showing."""
        self._search_serial += 1
        serial = self._search_serial
        self.results.reset([])
        if not self.available or len(query.strip()) < 3:
            return

        def show(rows: list[dict]) -> None:
            if serial != self._search_serial or not still_current() or not rows:
                return
            self.results.reset([{"name": r["name"], "version": r.get("version", ""), "where": hm.describe(r),
                                 "about": r.get("description", ""), "installed": bool(r.get("installed"))}
                                for r in rows])
            shown()

        self.main.background(lambda: hm.search(query, 8), show)
