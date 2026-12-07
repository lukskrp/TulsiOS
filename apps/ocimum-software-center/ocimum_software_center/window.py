"""Main window: a sidebar of pages (Featured, the categories and All Software to
browse, ADR 0051; then Search, AI Agents, Installed, Extensions, Updates and
History) plus the change flow.

Change flow (same for every page): Plan -> confirmation dialog -> Apply ->
progress panel follows Progress signals -> on Finished refresh everything and
offer Undo.
"""

from __future__ import annotations

import subprocess
import threading

from gi.repository import Gio, GLib, Gtk

from . import dialogs
from .client import Client, TulsiError
from .links import LinkError, firefox_extension_id, parse_extension_link
from .model import (
    BROWSER_TITLES,
    MAX_RESULTS,
    JobTracker,
    Package,
    describe_change,
    done_text,
    extensions_of,
    history_title,
    normalize_query,
    ops_add_extension,
    ops_enable_service,
    ops_install,
    ops_keep_source,
    ops_remove,
    ops_remove_extension,
    upgrade_status,
)
from .progress import ProgressPanel
from .rows import ExtensionRow, HistoryRow, PackageRow, placeholder
from tulsi_i18n import _, ngettext

HISTORY_LIMIT = 50


def _clear(listbox: Gtk.ListBox) -> None:
    for child in listbox.get_children():
        listbox.remove(child)


def _scrolled(child: Gtk.Widget) -> Gtk.ScrolledWindow:
    scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
    scroller.add(child)
    return scroller


def _listbox() -> Gtk.ListBox:
    listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
    listbox.set_header_func(_separator_header)
    return listbox


def _separator_header(row: Gtk.ListBoxRow, before: Gtk.ListBoxRow | None) -> None:
    if before is not None and row.get_header() is None:
        row.set_header(Gtk.Separator())


