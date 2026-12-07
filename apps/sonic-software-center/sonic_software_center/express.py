"""Express (ADR 0061) in the Qt Software Center, ported from express_ui.py: the Express
page (what's in ~/Express, Update, Undo, History, Add a Tool…) and "Newest now" for
the agent CLIs on the AI Agents page. The work is tulsi-express's; this shows it and
runs it."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from tulsi_i18n import _
from tulsi_software import express_model as em

from .mainthread import MainThread
from .models import RowModel
from .prompts import Prompts

INTRO = _(
    "Express installs the newest release right away, for you alone, into the Express "
    "folder in your home, without waiting for TulsiOS to package it. Agents from Express "
    "still start under Starah. Express has its own Undo."
)
# The second paragraph of the page's intro, shown after INTRO.
PAGE_INTRO = _("Programs from Express come first: they're used instead of the ones TulsiOS installed.")


def tool_rows(tools: list[em.Tool]) -> list[dict]:
    rows = []
    for t in tools:
        follow = _("follows the newest release") if t.follows_newest else _("kept at this version")
        programs = ", ".join(t.programs) or _("no programs")
        under = _(" · starts under Starah") if t.agent else ""
        rows.append({"tool": t.tool, "name": t.name, "version": t.version,
                     "detail": _("{tool} · {follow} · {programs}{under}").format(
                         tool=t.tool, follow=follow, programs=programs, under=under)})
    return rows


def agent_rows(agents: list[em.ExpressAgent], tools: list[em.Tool]) -> list[dict]:
    rows = []
    for a in agents:
        tool = em.tool_for(a.spec, tools)
        rows.append({"title": a.title, "spec": a.spec, "attr": a.attr,
                     "standing": _("{version} in Express").format(version=tool.version) if tool
                     else _("not in Express"),
                     "tool": tool.tool if tool else "", "inExpress": tool is not None})
    return rows


class Express(QObject):
    changed = Signal()
    message = Signal(str, bool)          # for the window's message bar: text, error

    def __init__(self, main: MainThread, prompts: Prompts):
        super().__init__()
        self.main, self.prompts = main, prompts
        self.agents = em.agents()
        self.tools = RowModel(("tool", "name", "version", "detail"), self)
        # "Newest now" boxes, one per AI Agents section that has Express agents.
        self.agent_models: dict[str, RowModel] = {}
        self._agent_lists: dict[str, list[em.ExpressAgent]] = {}
        self.registry_model = RowModel(("name", "backends"), self)
        self._registry: list[tuple[str, str]] | None = None
        self._status = ""
        self._busy = False

    @Property(bool, constant=True)
    def available(self) -> bool:
        return em.program() is not None

    @Property(str, constant=True)
    def intro(self) -> str:
        return INTRO

    @Property(str, constant=True)
    def pageIntro(self) -> str:  # noqa: N802
        return INTRO + " " + PAGE_INTRO

    status = Property(str, lambda self: self._status, notify=changed)
    busy = Property(bool, lambda self: self._busy, notify=changed)

    @Property(QObject, constant=True)
    def toolsModel(self) -> QObject:  # noqa: N802
        return self.tools

    @Property(QObject, constant=True)
    def registryModel(self) -> QObject:  # noqa: N802
        return self.registry_model

    def agents_model(self, attrs: list[str]) -> RowModel | None:
        """"Newest now" for the agents of a section (ATTRS), or None without Express."""
        if not self.available:
            return None
        mine = [a for a in self.agents if a.attr in attrs]
        if not mine:
            return None
        key = ",".join(a.spec for a in mine)
        if key not in self.agent_models:
            self.agent_models[key] = RowModel(("title", "spec", "attr", "standing", "tool", "inExpress"), self)
            self._agent_lists[key] = mine
        return self.agent_models[key]

    @Slot()
    def refresh(self) -> None:
        def show(tools: list[em.Tool]) -> None:
            self.tools.reset(tool_rows(tools))
            for key, model in self.agent_models.items():
                model.reset(agent_rows(self._agent_lists[key], tools))

        self.main.background(em.installed, show)

    def _run(self, argv: list[str], doing: str) -> None:
        if self._busy:
            return
        self._busy = True
        self._status = doing
        self.changed.emit()

        def done(result: tuple[bool, str]) -> None:
            ok, out = result
            self._busy = False
            last = out.strip().splitlines()[-1] if out.strip() else ""
            self._status = last if ok else _("Express: {error}").format(error=last or _("it did not work"))
            self.changed.emit()
            if not ok:
                self.message.emit(self._status, True)
            self.refresh()

        self.main.background(lambda: em.run(argv), done)

    @Slot(str)
    def add(self, spec: str) -> None:
        """A tool by mise spec; an agent with a licence asks first."""
        spec = spec.strip()
        if not spec:
            return
        agent = next((a for a in self.agents if a.spec == spec), None)
        title = agent.title if agent else spec
        if agent and agent.licence:
            lic = agent.licence
            self.prompts.ask(_("{title} is unfree software").format(title=agent.title),
                             _("Its makers' terms apply: {licence} ({url}). "
                               "Express installs it for you alone, in your Express folder.").format(
                                 licence=lic.get("name", _("its licence")), url=lic.get("url", "")),
                             _("Accept and Add"),
                             lambda yes: yes and self._run(em.command("add", spec, True),
                                                           _("Adding {title} to Express…").format(title=title)))
            return
        self._run(em.command("add", spec), _("Adding {title} to Express…").format(title=title))

    @Slot(str)
    def update(self, tool: str) -> None:
        self._run(em.command("upgrade", tool), _("Looking for a newer {tool}…").format(tool=tool))

    @Slot()
    def updateAll(self) -> None:  # noqa: N802
        self._run(em.command("upgrade"), _("Looking for newer releases…"))

    @Slot(str)
    def remove(self, tool: str) -> None:
        self._run(em.command("remove", tool), _("Removing {tool} from Express…").format(tool=tool))

    @Slot()
    def undo(self) -> None:
        self._run(em.command("undo"), _("Undoing…"))

    @Slot()
    def showHistory(self) -> None:  # noqa: N802
        def show(result: tuple[bool, str]) -> None:
            ok, out = result
            self.prompts.tell(_("Express's history"), out if ok and out else _("No changes yet."))

        self.main.background(lambda: em.run([em.program() or "tulsi-express", "history"]), show)

    @Slot(str)
    def filterRegistry(self, text: str) -> None:  # noqa: N802
        """The Add a Tool dialog: mise's registry, searched as you type."""
        def show(rows: list[tuple[str, str]]) -> None:
            self._registry = rows
            needle = text.lower()
            self.registry_model.reset([{"name": n, "backends": b} for n, b in rows if needle in n.lower()][:300])

        if self._registry is None:
            self.main.background(em.registry, show)
        else:
            show(self._registry)
