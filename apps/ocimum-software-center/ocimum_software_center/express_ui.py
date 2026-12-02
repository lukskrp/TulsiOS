"""Express in the Software Center (ADR 0061): "Newest now" for the agent CLIs on the
AI Agents page, and the Express page (what's in ~/Express, Update, Undo, History,
Add a Tool…). The work is tulsi-express's; this only shows it and runs it."""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import express_model as em  # noqa: E402

INTRO = (
    "Express installs the newest release right away, for you alone, into the Express "
    "folder in your home, without waiting for TulsiOS to package it. Agents from Express "
    "still start under Starah. Express has its own Undo."
)


class Express:
    """The Express widgets of one Software Center window, kept in step."""

    def __init__(self, window):
        self.window = window
        self.agent_list: Gtk.ListBox | None = None
        self.page_list: Gtk.ListBox | None = None
        self.status: Gtk.Label | None = None
        self.agents = em.agents()
        self.busy = False

    # Running tulsi-express --------------------------------------------------------

    def _run(self, argv: list[str], doing: str) -> None:
        if self.busy:
            return
        self.busy = True
        self._say(doing)

        def work():
            ok, out = em.run(argv)
            GLib.idle_add(self._done, ok, out)
        threading.Thread(target=work, daemon=True).start()

    def _done(self, ok: bool, out: str) -> bool:
        self.busy = False
        last = out.strip().splitlines()[-1] if out.strip() else ""
        self._say(last if ok else f"Express: {last or 'it did not work'}", error=not ok)
        self.refresh()
        return False

    def _say(self, text: str, error: bool = False) -> None:
        for label in (self.status, getattr(self, "agent_status", None)):
            if label is not None:
                label.set_text(text)
        if error:
            self.window.show_message(text, error=True)

    def add(self, spec: str, agent: em.ExpressAgent | None = None) -> None:
        accept = False
        if agent and agent.licence:
            if not self._licence(agent):
                return
            accept = True
        self._run(em.command("add", spec, accept), f"Adding {agent.title if agent else spec} to Express…")

    def _licence(self, agent: em.ExpressAgent) -> bool:
        lic = agent.licence or {}
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True,
                                   message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.NONE,
                                   text=f"{agent.title} is unfree software")
        url = GLib.markup_escape_text(lic.get("url", ""))
        name = GLib.markup_escape_text(lic.get("name", "its licence"))
        dialog.format_secondary_markup(
            f"Its makers' terms apply: <a href=\"{url}\">{name}</a>. Express installs it for "
            "you alone, in your Express folder.")
        dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("_Accept and Add", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        answer = dialog.run()
        dialog.destroy()
        return answer == Gtk.ResponseType.OK

    # The AI Agents page ------------------------------------------------------------

    def agents_box(self, attrs: list[str]) -> Gtk.Widget | None:
        """"Newest now" for the agents of a section (ATTRS), or None without Express."""
        if not em.program():
            return None
        mine = [a for a in self.agents if a.attr in attrs]
        if not mine:
            return None
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        heading = Gtk.Label(xalign=0, margin_top=6)
        heading.set_markup("<b>Newest now, with Express</b>")
        box.pack_start(heading, False, False, 0)
        note = Gtk.Label(label=INTRO, xalign=0, wrap=True)
        note.get_style_context().add_class("dim-label")
        box.pack_start(note, False, False, 0)
        self.agent_list = Gtk.ListBox()
        self.agent_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self._agent_rows = mine
        frame = Gtk.Frame()
        frame.add(self.agent_list)
        box.pack_start(frame, False, False, 0)
        self.agent_status = Gtk.Label(xalign=0, wrap=True)
        self.agent_status.get_style_context().add_class("dim-label")
        box.pack_start(self.agent_status, False, False, 0)
        self._fill_agents(em.installed())
        return box

    def _fill_agents(self, tools: list[em.Tool]) -> None:
        if self.agent_list is None:
            return
        for child in self.agent_list.get_children():
            self.agent_list.remove(child)
        for agent in self._agent_rows:
            tool = em.tool_for(agent.spec, tools)
            row = Gtk.Box(spacing=8, margin=6)
            label = Gtk.Label(xalign=0)
            state = (f"{tool.version} in Express" if tool else "not in Express")
            label.set_markup(f"{GLib.markup_escape_text(agent.title)}  "
                             f"<span alpha='60%'>{GLib.markup_escape_text(state)}</span>")
            row.pack_start(label, True, True, 0)
            if tool:
                up = Gtk.Button.new_with_label("Update")
                up.connect("clicked", lambda _b, t=tool: self._run(
                    em.command("upgrade", t.tool), f"Looking for a newer {t.name}…"))
                row.pack_end(up, False, False, 0)
                rm = Gtk.Button.new_with_label("Remove")
                rm.connect("clicked", lambda _b, t=tool: self._run(
                    em.command("remove", t.tool), f"Removing {t.name} from Express…"))
                row.pack_end(rm, False, False, 0)
            else:
                add = Gtk.Button.new_with_label("Newest Now (Express)")
                add.get_accessible().set_name(f"Add the newest {agent.title} with Express")
                add.connect("clicked", lambda _b, a=agent: self.add(a.spec, a))
                row.pack_end(add, False, False, 0)
            self.agent_list.add(row)
        self.agent_list.show_all()

    # The Express page ----------------------------------------------------------------

    def page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=12)
        intro = Gtk.Label(label=INTRO + " Programs from Express come first: they're used "
                          "instead of the ones TulsiOS installed.", xalign=0, wrap=True)
        page.pack_start(intro, False, False, 0)
        buttons = Gtk.Box(spacing=8)
        add = Gtk.Button.new_with_mnemonic("_Add a Tool…")
        add.connect("clicked", lambda _b: self._add_dialog())
        buttons.pack_start(add, False, False, 0)
        update = Gtk.Button.new_with_mnemonic("_Update All")
        update.connect("clicked", lambda _b: self._run(em.command("upgrade"), "Looking for newer releases…"))
        buttons.pack_start(update, False, False, 0)
        undo = Gtk.Button.new_with_mnemonic("_Undo Last Change")
        undo.connect("clicked", lambda _b: self._run(em.command("undo"), "Undoing…"))
        buttons.pack_start(undo, False, False, 0)
        history = Gtk.Button.new_with_mnemonic("_History")
        history.connect("clicked", lambda _b: self._history())
        buttons.pack_start(history, False, False, 0)
        page.pack_start(buttons, False, False, 0)
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.status.get_style_context().add_class("dim-label")
        page.pack_start(self.status, False, False, 0)
        self.page_list = Gtk.ListBox()
        self.page_list.set_selection_mode(Gtk.SelectionMode.NONE)
        scrolled = Gtk.ScrolledWindow(vexpand=True)
        scrolled.add(self.page_list)
        page.pack_start(scrolled, True, True, 0)
        self._fill_page(em.installed())
        return page

    def _fill_page(self, tools: list[em.Tool]) -> None:
        if self.page_list is None:
            return
        for child in self.page_list.get_children():
            self.page_list.remove(child)
        if not tools:
            empty = Gtk.Label(label="Nothing in Express yet. Add a Tool…, or an agent from the AI Agents page.",
                              xalign=0, wrap=True, margin=12)
            empty.get_style_context().add_class("dim-label")
            self.page_list.add(empty)
        for t in tools:
            row = Gtk.Box(spacing=8, margin=6)
            text = Gtk.Label(xalign=0)
            follow = "follows the newest release" if t.follows_newest else "kept at this version"
            programs = ", ".join(t.programs) or "no programs"
            under = " · starts under Starah" if t.agent else ""
            text.set_markup(f"<b>{GLib.markup_escape_text(t.name)}</b> {GLib.markup_escape_text(t.version)}\n"
                            f"<span alpha='60%'>{GLib.markup_escape_text(t.tool)} · {follow} · "
                            f"{GLib.markup_escape_text(programs)}{under}</span>")
            row.pack_start(text, True, True, 0)
            rm = Gtk.Button.new_with_label("Remove")
            rm.connect("clicked", lambda _b, x=t: self._run(em.command("remove", x.tool), f"Removing {x.name}…"))
            row.pack_end(rm, False, False, 0)
            up = Gtk.Button.new_with_label("Update")
            up.connect("clicked", lambda _b, x=t: self._run(em.command("upgrade", x.tool), f"Updating {x.name}…"))
            row.pack_end(up, False, False, 0)
            self.page_list.add(row)
        self.page_list.show_all()

    def refresh(self) -> None:
        tools = em.installed()
        self._fill_agents(tools)
        self._fill_page(tools)

    def _history(self) -> None:
        ok, out = em.run([em.program() or "tulsi-express", "history"])
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, message_type=Gtk.MessageType.INFO,
                                   buttons=Gtk.ButtonsType.CLOSE, text="Express's history")
        dialog.format_secondary_text(out if ok and out else "No changes yet.")
        dialog.run()
        dialog.destroy()

    def _add_dialog(self) -> None:
        """A tool by name: mise's registry, searched as you type, or any mise spec."""
        dialog = Gtk.Dialog(title="Add a Tool to Express", transient_for=self.window, modal=True)
        dialog.set_default_size(520, 460)
        dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        add = dialog.add_button("_Add", Gtk.ResponseType.OK)
        add.get_style_context().add_class("suggested-action")
        dialog.set_default_response(Gtk.ResponseType.OK)
        area = dialog.get_content_area()
        area.set_spacing(8)
        area.set_border_width(12)
        area.pack_start(Gtk.Label(label="A tool's name (node, go, ripgrep, …) or a mise spec "
                                  "(npm:@scope/package, pipx:package, name@version).",
                                  xalign=0, wrap=True), False, False, 0)
        entry = Gtk.SearchEntry()
        entry.set_activates_default(True)
        area.pack_start(entry, False, False, 0)
        store = Gtk.ListStore(str, str)
        rows = em.registry()
        for name, backends in rows:
            store.append([name, backends])
        filtered = store.filter_new()
        filtered.set_visible_func(
            lambda model, it, _d: entry.get_text().lower() in model[it][0].lower())
        view = Gtk.TreeView(model=filtered, headers_visible=True)
        for i, title in enumerate(("Tool", "From")):
            view.append_column(Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=i))
        view.connect("row-activated", lambda v, path, _c: (
            entry.set_text(filtered[path][0]), dialog.response(Gtk.ResponseType.OK)))
        entry.connect("search-changed", lambda _e: filtered.refilter())
        scrolled = Gtk.ScrolledWindow(vexpand=True)
        scrolled.add(view)
        area.pack_start(scrolled, True, True, 0)
        dialog.show_all()
        answer = dialog.run()
        spec = entry.get_text().strip()
        dialog.destroy()
        if answer == Gtk.ResponseType.OK and spec:
            agent = next((a for a in self.agents if a.spec == spec), None)
            self.add(spec, agent)