class Window(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application, client: Client):
        super().__init__(application=app, title=_("Software Center"), default_width=1080, default_height=720)
        self.client = client
        self.jobs = JobTracker()
        self.installed: set[str] = set()
        self.extensions: list[tuple[str, str]] = []
        self._search_serial = 0
        self._last_change_was_undo = False

        client.connect("progress", self._on_progress)
        client.connect("finished", self._on_finished)

        from . import categories

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        # Featured first: what to start with (ADR 0034); then the categories and
        # All Software to browse (ADR 0051).
        self.featured_lists: list[Gtk.ListBox] = []
        self.category_lists: list[Gtk.ListBox] = []
        self._browse = {"offset": 0, "total": 0, "serial": 0, "loaded": False}
        all_categories = categories.load()
        self._category_pages = {c.page for c in all_categories}
        # Express (ADR 0061): the newest agents and tools in ~/Express.
        from . import express_model, express_ui
        self.express = express_ui.Express(self)
        has_express = express_model.program() is not None
        # The home system (ADR 0064): software just for the person, from Arch and the AUR.
        from . import home_model, home_ui
        self.home = home_ui.HomeSystem(self) if home_model.program() else None
        pages: list[tuple[str, str, str, Gtk.Widget] | None] = [
            ("featured", _("Featured"), "starred-symbolic", self._build_featured_page()),
        ]
        for category in all_categories:
            pages.append((category.page, category.title, category.icon,
                          self._build_category_page(category)))
        pages += [
            ("all", _("All Software"), "view-list-symbolic", self._build_all_page()),
            None,
            ("search", _("Search"), "system-search-symbolic", self._build_search_page()),
            ("ai", _("AI Agents"), "org.tulsi.AIAgents", self._build_ai_page()),
        ]
        if has_express:
            pages.append(("express", _("Express"), "media-seek-forward-symbolic", self.express.page()))
        if self.home:
            pages.append(("home-system", _("My Home System"), "user-home-symbolic", self.home.page()))
        pages += [
            ("installed", _("Installed"), "emblem-ok-symbolic", self._build_installed_page()),
            ("extensions", _("Extensions"), "application-x-addon-symbolic",
             self._build_extensions_page()),
            ("updates", _("Updates"), "software-update-available-symbolic",
             self._build_updates_page()),
            ("history", _("History"), "document-open-recent-symbolic", self._build_history_page()),
        ]
        for page in pages:
            if page is not None:
                name, title, _icon, widget = page
                self.stack.add_titled(widget, name, title)
        self.stack.connect("notify::visible-child-name", self._on_page_changed)

        header = Gtk.HeaderBar(show_close_button=True, title=_("Software Center"))
        header.pack_end(self._build_settings_menu())
        self.set_titlebar(header)

        self.infobar = Gtk.InfoBar(show_close_button=True, revealed=False)
        self.infobar.connect("response", self._on_infobar_response)
        self.info_label = Gtk.Label(xalign=0, wrap=True)
        self.infobar.get_content_area().add(self.info_label)
        self.undo_button = self.infobar.add_button(_("Undo"), 1)

        self.progress = ProgressPanel()

        body = Gtk.Box()
        body.pack_start(self._build_sidebar(pages), False, False, 0)
        body.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 0)
        body.pack_start(self.stack, True, True, 0)

        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        main.pack_start(self.infobar, False, False, 0)
        main.pack_start(body, True, True, 0)
        main.pack_end(self.progress, False, False, 0)
        self.add(main)
        self.show_all()
        self.infobar.set_revealed(False)
        self.undo_button.hide()

        self.refresh_state()
        self.search_entry.grab_focus()

    # ---------------------------------------------------------------- settings

    def _build_settings_menu(self) -> Gtk.Widget:
        """The header bar's Settings menu: the person's own choices.

        "Run programs from other distributions automatically" (ADR 0049): a file in
        their home, no administrator, nothing system-wide."""
        from .adopt import AUTOMATIC_EXPLANATION, AUTOMATIC_LABEL, automatic_enabled, run_anyway_program

        button = Gtk.MenuButton(tooltip_text=_("Settings"))
        button.add(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=12)
        row = Gtk.Box(spacing=12)
        label = Gtk.Label(label=AUTOMATIC_LABEL, xalign=0)
        row.pack_start(label, True, True, 0)
        self.automatic_switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.automatic_switch.set_active(automatic_enabled())
        self.automatic_switch.set_sensitive(run_anyway_program() is not None)
        self.automatic_switch.connect("notify::active", self._on_automatic_toggled)
        row.pack_start(self.automatic_switch, False, False, 0)
        box.pack_start(row, False, False, 0)
        explanation = Gtk.Label(label=AUTOMATIC_EXPLANATION, xalign=0, wrap=True, max_width_chars=50)
        explanation.get_style_context().add_class("dim-label")
        box.pack_start(explanation, False, False, 0)
        more = Gtk.Button(label=_("Learn more"), halign=Gtk.Align.START, relief=Gtk.ReliefStyle.NONE)
        more.connect("clicked", lambda _b: self._open_wiki("other-linux-programs"))
        box.pack_start(more, False, False, 0)
        box.show_all()
        popover = Gtk.Popover()
        popover.add(box)
        popover.connect("show", lambda _p: self.automatic_switch.set_active(automatic_enabled()))
        button.set_popover(popover)
        return button

    def _on_automatic_toggled(self, switch: Gtk.Switch, _param) -> None:
        from .adopt import automatic_enabled, set_automatic

        if switch.get_active() != automatic_enabled():
            set_automatic(switch.get_active())

    def _open_wiki(self, page: str) -> None:
        try:
            Gio.Subprocess.new(["tulsi-wiki", page], Gio.SubprocessFlags.NONE)
        except GLib.Error:
            pass

    # ---------------------------------------------------------------- sidebar

    def _build_sidebar(self, pages) -> Gtk.Widget:
        """The left column (ADR 0051): Featured, the categories and All Software to
        browse, then a line, then Search and the pages that manage what you have.
        `pages`: (name, title, icon, widget) tuples, None for the line."""
        self.sidebar = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        self.sidebar.get_style_context().add_class("sidebar")
        self._sidebar_rows: dict[str, Gtk.ListBoxRow] = {}
        line_before = set()
        previous = None
        for page in pages:
            if page is None:
                line_before.add(previous)
                continue
            name, title, icon, _widget = page
            row = Gtk.ListBoxRow()
            row.page_name = name
            box = Gtk.Box(spacing=10, margin_start=12, margin_end=16, margin_top=7, margin_bottom=7)
            image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR)
            box.pack_start(image, False, False, 0)
            box.pack_start(Gtk.Label(label=title, xalign=0), True, True, 0)
            row.add(box)
            self.sidebar.add(row)
            self._sidebar_rows[name] = row
            previous = name

        def header(row: Gtk.ListBoxRow, before: Gtk.ListBoxRow | None) -> None:
            wanted = before is not None and before.page_name in line_before
            if wanted and row.get_header() is None:
                row.set_header(Gtk.Separator(margin_top=6, margin_bottom=6))
            elif not wanted and row.get_header() is not None:
                row.set_header(None)

        self.sidebar.set_header_func(header)
        self.sidebar.select_row(self._sidebar_rows["featured"])
        self.sidebar.connect("row-selected", self._on_sidebar_selected)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_size_request(210, -1)
        scroller.add(self.sidebar)
        return scroller

    def _on_sidebar_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if row is not None and self.stack.get_visible_child_name() != row.page_name:
            self.stack.set_visible_child_name(row.page_name)

    # ---------------------------------------------------------------- pages

    def _build_category_page(self, category) -> Gtk.Widget:
        """A category's apps (categories.json, ADR 0051), each one click to install."""
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=12)
        top = Gtk.Box(spacing=12)
        icon = Gtk.Image.new_from_icon_name(category.icon, Gtk.IconSize.DIALOG)
        icon.set_pixel_size(48)
        top.pack_start(icon, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        heading = Gtk.Label(xalign=0)
        heading.set_markup(_("<big><b>{title}</b></big>").format(title=GLib.markup_escape_text(category.title)))
        text.pack_start(heading, False, False, 0)
        if category.intro:
            note = Gtk.Label(label=category.intro, xalign=0, wrap=True)
            note.get_style_context().add_class("dim-label")
            text.pack_start(note, False, False, 0)
        top.pack_start(text, True, True, 0)
        page.pack_start(top, False, False, 6)
        listbox = _listbox()
        for app in category.apps:
            # The build for this computer's graphics (ollama-cuda, strata-rocm, …; ADR 0053).
            attr = app.attr_for(self._gpu_kind()) if app.variants else app.attr
            description = app.blurb + (_(" Needs: {needs}.").format(needs=app.needs) if app.needs else "")
            package = Package(attr=attr, pname=app.name, description=description,
                              unfree=category.unfree)
            package.installed = attr in self.installed
            listbox.add(self._package_row(package))
        frame = Gtk.Frame()
        frame.add(listbox)
        page.pack_start(frame, False, False, 0)
        more = Gtk.Button(label=_("See All Software A–Z"), halign=Gtk.Align.START,
                          relief=Gtk.ReliefStyle.NONE)
        more.connect("clicked", lambda _b: self.stack.set_visible_child_name("all"))
        page.pack_start(more, False, False, 0)
        self.category_lists.append(listbox)
        return _scrolled(page)

    def _gpu_kind(self) -> str:
        """This computer's graphics, for picking an engine's build: read once from
        /sys (no nvidia-smi, so the window opens quickly)."""
        if not hasattr(self, "_gpu_kind_cache"):
            from . import ai_check

            try:
                self._gpu_kind_cache = ai_check.gpu_kind(ai_check.detect(use_nvidia_smi=False))
            except Exception:  # noqa: BLE001 - a guess failing must not stop the window
                self._gpu_kind_cache = ""
        return self._gpu_kind_cache

    def _build_all_page(self) -> Gtk.Widget:
        """Every package A–Z, a page at a time (tulsid Browse, ADR 0051): letters to
        jump, Previous/Next to turn pages, and libraries hidden unless asked for."""
        from .categories import LETTERS

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        letters = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                              min_children_per_line=13, max_children_per_line=26)
        for letter in LETTERS:
            button = Gtk.Button(label=letter, relief=Gtk.ReliefStyle.NONE,
                                tooltip_text=_("Jump to {letter}").format(letter=letter))
            button.connect("clicked", lambda _b, l=letter: self._browse_load(start=l.lower()))
            letters.add(button)
        page.pack_start(letters, False, False, 0)

        options = Gtk.Box(spacing=12)
        self.browse_status = Gtk.Label(xalign=0)
        self.browse_status.get_style_context().add_class("dim-label")
        options.pack_start(self.browse_status, True, True, 0)
        options.pack_start(Gtk.Label(label=_("Show libraries and language packages")), False, False, 0)
        self.browse_nested = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.browse_nested.connect("notify::active", lambda *_: self._browse_load(offset=0))
        options.pack_start(self.browse_nested, False, False, 0)
        page.pack_start(options, False, False, 0)

        self.browse_stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        spinner = Gtk.Spinner(active=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        spinner.set_size_request(32, 32)
        self.browse_stack.add_named(spinner, "loading")
        self.browse_empty = placeholder("dialog-information", _("Nothing here"))
        self.browse_stack.add_named(self.browse_empty, "empty")
        self.browse_list = _listbox()
        self.browse_scroller = _scrolled(self.browse_list)
        self.browse_stack.add_named(self.browse_scroller, "list")
        page.pack_start(self.browse_stack, True, True, 0)

        pager = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        self.browse_previous = Gtk.Button.new_with_mnemonic(_("_Previous"))
        self.browse_previous.connect("clicked", lambda _b: self._browse_turn(-1))
        self.browse_page = Gtk.Label()
        self.browse_next = Gtk.Button.new_with_mnemonic(_("_Next"))
        self.browse_next.connect("clicked", lambda _b: self._browse_turn(1))
        pager.pack_start(self.browse_previous, False, False, 0)
        pager.pack_start(self.browse_page, False, False, 0)
        pager.pack_start(self.browse_next, False, False, 0)
        page.pack_start(pager, False, False, 0)
        return page

    def _browse_turn(self, direction: int) -> None:
        from .categories import next_offset, previous_offset

        offset, total = self._browse["offset"], self._browse["total"]
        target = previous_offset(offset) if direction < 0 else next_offset(offset, total)
        if target is not None:
            self._browse_load(offset=target)

    def _browse_load(self, offset: int | None = None, start: str = "") -> None:
        """Loads a page of All Software: from `offset`, or from letter `start`."""
        from .categories import PAGE_SIZE, next_offset, page_label

        self._browse["serial"] += 1
        serial = self._browse["serial"]
        self._browse["loaded"] = True
        if offset is None:
            offset = self._browse["offset"]
        self.browse_stack.set_visible_child_name("loading")
        self.browse_previous.set_sensitive(False)
        self.browse_next.set_sensitive(False)

        def done(page: dict) -> None:
            if serial != self._browse["serial"]:
                return  # a newer page was asked for
            total, first = page.get("total", 0), page.get("offset", 0)
            self._browse.update(offset=first, total=total)
            _clear(self.browse_list)
            packages = [Package.from_json(p) for p in page.get("packages", [])]
            for package in packages:
                self.browse_list.add(self._package_row(package))
            self.browse_list.show_all()
            self.browse_page.set_text(page_label(first, total))
            self.browse_status.set_text(ngettext("{count} package", "{count} packages", total).format(
                count=f"{total:,}"))
            self.browse_previous.set_sensitive(first > 0)
            self.browse_next.set_sensitive(next_offset(first, total) is not None)
            if packages:
                self.browse_stack.set_visible_child_name("list")
                self.browse_scroller.get_vadjustment().set_value(0)
            else:
                self.browse_empty.body.set_text(_("There are no more packages."))
                self.browse_stack.set_visible_child_name("empty")

        def failed(error: TulsiError) -> None:
            if serial != self._browse["serial"]:
                return
            self.browse_empty.body.set_text(error.message)
            self.browse_stack.set_visible_child_name("empty")

        self.client.browse(offset, PAGE_SIZE, start, not self.browse_nested.get_active(),
                           done, failed)

    def _build_search_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        self.search_entry = Gtk.SearchEntry(placeholder_text=_("Search for software to install"))
        self.search_entry.connect("search-changed", self._on_search_changed)
        clamp = Gtk.Box(halign=Gtk.Align.CENTER, spacing=8)
        self.search_entry.set_size_request(520, -1)
        clamp.pack_start(self.search_entry, False, False, 0)
        # Downloads and links: the step-by-step "Install the TulsiOS Way" window (ADR 0018).
        from_file = Gtk.Button.new_with_mnemonic(_("Install from a _File or Link…"))
        from_file.connect("clicked", lambda _b: self.install_from_file_or_link())
        clamp.pack_start(from_file, False, False, 0)
        page.pack_start(clamp, False, False, 0)

        self.search_stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.search_hint = placeholder(
            "system-software-install",
            _("Find software"),
            _("Type a name or what it does, e.g. “video player” or “gimp”."),
        )
        self.search_stack.add_named(self.search_hint, "hint")
        spinner = Gtk.Spinner(active=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        spinner.set_size_request(32, 32)
        self.search_stack.add_named(spinner, "loading")
        self.search_empty = placeholder("edit-find", _("No results"))
        self.search_stack.add_named(self.search_empty, "empty")
        self.search_list = _listbox()
        self.search_stack.add_named(_scrolled(self.search_list), "results")
        page.pack_start(self.search_stack, True, True, 0)
        return page

    def _build_featured_page(self) -> Gtk.Widget:
        """Good software to start with, by what people want to do (featured.json)."""
        from . import featured

        sections = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=12)
        for section in featured.load():
            heading = Gtk.Label(xalign=0, margin_top=6)
            heading.set_markup(_("<b>{title}</b>").format(title=GLib.markup_escape_text(section.title)))
            sections.pack_start(heading, False, False, 0)
            if section.intro:
                note = Gtk.Label(label=section.intro, xalign=0, wrap=True)
                note.get_style_context().add_class("dim-label")
                sections.pack_start(note, False, False, 0)
            listbox = _listbox()
            for app in section.apps:
                package = Package(attr=app.attr, pname=app.name, description=app.blurb)
                package.installed = app.attr in self.installed
                listbox.add(self._package_row(package))
            frame = Gtk.Frame()
            frame.add(listbox)
            sections.pack_start(frame, False, False, 0)
            self.featured_lists.append(listbox)
        sections.pack_start(self._build_webapps_section(), False, False, 0)
        return _scrolled(sections)

    def _build_webapps_section(self) -> Gtk.Widget:
        """Suggested web apps (webapps.json, ADR 0036): a site in its own window,
        added to the menu only on click. Web App Manager adds any other site."""
        from . import webapps

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        heading = Gtk.Label(xalign=0, margin_top=6)
        heading.set_markup(_("<b>Web apps</b>"))
        box.pack_start(heading, False, False, 0)
        note = Gtk.Label(
            label=_("Websites as apps in the menu, each in its own window with its own "
            "logins. Web App Manager (in the menu) adds any other site."),
            xalign=0, wrap=True)
        note.get_style_context().add_class("dim-label")
        box.pack_start(note, False, False, 0)
        listbox = _listbox()
        for suggestion in webapps.suggestions():
            listbox.add(self._webapp_row(suggestion))
        frame = Gtk.Frame()
        frame.add(listbox)
        box.pack_start(frame, False, False, 0)
        return box

    def _webapp_row(self, suggestion) -> Gtk.ListBoxRow:
        from . import webapps

        row = Gtk.ListBoxRow(activatable=False)
        hbox = Gtk.Box(spacing=12, margin=8)
        icon = Gtk.Image.new_from_icon_name("webapp-manager", Gtk.IconSize.DND)
        hbox.pack_start(icon, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title = Gtk.Label(xalign=0)
        title.set_markup(_("<b>{name}</b>").format(name=GLib.markup_escape_text(suggestion.name)))
        text.pack_start(title, False, False, 0)
        blurb = Gtk.Label(label=suggestion.blurb, xalign=0, wrap=True)
        blurb.get_style_context().add_class("dim-label")
        text.pack_start(blurb, False, False, 0)
        hbox.pack_start(text, True, True, 0)
        button = Gtk.Button(valign=Gtk.Align.CENTER)

        def refresh() -> None:
            added = webapps.find(suggestion.url) is not None
            button.set_label(_("Remove") if added else _("Add to Menu"))
            button.set_sensitive(True)

        def done(error: str | None) -> bool:
            refresh()
            if error:
                dialogs.show_error(self, _("Could not change the {name} web app").format(name=suggestion.name), error)
            return GLib.SOURCE_REMOVE

        def clicked(_button) -> None:
            button.set_sensitive(False)
            existing = webapps.find(suggestion.url)

            def work() -> None:
                try:
                    if existing:
                        webapps.remove(existing)
                    else:
                        webapps.add(suggestion.name, suggestion.url, suggestion.category)
                    GLib.idle_add(done, None)
                except Exception as e:  # shown to the person
                    GLib.idle_add(done, str(e))

            threading.Thread(target=work, daemon=True).start()

        button.connect("clicked", clicked)
        refresh()
        hbox.pack_start(button, False, False, 0)
        row.add(hbox)
        return row

    def _build_ai_page(self) -> Gtk.Widget:
        """Agent CLIs and local model runners, picked out of the package index
        (ai-agents.json, ADR 0023), with the hardware check one click away."""
        from . import ai_agents, ai_check

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=12)
        top = Gtk.Box(spacing=12)
        icon = Gtk.Image.new_from_icon_name("org.tulsi.AIAgents", Gtk.IconSize.DIALOG)
        icon.set_pixel_size(48)
        top.pack_start(icon, False, False, 0)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        intro = Gtk.Label(
            label=_("Cloud agents run on their company's servers: you need an account, not a "
            "fast computer. Local models run here, privately, if your hardware allows."),
            xalign=0,
            wrap=True,
        )
        text.pack_start(intro, False, False, 0)
        self.ai_verdict = Gtk.Label(xalign=0, wrap=True)
        self.ai_verdict.get_style_context().add_class("dim-label")
        text.pack_start(self.ai_verdict, False, False, 0)
        top.pack_start(text, True, True, 0)
        check = Gtk.Button.new_with_mnemonic(_("_Check What My Computer Can Run…"))
        check.set_valign(Gtk.Align.CENTER)
        check.connect("clicked", lambda _b: self.run_ai_check())
        top.pack_end(check, False, False, 0)
        page.pack_start(top, False, False, 0)

        sections = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.ai_lists: list[Gtk.ListBox] = []
        runner = ai_check.last_runner()
        for section in ai_agents.load():
            heading = Gtk.Label(xalign=0, margin_top=6)
            heading.set_markup(_("<b>{title}</b>").format(title=GLib.markup_escape_text(section.title)))
            sections.pack_start(heading, False, False, 0)
            note = Gtk.Label(label=section.intro, xalign=0, wrap=True)
            note.get_style_context().add_class("dim-label")
            sections.pack_start(note, False, False, 0)
            listbox = _listbox()
            for agent in section.agents:
                # The hardware check's pick (ollama-cuda, …) in place of the plain runner.
                attr = runner if runner in agent.variants.values() else agent.attr
                package = Package(
                    attr=attr,
                    pname=agent.name,
                    description=_("{vendor} · {blurb} Needs: {needs}.").format(
                        vendor=agent.vendor, blurb=agent.blurb, needs=agent.needs),
                )
                package.installed = attr in self.installed
                listbox.add(self._package_row(package))
            frame = Gtk.Frame()
            frame.add(listbox)
            sections.pack_start(frame, False, False, 0)
            self.ai_lists.append(listbox)
            if section.kind == "cloud-cli":
                newest = self.express.agents_box([a.attr for a in section.agents])
                if newest is not None:
                    sections.pack_start(newest, False, False, 0)
            if section.kind == "local-runner" and "cat-local-ai" in self._category_pages:
                # Every other engine (Strata, Basalt, vLLM, …) is in the Local AI category.
                more = Gtk.Button.new_with_mnemonic(_("_More Engines in Local AI…"))
                more.set_halign(Gtk.Align.START)
                more.set_relief(Gtk.ReliefStyle.NONE)
                more.connect("clicked", lambda _b: self.stack.set_visible_child_name("cat-local-ai"))
                sections.pack_start(more, False, False, 0)
        page.pack_start(_scrolled(sections), True, True, 0)

        # The check (in a terminal) writes its result; show it when it does.
        self._ai_monitor = Gio.File.new_for_path(str(ai_check.cache_file())).monitor_file(
            Gio.FileMonitorFlags.NONE, None)
        self._ai_monitor.connect("changed", lambda *_a: self._show_ai_verdict())
        self._show_ai_verdict()
        return page

    def _show_ai_verdict(self) -> None:
        from . import ai_check

        verdict = ai_check.last_verdict()
        self.ai_verdict.set_text(
            _("Last hardware check: {verdict}").format(verdict=verdict) if verdict
            else _("Not sure what your computer can run? Check it first."))

    def run_ai_check(self) -> None:
        """tulsi-ai-check in the desktop's terminal, kept open to read."""
        import shutil
        import subprocess

        terminal = shutil.which("tulsi-terminal")
        if not terminal:
            self.show_message(_("tulsi-terminal is not installed."), error=True)
            return
        subprocess.Popen([terminal, "--hold", "--", "tulsi-ai-check"], start_new_session=True,
                         stdin=subprocess.DEVNULL)

    def _build_installed_page(self) -> Gtk.Widget:
        self.installed_stack = Gtk.Stack()
        self.installed_stack.add_named(
            placeholder(
                "package-x-generic",
                _("Nothing installed yet"),
                _("Software you install here is listed on this page."),
            ),
            "empty",
        )
        self.installed_list = _listbox()
        self.installed_stack.add_named(_scrolled(self.installed_list), "list")
        return self.installed_stack

    def _build_extensions_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        intro = Gtk.Label(
            label=_("Extensions you install from the Firefox Add-ons site or the Chrome Web Store "
            "are made declarative automatically and listed here. Removing one uninstalls it "
            "from the browser."),
            xalign=0,
            wrap=True,
        )
        intro.get_style_context().add_class("dim-label")
        page.pack_start(intro, False, False, 0)
        # Or add one by its store page's link.
        link_row = Gtk.Box(spacing=6)
        self.extension_link = Gtk.Entry(
            placeholder_text=_("Link to an extension on addons.mozilla.org or the Chrome Web Store")
        )
        self.extension_link.set_hexpand(True)
        add_button = Gtk.Button.new_with_mnemonic(_("_Add by Link"))

        def add_link(_widget) -> None:
            url = self.extension_link.get_text().strip()
            if url:
                self.add_extension_link(url)
                self.extension_link.set_text("")

        add_button.connect("clicked", add_link)
        self.extension_link.connect("activate", add_link)
        link_row.pack_start(self.extension_link, True, True, 0)
        link_row.pack_start(add_button, False, False, 0)
        page.pack_start(link_row, False, False, 0)
        self.extensions_stack = Gtk.Stack()
        self.extensions_stack.add_named(
            placeholder(
                "application-x-addon",
                _("No declarative extensions yet"),
                _("Install an extension in your browser as usual; it appears here moments later."),
            ),
            "empty",
        )
        self.extensions_list = _listbox()
        frame = Gtk.Frame()
        frame.add(_scrolled(self.extensions_list))
        self.extensions_stack.add_named(frame, "list")
        page.pack_start(self.extensions_stack, True, True, 0)
        return page

    def refresh_extensions(self) -> None:
        _clear(self.extensions_list)
        if not self.extensions:
            self.extensions_stack.set_visible_child_name("empty")
            return
        self.extensions_stack.set_visible_child_name("list")
        for browser, ext_id in self.extensions:
            row = ExtensionRow(browser, ext_id, BROWSER_TITLES.get(browser, browser))
            row.set_busy(self.jobs.busy)
            row.connect("remove-requested", self._on_extension_remove)
            self.extensions_list.add(row)

    def _on_extension_remove(self, _row, browser: str, ext_id: str) -> None:
        self.request_change(
            ops_remove_extension(browser, ext_id), f"Removing {ext_id}", _("Remove")
        )

    def _build_history_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        top = Gtk.Box(spacing=8)
        intro = Gtk.Label(
            label=_("Every change is recorded, by you or by an agent. Undo any of them; "
            "later changes stay."),
            xalign=0,
        )
        intro.get_style_context().add_class("dim-label")
        top.pack_start(intro, True, True, 0)
        self.history_undo = Gtk.Button(label=_("Undo Latest Change"))
        self.history_undo.connect("clicked", lambda _b: self.request_undo())
        top.pack_end(self.history_undo, False, False, 0)
        page.pack_start(top, False, False, 0)
        self.history_list = _listbox()
        frame = Gtk.Frame()
        frame.add(_scrolled(self.history_list))
        page.pack_start(frame, True, True, 0)
        return page

    def _build_updates_page(self) -> Gtk.Widget:
        page = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin=24,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
        )
        icon = Gtk.Image.new_from_icon_name("system-software-update", Gtk.IconSize.DIALOG)
        icon.set_pixel_size(64)
        page.pack_start(icon, False, False, 0)
        self.updates_title = Gtk.Label(label="TulsiOS")
        self.updates_title.get_style_context().add_class("title-2")
        self.updates_title.set_markup("<big><b>TulsiOS</b></big>")
        page.pack_start(self.updates_title, False, False, 0)
        self.updates_detail = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=60)
        self.updates_detail.get_style_context().add_class("dim-label")
        page.pack_start(self.updates_detail, False, False, 0)
        self.updates_spinner = Gtk.Spinner()
        page.pack_start(self.updates_spinner, False, False, 0)
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        self.updates_check = Gtk.Button(label=_("Check Again"))
        self.updates_check.connect("clicked", lambda _b: self.refresh_updates())
        self.updates_upgrade = Gtk.Button(label=_("Upgrade"))
        self.updates_upgrade.get_style_context().add_class("suggested-action")
        self.updates_upgrade.connect("clicked", lambda _b: self.request_upgrade())
        buttons.pack_start(self.updates_check, False, False, 0)
        buttons.pack_start(self.updates_upgrade, False, False, 0)
        page.pack_start(buttons, False, False, 0)
        self._upgrade_info: dict = {}
        return page

    def refresh_updates(self) -> None:
        self.updates_title.set_markup(_("<big><b>Checking for a newer TulsiOS…</b></big>"))
        self.updates_detail.set_text("")
        self.updates_upgrade.set_visible(False)
        self.updates_check.set_sensitive(False)
        self.updates_spinner.start()

        def show(info: dict) -> None:
            self._upgrade_info = info
            title, detail, can_upgrade = upgrade_status(info)
            self.updates_title.set_markup(_("<big><b>{title}</b></big>").format(title=GLib.markup_escape_text(title)))
            self.updates_detail.set_text(detail)
            self.updates_upgrade.set_visible(can_upgrade)
            self.updates_upgrade.set_sensitive(can_upgrade and not self.jobs.busy)
            self.updates_check.set_sensitive(True)
            self.updates_spinner.stop()

        def failed(error: TulsiError) -> None:
            show({"following": "?", "error": error.message})

        self.client.check_upgrade(show, failed)

    def show_updates(self) -> None:
        """The Updates page, checked afresh (the upgrade notification opens it)."""
        if self.stack.get_visible_child_name() == "updates":
            self.refresh_updates()
        else:
            self.stack.set_visible_child_name("updates")
        self.present()

    def request_upgrade(self) -> None:
        if self.jobs.busy:
            self.show_message(_("Another change is still being applied."), error=True)
            return
        info = self._upgrade_info
        new = info.get("availableVersion") or _("the newest release")
        lines = [
            _("From TulsiOS {current} to {new}").format(
                current=info.get("currentVersion") or _("unknown"), new=new),
            _("Your apps, files and settings stay as they are"),
            _("Undo it any time in History; restart afterwards to finish"),
        ]
        if dialogs.confirm(self, _("Upgrade to TulsiOS {version}?").format(version=new), lines, _("Upgrade")):
            self._start(self.client.upgrade, f"Upgrading TulsiOS to {new}")

    def _on_page_changed(self, stack: Gtk.Stack, _pspec) -> None:
        name = stack.get_visible_child_name()
        row = self._sidebar_rows.get(name)
        if row is not None and self.sidebar.get_selected_row() is not row:
            self.sidebar.select_row(row)
        if name == "all" and not self._browse["loaded"]:
            self._browse_load(offset=0)
        elif name == "updates":
            self.refresh_updates()
        elif name == "installed":
            self.refresh_installed()
        elif name == "extensions":
            self.refresh_extensions()
        elif name == "history":
            self.refresh_history()
        elif name == "search":
            self.search_entry.grab_focus()
        elif name == "ai":
            self._show_ai_verdict()
        elif name == "home-system" and self.home:
            self.home.refresh()

    # --------------------------------------------------------------- search

    def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
        self._search_serial += 1
        serial = self._search_serial
        query = normalize_query(entry.get_text())
        if query is None:
            self.search_stack.set_visible_child_name("hint")
            return
        self.search_stack.set_visible_child_name("loading")

        def done(results: list[dict]) -> None:
            if serial != self._search_serial:
                return  # a newer search is underway
            self._show_results([Package.from_json(r) for r in results], query)

        def failed(error: TulsiError) -> None:
            if serial != self._search_serial:
                return
            self.search_empty.body.set_text(error.message)
            self.search_stack.set_visible_child_name("empty")

        self.client.search(query, MAX_RESULTS, done, failed)

    def _show_results(self, packages: list[Package], query: str) -> None:
        from . import equivalents

        _clear(self.search_list)
        # A Windows program's name: its free equivalents first (ADR 0058).
        windows = equivalents.match(query)
        if not packages and windows is None:
            self.search_empty.body.set_text(_("Nothing matches “{query}”.").format(query=query))
            self.search_stack.set_visible_child_name("empty")
            if self.home:
                # Arch Linux or the AUR may have it, for the person alone (ADR 0064).
                none = Gtk.Label(label=_("TulsiOS has nothing that matches “{query}”.").format(query=query),
                                 xalign=0, wrap=True, margin=10)
                self._add_home_results(query, before=[none])
            return
        if windows is not None:
            note = Gtk.Label(xalign=0, wrap=True, margin=10)
            note.set_markup(_("<b>Instead of {title}</b>, these free programs do the same job:").format(
                title=GLib.markup_escape_text(windows.title)))
            header = Gtk.ListBoxRow(activatable=False, selectable=False)
            header.add(note)
            header.show_all()
            self.search_list.add(header)
            packages = [p for p in packages if p.attr not in windows.attrs]
            serial = self._search_serial
            for i, attr in enumerate(windows.attrs):
                def add(info: dict | None, pos=i + 1, attr=attr) -> None:
                    if serial != self._search_serial:
                        return  # a newer search is showing
                    row = self._package_row(Package.from_json(info) if info else Package(attr=attr))
                    self.search_list.insert(row, pos)

                self.client.package_info(attr, add, lambda _e, add=add: add(None))
        for package in packages:
            self.search_list.add(self._package_row(package))
        self.search_stack.set_visible_child_name("results")
        if self.home:
            self._add_home_results(query)

    def _add_home_results(self, query: str, before: list[Gtk.Widget] = ()) -> None:
        """Arch Linux's and the AUR's matches under TulsiOS's (ADR 0064), added when
        they arrive if this search is still the one showing."""
        serial = self._search_serial
        pending = list(before)

        def add(widget: Gtk.Widget) -> None:
            for w in pending:
                self._add_search_widget(w)
            pending.clear()
            self._add_search_widget(widget)
            self.search_stack.set_visible_child_name("results")

        self.home.search_rows(query, lambda: serial == self._search_serial, add)

    def _add_search_widget(self, widget: Gtk.Widget) -> None:
        row = Gtk.ListBoxRow(activatable=False, selectable=False)
        row.add(widget)
        row.show_all()
        self.search_list.add(row)

    def _package_row(self, package: Package) -> PackageRow:
        row = PackageRow(package)
        row.set_busy(self.jobs.busy)
        row.connect("requested", self._on_row_requested)
        row.connect("try-requested", self._on_try_requested)
        return row

    def _on_try_requested(self, _row: PackageRow, attr: str, program: str) -> None:
        """Runs it without installing (ADR 0057), in its own window, so the
        Software Center stays free for other changes."""
        try:
            subprocess.Popen(["tulsi-try", attr, program], start_new_session=True)
        except OSError as e:
            self.show_message(_("Cannot try {attr}: {error}").format(attr=attr, error=e), error=True)

    def _on_row_requested(self, _row: PackageRow, attr: str, install: bool) -> None:
        if install:
            self.install(attr)
        else:
            self.request_change(ops_remove(attr), f"Removing {attr}", _("Remove"))

    def _on_keep_requested(self, _row, attr: str, keep: bool) -> None:
        verb = _("Keeping") if keep else _("Releasing")
        self.request_change(ops_keep_source(attr, keep), _("{verb} the download of {name}").format(
            verb=verb, name=attr), _("Apply"))

    # ------------------------------------------------------- state & lists

    def refresh_state(self) -> None:
        def done(state: dict) -> None:
            self.installed = set(state.get("packages", []))
            self.kept = set(state.get("keepSources", []))
            self.extensions = extensions_of(state)
            self._sync_rows()
            page = self.stack.get_visible_child_name()
            if page == "installed":
                self.refresh_installed()
            elif page == "extensions":
                self.refresh_extensions()

        self.client.get_state(done, lambda e: self.show_message(e.message, error=True))

    def _sync_rows(self) -> None:
        for row in [r for box in (self.search_list, self.browse_list, *self.ai_lists,
                                  *self.featured_lists, *self.category_lists)
                    for r in box.get_children()]:
            if isinstance(row, PackageRow):
                row.set_installed(row.package.attr in self.installed)
                row.set_busy(self.jobs.busy)

    def refresh_installed(self) -> None:
        _clear(self.installed_list)
        if not self.installed:
            self.installed_stack.set_visible_child_name("empty")
            return
        self.installed_stack.set_visible_child_name("list")
        for attr in sorted(self.installed):
            self._add_installed_row(attr)

    def _add_installed_row(self, attr: str) -> None:
        def add(info: dict | None) -> None:
            package = Package.from_json(info) if info else Package(attr=attr)
            package.installed = True
            if (info or {}).get("local"):
                row = PackageRow(package, kept=attr in getattr(self, "kept", set()))
                row.set_busy(self.jobs.busy)
                row.connect("requested", self._on_row_requested)
                row.connect("keep-requested", self._on_keep_requested)
                self.installed_list.add(row)
            else:
                self.installed_list.add(self._package_row(package))

        # Details are optional: fall back to the bare name if lookup fails.
        self.client.package_info(attr, add, lambda _e: add(None))

    def refresh_history(self) -> None:
        def done(entries: list[dict]) -> None:
            _clear(self.history_list)
            # A short history ends where it starts, which cannot be undone.
            complete = len(entries) < HISTORY_LIMIT
            for i, entry in enumerate(entries):
                start = complete and i == len(entries) - 1
                row = HistoryRow(entry, None if start else self.request_undo_change)
                row.set_busy(self.jobs.busy)
                self.history_list.add(row)
            self.history_undo.set_sensitive(len(entries) > 1 and not self.jobs.busy)

        self.client.history(HISTORY_LIMIT, done, lambda e: self.show_message(e.message, error=True))

    # ---------------------------------------------------------- change flow

    def install(self, attr: str) -> None:
        """Installs `attr`; for an allow-listed unfree agent, asks to accept its licence first."""

        def with_info(info: dict | None) -> None:
            package = Package.from_json(info) if info else Package(attr=attr)
            accept = False
            if package.needs_license:
                if not dialogs.accept_license(
                    self, package.title, package.license_name, package.license_url
                ):
                    return
                accept = True
            self.request_change(
                ops_install(attr, accept_license=accept), f"Installing {attr}", _("Install")
            )

        self.client.package_info(attr, with_info, lambda _e: with_info(None))

    def install_from_file_or_link(self) -> None:
        """Chooses a downloaded file, or takes a link, and opens tulsi-adopt with it."""
        choice = dialogs.file_or_link(self)
        if choice is None:
            return
        kind, value = choice
        self.open_adopt(kind, value)

    def open_adopt(self, kind: str, value: str) -> None:
        """tulsi-adopt --file PATH or --url LINK, in its own process."""
        import shutil
        import subprocess

        tulsi_adopt = shutil.which("tulsi-adopt")
        if not tulsi_adopt:
            self.show_message(_("tulsi-adopt is not installed."), error=True)
            return
        flag = "--file" if kind == "file" else "--url"
        subprocess.Popen([tulsi_adopt, flag, value], start_new_session=True,
                         stdin=subprocess.DEVNULL)

    def enable_service(self, name: str) -> None:
        """Turns on the NixOS service `name` (services.<name>.enable)."""
        self.request_change(ops_enable_service(name), f"Enabling {name}", _("Turn On"))

    def add_extension_link(self, url: str) -> None:
        """Adds the extension a store link points at (looked up for Firefox)."""
        try:
            browser, ref, lookup = parse_extension_link(url)
        except LinkError as e:
            self.show_message(str(e), error=True)
            return

        def add(ext_id: str) -> bool:
            self.request_change(
                ops_add_extension(browser, ext_id), f"Adding {ext_id}", _("Add")
            )
            return GLib.SOURCE_REMOVE

        def failed(message: str) -> bool:
            self.show_message(message, error=True)
            return GLib.SOURCE_REMOVE

        if not lookup:
            add(ref)
            return

        def resolve() -> None:
            try:
                ext_id = firefox_extension_id(ref)
            except LinkError as e:
                GLib.idle_add(failed, str(e))
                return
            GLib.idle_add(add, ext_id)

        threading.Thread(target=resolve, daemon=True).start()

    def request_change(self, ops: list[dict], label: str, apply_label: str) -> None:
        if self.jobs.busy:
            self.show_message(_("Another change is still being applied."), error=True)
            return

        def planned(plan: dict) -> None:
            changes = [describe_change(c) for c in plan.get("changes", [])]
            if not changes:
                self.show_message(_("Nothing to change."))
                return
            heading = (_("Apply these changes?") if len(changes) > 1
                       else _("{change}?").format(change=changes[0]))
            if dialogs.confirm(self, heading, changes, apply_label):
                self._start(lambda ok, err: self.client.apply(ops, ok, err), label)
            else:
                # Controls that started the change (a checkbox) show the state again.
                self.refresh_state()

        self.client.plan(ops, planned, self._on_request_error)

    def request_undo(self) -> None:
        if self.jobs.busy:
            self.show_message(_("Another change is still being applied."), error=True)
            return

        def got_history(entries: list[dict]) -> None:
            if len(entries) < 2:
                self.show_message(_("There is nothing to undo."))
                return
            latest = history_title(entries[0]["summary"])
            if dialogs.confirm(self, _("Undo the latest change?"), [latest], _("Undo")):
                self._start(self.client.undo, f"Undoing “{latest}”", is_undo=True)

        self.client.history(2, got_history, self._on_request_error)

    def request_undo_change(self, entry: dict) -> None:
        """Undo one earlier change from the History page; later changes stay."""
        if self.jobs.busy:
            self.show_message(_("Another change is still being applied."), error=True)
            return
        commit = entry["commit"]
        title = history_title(entry["summary"])

        def planned(plan: dict) -> None:
            changes = [describe_change(c) for c in plan.get("changes", [])] or [title]
            if dialogs.confirm(self, _("Undo “{title}”?").format(title=title), changes, _("Undo")):
                self._start(
                    lambda ok, err: self.client.undo_change(commit, ok, err),
                    f"Undoing “{title}”",
                    is_undo=True,
                )

        # tulsid works out what it means today, or explains why it cannot.
        self.client.plan_undo(commit, planned, self._on_request_error)

    def _start(self, call, label: str, *, is_undo: bool = False) -> None:
        self._last_change_was_undo = is_undo
        self.jobs.begin(label)
        self._set_busy()
        self.progress.start(_("{label}…").format(label=label))

        def started(job: int) -> None:
            if job == 0:
                self.jobs.cancel()
                self._set_busy()
                self.progress.finish(True, _("Nothing to change."))
                return
            lines, result = self.jobs.started(job)
            for line in lines:
                self.progress.append(line)
            if result is not None:
                self._job_done(*result)

        def failed(error: TulsiError) -> None:
            self.jobs.cancel()
            self._set_busy()
            self.progress.finish(False, error.message)
            self._on_request_error(error)

        call(started, failed)

    def _on_progress(self, _client, job: int, line: str) -> None:
        if self.jobs.progress(job, line):
            self.progress.append(line)

    def _on_finished(self, _client, job: int, success: bool, message: str) -> None:
        if self.jobs.finished(job, success, message):
            self._job_done(success, message)
        else:
            # Someone else (CLI, another window) changed the system.
            self.refresh_state()

    def _job_done(self, success: bool, message: str) -> None:
        self._set_busy()
        label = self.jobs.label
        if success:
            self.progress.finish(True, _("Done."))
            self.show_message(done_text(label), undo=not self._last_change_was_undo)
        else:
            self.progress.finish(False, _("The change failed; nothing was changed."))
            self.show_message(_("The change failed; your system was left as it was."), error=True)
            dialogs.show_error(self, _("The change could not be applied"), message)
        self.refresh_state()
        if self.stack.get_visible_child_name() == "history":
            self.refresh_history()

    def _set_busy(self) -> None:
        busy = self.jobs.busy
        for listbox in (self.search_list, self.browse_list, self.installed_list,
                        self.extensions_list, *self.ai_lists, *self.featured_lists,
                        *self.category_lists):
            for row in listbox.get_children():
                if isinstance(row, (PackageRow, ExtensionRow)):
                    row.set_busy(busy)
        for row in self.history_list.get_children():
            if isinstance(row, HistoryRow):
                row.set_busy(busy)
        self.history_undo.set_sensitive(not busy)
        self.updates_upgrade.set_sensitive(not busy and bool(self._upgrade_info.get("available")))

    def _on_request_error(self, error: TulsiError) -> None:
        if error.kind == "NotAuthorized":
            self.show_message(_("You are not allowed to change the system."), error=True)
        else:
            dialogs.show_error(self, _("The change could not be made"), error.message)

    # --------------------------------------------------------------- infobar

    def show_message(self, text: str, *, error: bool = False, undo: bool = False) -> None:
        self.info_label.set_text(text)
        self.infobar.set_message_type(Gtk.MessageType.ERROR if error else Gtk.MessageType.INFO)
        self.undo_button.set_visible(undo)
        self.infobar.set_revealed(True)

    def _on_infobar_response(self, infobar: Gtk.InfoBar, response: int) -> None:
        infobar.set_revealed(False)
        if response == 1:
            # Leave the InfoBar's signal handler before opening a dialog.
            def undo() -> bool:
                self.request_undo()
                return GLib.SOURCE_REMOVE

            GLib.idle_add(undo)

