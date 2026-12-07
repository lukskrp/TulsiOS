"""Windows Box's window: turning it on, the setup wizard, install progress, and
the programs page."""

from __future__ import annotations

import datetime
import os
import subprocess
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import cli, config, container, editions, enable, folders_ui, launchers  # noqa: E402
from tulsi_i18n import _  # noqa: E402

TITLE = "Windows Box"
INTRO = _(
    "Some Windows programs don't work with Bottles: ones that need Microsoft Office's "
    "add-ins, some tax, banking and design programs, or device tools. Windows Box runs "
    "a real Windows in a virtual machine on this computer, and its programs open as "
    "ordinary windows on your desktop."
)
LIMITS = _(
    "Not for games: there's no graphics acceleration, and games with anti-cheat refuse "
    "to run in a virtual machine. Windows programs in the box can read and change the "
    "folders you share with Windows while they run."
)


def run_bg(work, done) -> None:
    """WORK in a thread; DONE(result) back on the GTK thread."""
    def go():
        result = work()
        GLib.idle_add(lambda: (done(result), False)[1])
    threading.Thread(target=go, daemon=True).start()


class Window(Gtk.Window):
    def __init__(self, open_after: str | None = None):
        super().__init__(title=TITLE)
        self.open_after = open_after
        self.set_default_size(640, 560)
        self.set_icon_name("computer")
        self.connect("destroy", Gtk.main_quit)
        self.outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=18)
        self.add(self.outer)
        self.poll_id = 0
        self.refreshing = False
        self.show_page()

    # Pages ---------------------------------------------------------------------

    def clear(self) -> None:
        if self.poll_id:
            GLib.source_remove(self.poll_id)
            self.poll_id = 0
        for child in self.outer.get_children():
            self.outer.remove(child)

    def heading(self, text: str) -> Gtk.Label:
        label = Gtk.Label(xalign=0)
        label.set_markup("<span size='x-large' weight='bold'>{}</span>".format(GLib.markup_escape_text(text)))
        return label

    def text(self, text: str, dim: bool = False) -> Gtk.Label:
        label = Gtk.Label(label=text, xalign=0, wrap=True)
        label.set_line_wrap(True)
        label.set_max_width_chars(70)
        if dim:
            label.get_style_context().add_class("dim-label")
        return label

    def show_page(self) -> None:
        st = cli.state()
        self.clear()
        if st == "off":
            self.page_off()
        elif st == "new":
            self.page_setup()
        elif st in ("installing", "stopped-installing", "starting"):
            self.page_progress(st)
        else:
            self.page_main(st)
        self.show_all()

    def checks_box(self) -> tuple[Gtk.Box, bool]:
        found = editions.checks(editions.kvm_usable(), editions.total_ram_gb(),
                                editions.free_gb(config.home()))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for c in found:
            icon = "emblem-ok-symbolic" if c.ok else ("dialog-error-symbolic" if c.blocking
                                                      else "dialog-warning-symbolic")
            row = Gtk.Box(spacing=8)
            row.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.MENU), False, False, 0)
            row.pack_start(self.text(_("{title}: {detail}").format(title=c.title, detail=c.detail)), True, True, 0)
            box.pack_start(row, False, False, 0)
        return box, editions.ready(found)

    def page_off(self) -> None:
        self.outer.pack_start(self.heading(TITLE), False, False, 0)
        self.outer.pack_start(self.text(INTRO), False, False, 0)
        self.outer.pack_start(self.text(LIMITS, dim=True), False, False, 0)
        checks, ok = self.checks_box()
        self.outer.pack_start(checks, False, False, 0)
        self.outer.pack_start(self.text(_(
            "Turning Windows Box on adds Podman and FreeRDP to TulsiOS (about 300 MB). It "
            "asks for an administrator's password, and History can undo it."), dim=True), False, False, 0)
        self.status = self.text("")
        self.outer.pack_start(self.status, False, False, 0)
        button = Gtk.Button.new_with_mnemonic(_("_Turn On Windows Box…"))
        button.get_style_context().add_class("suggested-action")
        button.set_sensitive(ok)
        button.set_halign(Gtk.Align.END)
        button.connect("clicked", self.on_turn_on)
        self.outer.pack_end(button, False, False, 0)

    def on_turn_on(self, button: Gtk.Button) -> None:
        button.set_sensitive(False)
        self.status.set_text(_("Turning on Windows Box… (this takes a few minutes)"))

        def done(result):
            ok, out = result
            if ok and config.system() is not None:
                self.show_page()
            else:
                self.status.set_text(out or _("Windows Box wasn't turned on."))
                button.set_sensitive(True)
        run_bg(enable.turn_on, done)

    def page_setup(self) -> None:
        # A long page: its sections scroll, the Install button stays in view.
        page = self.outer
        scrolled = Gtk.ScrolledWindow(vexpand=True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        scrolled.add(body)
        page.pack_start(scrolled, True, True, 0)
        self.outer = body
        try:
            self._setup_sections()
        finally:
            self.outer = page
        page.pack_end(self.install, False, False, 0)

    def _setup_sections(self) -> None:
        self.outer.pack_start(self.heading(_("Set up Windows")), False, False, 0)
        checks, ok = self.checks_box()
        self.outer.pack_start(checks, False, False, 0)

        self.outer.pack_start(self.text(_("Which Windows?")), False, False, 0)
        group = None
        self.edition_buttons = {}
        for e in editions.EDITIONS:
            b = Gtk.RadioButton.new_with_label_from_widget(
                group, _("{name} (download: {size:.1f} GB). {note}").format(
                    name=e.name, size=e.download_gb, note=e.note))
            group = group or b
            self.edition_buttons[e.key] = b
            self.outer.pack_start(b, False, False, 0)
        own = Gtk.Box(spacing=8)
        self.iso_button = Gtk.RadioButton.new_with_label_from_widget(group, _("My own Windows ISO:"))
        self.iso_chooser = Gtk.FileChooserButton(title=_("Choose a Windows ISO"))
        flt = Gtk.FileFilter()
        flt.add_pattern("*.iso")
        flt.add_pattern("*.ISO")
        self.iso_chooser.set_filter(flt)
        self.iso_chooser.connect("file-set", lambda _c: self.iso_button.set_active(True))
        own.pack_start(self.iso_button, False, False, 0)
        own.pack_start(self.iso_chooser, True, True, 0)
        self.outer.pack_start(own, False, False, 0)

        ram, cores = editions.default_resources(editions.total_ram_gb())
        res = Gtk.Grid(column_spacing=8, row_spacing=4)
        self.ram = Gtk.SpinButton.new_with_range(4, 64, 1)
        self.ram.set_value(ram)
        self.cores = Gtk.SpinButton.new_with_range(2, max(2, os.cpu_count() or 2), 1)
        self.cores.set_value(cores)
        self.disk = Gtk.SpinButton.new_with_range(64, 1024, 16)
        self.disk.set_value(64)
        for i, (label, spin, unit) in enumerate([(_("Memory for Windows"), self.ram, "GB"),
                                                 (_("Processor cores"), self.cores, ""),
                                                 (_("Windows' disk (grows as it fills)"), self.disk, "GB")]):
            res.attach(Gtk.Label(label=label, xalign=0), 0, i, 1, 1)
            res.attach(spin, 1, i, 1, 1)
            res.attach(Gtk.Label(label=unit, xalign=0), 2, i, 1, 1)
        self.outer.pack_start(res, False, False, 0)

        self.outer.pack_start(self.text(_("What Windows can see of this computer")), False, False, 0)
        defaults = config.Settings()
        self.folders = folders_ui.FolderChooser(defaults.share_home, defaults.shared_folders)
        self.outer.pack_start(self.folders, False, False, 0)

        frame = Gtk.Frame()
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=10)
        inner.pack_start(self.text(editions.NOTICE), False, False, 0)
        self.notice = Gtk.CheckButton.new_with_label(editions.NOTICE_CHECK)
        inner.pack_start(self.notice, False, False, 0)
        frame.add(inner)
        self.outer.pack_start(frame, False, False, 0)

        self.install = Gtk.Button.new_with_mnemonic(_("_Download and Install Windows"))
        self.install.get_style_context().add_class("suggested-action")
        self.install.set_halign(Gtk.Align.END)
        self.install.set_sensitive(False)
        self.notice.connect("toggled", lambda c: self.install.set_sensitive(c.get_active() and ok))
        self.install.connect("clicked", self.on_install)

    def on_install(self, _b) -> None:
        s = config.Settings()
        if self.iso_button.get_active():
            iso = self.iso_chooser.get_filename()
            if not iso:
                return
            s.edition, s.iso = editions.OWN_ISO, iso
        else:
            s.edition = next(k for k, b in self.edition_buttons.items() if b.get_active())
        s.ram_gb = self.ram.get_value_as_int()
        s.cores = self.cores.get_value_as_int()
        s.disk_gb = self.disk.get_value_as_int()
        s.share_home = self.folders.share_home()
        s.shared_folders = self.folders.folders()
        s.notice_accepted = datetime.date.today().isoformat()
        s.save()
        container.start()
        self.show_page()

    def page_progress(self, st: str) -> None:
        installing = st != "starting"
        self.outer.pack_start(self.heading(
            _("Installing Windows") if installing else _("Starting Windows")), False, False, 0)
        if installing:
            self.outer.pack_start(self.text(_(
                "Windows is downloaded from Microsoft and installed by itself. This takes "
                "about 20 to 40 minutes; you can close this window and keep working, and "
                "open Windows Box again later.")), False, False, 0)
        spinner = Gtk.Spinner()
        spinner.start()
        self.outer.pack_start(spinner, False, False, 0)
        self.progress = self.text("", dim=True)
        self.outer.pack_start(self.progress, False, False, 0)
        row = Gtk.Box(spacing=8)
        if st == "stopped-installing":
            resume = Gtk.Button.new_with_mnemonic(_("_Continue Installing"))
            resume.connect("clicked", lambda _b: (container.start(), self.show_page()))
            row.pack_end(resume, False, False, 0)
        viewer = Gtk.Button.new_with_mnemonic(_("_Watch the Installation"))
        viewer.connect("clicked", lambda _b: subprocess.Popen(
            ["xdg-open", f"http://127.0.0.1:{config.ports()[1]}/"]))
        row.pack_end(viewer, False, False, 0)
        self.outer.pack_end(row, False, False, 0)
        self.poll_id = GLib.timeout_add_seconds(3, self.poll)
        self.poll()

    def poll(self) -> bool:
        if cli.state() in ("ready", "stopped"):
            self.poll_id = 0
            self.after_ready()
            return False
        self.progress.set_text(container.last_log() or _("Starting…"))
        return True

    def after_ready(self) -> None:
        """Windows is installed: fill the menu, then open what we were asked to."""
        self.show_page()
        if not launchers.load(cli.apps_dir()) and not self.refreshing:
            self.on_refresh(None)
        if self.open_after:
            path, self.open_after = self.open_after, None
            run_bg(lambda: cli.open_file(path), lambda _r: None)

    def page_main(self, st: str) -> None:
        self.outer.pack_start(self.heading(TITLE), False, False, 0)
        self.outer.pack_start(self.text(
            _("Windows is running.") if st == "ready" else
            _("Windows is shut down; it starts by itself when you open one of its programs.")),
            False, False, 0)
        buttons = Gtk.Box(spacing=8)
        screen = Gtk.Button.new_with_mnemonic(_("Show the Windows _Screen"))
        screen.connect("clicked", lambda _b: subprocess.Popen(
            ["tulsi-windows-box", "--desktop"], start_new_session=True))
        buttons.pack_start(screen, False, False, 0)
        self.refresh_button = Gtk.Button.new_with_mnemonic(_("_Find Programs"))
        self.refresh_button.set_tooltip_text(_("Puts the programs in Windows' Start menu in TulsiOS's menu."))
        self.refresh_button.connect("clicked", self.on_refresh)
        buttons.pack_start(self.refresh_button, False, False, 0)
        shared = Gtk.Button.new_with_mnemonic(_("Shared _Folders…"))
        shared.set_tooltip_text(_("Choose what Windows can see of this computer."))
        shared.connect("clicked", self.on_shared_folders)
        buttons.pack_start(shared, False, False, 0)
        if st == "ready":
            stop = Gtk.Button.new_with_mnemonic(_("Shut _Down Windows"))
            stop.connect("clicked", lambda _b: run_bg(container.stop, lambda _r: self.show_page()))
            buttons.pack_end(stop, False, False, 0)
        self.outer.pack_start(buttons, False, False, 0)

        self.outer.pack_start(self.text(_(
            "Install programs inside Windows (Show the Windows Screen), or open a downloaded "
            ".exe from the file manager and choose Run in Windows Box. Then Find Programs."),
            dim=True), False, False, 0)
        self.apps_status = self.text("", dim=True)
        self.outer.pack_start(self.apps_status, False, False, 0)

        scrolled = Gtk.ScrolledWindow(vexpand=True)
        listbox = Gtk.ListBox()
        listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        in_menu = launchers.installed()
        found = launchers.load(cli.apps_dir())
        for app in found:
            row = Gtk.Box(spacing=8, margin=6)
            icon = cli.apps_dir() / app.icon if app.icon else None
            image = (Gtk.Image.new_from_file(str(icon)) if icon and icon.exists()
                     else Gtk.Image.new_from_icon_name("computer", Gtk.IconSize.DND))
            row.pack_start(image, False, False, 0)
            row.pack_start(Gtk.Label(label=app.name, xalign=0), True, True, 0)
            switch = Gtk.Switch(active=app.id in in_menu, valign=Gtk.Align.CENTER)
            switch.set_tooltip_text(_("Show in TulsiOS's menu"))
            switch.connect("notify::active", self.on_menu_switch, app)
            row.pack_start(switch, False, False, 0)
            listbox.add(row)
        if not found:
            listbox.add(self.text(_("No programs found yet."), dim=True))
        scrolled.add(listbox)
        self.outer.pack_start(scrolled, True, True, 0)

        remove = Gtk.Button.new_with_mnemonic(_("_Remove Windows Box…"))
        remove.get_style_context().add_class("destructive-action")
        remove.set_halign(Gtk.Align.START)
        remove.connect("clicked", self.on_remove)
        self.outer.pack_end(remove, False, False, 0)

    def on_shared_folders(self, _b) -> None:
        s = config.Settings.load()
        if s is None:
            return
        result = folders_ui.edit(self, s.share_home, s.shared_folders)
        if result is not None:
            s.share_home, s.shared_folders = result
            s.save()

    def on_menu_switch(self, switch: Gtk.Switch, _pspec, app: launchers.WinApp) -> None:
        if switch.get_active():
            launchers.add(app, cli.apps_dir())
        else:
            launchers.remove(app.id)

    def on_refresh(self, _b) -> None:
        self.refreshing = True
        if getattr(self, "refresh_button", None):
            self.refresh_button.set_sensitive(False)
        if getattr(self, "apps_status", None):
            self.apps_status.set_text(_("Looking at Windows' Start menu…"))

        def done(code):
            self.refreshing = False
            self.show_page()
            if code != 0 and getattr(self, "apps_status", None):
                self.apps_status.set_text(_("Couldn't read Windows' Start menu. Try again in a minute."))
        run_bg(cli.refresh_apps, done)

    def on_remove(self, _b) -> None:
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.NONE,
            text=_("Remove Windows Box?"),
            secondary_text=_("This deletes Windows, every program installed in it and "
                             "every file saved inside it. Files in your home folder stay."))
        dialog.add_button(_("_Cancel"), Gtk.ResponseType.CANCEL)
        button = dialog.add_button(_("_Remove"), Gtk.ResponseType.OK)
        button.get_style_context().add_class("destructive-action")
        answer = dialog.run()
        dialog.destroy()
        if answer != Gtk.ResponseType.OK:
            return

        def work():
            launchers.remove_all()
            container.remove(config.home())
        run_bg(work, lambda _r: self.show_page())


def main(open_after: str | None = None) -> int:
    Window(open_after).show_all()
    Gtk.main()
    return 0
