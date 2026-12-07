"""The Firewall window (ADR 0048): On/Off, each network's profile (Home or Public),
what is allowed, and Advanced… (firewall-config).

Rules and On/Off are saved at once through `tulsi config` (History, undo); a
network's profile is changed right away through NetworkManager.
"""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import cli, config, known, system  # noqa: E402
from tulsi_i18n import _  # noqa: E402

PROFILE_TEXT = {
    "home": _("Home: devices on this network can use LocalSend, your printers and the apps you allow."),
    "public": _("Public: nothing on this network can reach this computer."),
    "unset": _("Not chosen yet, so it is public: nothing on this network can reach this computer."),
}


def _label(markup: str, dim: bool = False, wrap: bool = True) -> Gtk.Label:
    label = Gtk.Label(xalign=0, wrap=wrap, max_width_chars=72)
    label.set_markup(markup)
    if dim:
        label.get_style_context().add_class("dim-label")
    return label


def _esc(text: str) -> str:
    return GLib.markup_escape_text(text)


def _where(profiles: tuple[str, ...]) -> str:
    if set(profiles) == {"home", "public"}:
        return _("all networks")
    return _("home networks") if profiles == ("home",) else _("public networks")


class Window(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title=_("Firewall"), default_width=640, default_height=600)
        self.set_icon_name("security-high")
        header = Gtk.HeaderBar(show_close_button=True, title=_("Firewall"))
        advanced = Gtk.Button(label=_("Advanced…"), tooltip_text=_("firewall-config: zones, services and rules"))
        advanced.connect("clicked", lambda _b: system.open_advanced())
        header.pack_end(advanced)
        self.set_titlebar(header)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(outer)
        self.bar = Gtk.InfoBar(show_close_button=True, no_show_all=True)
        self.bar_label = _label("")
        self.bar.get_content_area().add(self.bar_label)
        self.bar.connect("response", lambda b, _r: b.hide())
        outer.pack_start(self.bar, False, False, 0)

        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin=18)
        scroll.add(self.list)
        outer.pack_start(scroll, True, True, 0)

        status = Gtk.Box(spacing=8, margin=12)
        self.spinner = Gtk.Spinner()
        self.status = _label("", dim=True)
        status.pack_start(self.spinner, False, False, 0)
        status.pack_start(self.status, True, True, 0)
        outer.pack_start(Gtk.Separator(), False, False, 0)
        outer.pack_start(status, False, False, 0)

        self.settings = config.Settings()
        self.load()

    # ------------------------------------------------------------ loading

    def load(self) -> None:
        for child in self.list.get_children():
            self.list.remove(child)
        try:
            self.settings = system.current_settings()
        except RuntimeError as e:
            self._message(_("Can't read the system's settings: {error}").format(error=e), Gtk.MessageType.ERROR)
        self.list.pack_start(self._switch_section(), False, False, 0)
        if self.settings.active:
            self.list.pack_start(self._networks_section(), False, False, 0)
            self.list.pack_start(self._allowed_section(), False, False, 0)
        self.list.show_all()

    def _switch_section(self) -> Gtk.Widget:
        row = Gtk.Box(spacing=12)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        # Translators: keep the <b> tags
        text.pack_start(_label(_("<b>Firewall</b>")), False, False, 0)
        text.pack_start(_label(
            _("On: other computers can only reach the apps you allow.") if self.settings.active
            else _("Off: anything on your networks can reach every app that listens."), dim=True), False, False, 0)
        row.pack_start(text, True, True, 0)
        switch = Gtk.Switch(active=self.settings.active, valign=Gtk.Align.CENTER)
        switch.connect("state-set", self._switch_set)
        row.pack_end(switch, False, False, 0)
        return row

    def _networks_section(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        # Translators: keep the <b> tags
        box.pack_start(_label(_("<b>Your networks</b>")), False, False, 0)
        nets = system.networks()
        if not nets:
            box.pack_start(_label(_("Not connected to a network."), dim=True), False, False, 0)
        for net in nets:
            row = Gtk.Box(spacing=12)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            text.pack_start(_label(_esc(net.name)), False, False, 0)
            text.pack_start(_label(_esc(PROFILE_TEXT[net.profile]), dim=True), False, False, 0)
            row.pack_start(text, True, True, 0)
            combo = Gtk.ComboBoxText(valign=Gtk.Align.CENTER)
            if net.profile == "unset":
                combo.append("unset", _("Not chosen"))
            combo.append("home", _("Home"))
            combo.append("public", _("Public"))
            combo.set_active_id(net.profile)
            combo.connect("changed", self._profile_changed, net)
            row.pack_end(combo, False, False, 0)
            box.pack_start(row, False, False, 0)
        box.pack_start(_label(_("Mark a café's, hotel's or other shared Wi-Fi as Public."), dim=True), False, False, 0)
        return box

    def _allowed_section(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        # Translators: keep the <b> tags
        box.pack_start(_label(_("<b>Allowed</b>")), False, False, 0)
        for rule in self.settings.rules:
            row = Gtk.Box(spacing=12)
            # Translators: keep the <span> tags
            row.pack_start(_label(_("{name}  <span alpha='60%'>{what}, {where}</span>").format(
                name=_esc(rule.name), what=_esc(rule.what), where=_where(rule.profiles))), True, True, 0)
            remove = Gtk.Button.new_from_icon_name("list-remove-symbolic", Gtk.IconSize.BUTTON)
            remove.set_tooltip_text(_("Stop allowing {name}").format(name=rule.name))
            remove.connect("clicked", lambda _b, r=rule: self._save(config.remove(self.settings, r.what)))
            row.pack_end(remove, False, False, 0)
            box.pack_start(row, False, False, 0)
        for port, reason in system.opened_by_tulsios(self.settings):
            # Translators: keep the <span> tags
            box.pack_start(_label(_("{reason}  <span alpha='60%'>{port}, home networks, "
                                    "opened by TulsiOS</span>").format(
                reason=_esc(reason), port=_esc(port)), dim=True), False, False, 0)
        buttons = Gtk.Box(spacing=8)
        app = Gtk.Button(label=_("Allow an App…"))
        app.connect("clicked", lambda _b: self._allow_app())
        port = Gtk.Button(label=_("Allow a Port…"))
        port.connect("clicked", lambda _b: self._allow_port())
        buttons.pack_start(app, False, False, 0)
        buttons.pack_start(port, False, False, 0)
        box.pack_start(buttons, False, False, 0)
        return box

    # ------------------------------------------------------------ changes

    def _switch_set(self, switch: Gtk.Switch, state: bool) -> bool:
        if not state:
            dialog = Gtk.MessageDialog(transient_for=self, message_type=Gtk.MessageType.WARNING,
                                       buttons=Gtk.ButtonsType.NONE, text=_("Turn the firewall off?"))
            dialog.format_secondary_text(
                _("Anything on the networks you join could then reach every app on this computer "
                  "that listens for connections. You can turn it back on here, or undo it in History."))
            dialog.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
            off = dialog.add_button(_("Turn Off"), Gtk.ResponseType.ACCEPT)
            off.get_style_context().add_class("destructive-action")
            response = dialog.run()
            dialog.destroy()
            if response != Gtk.ResponseType.ACCEPT:
                switch.set_active(True)
                return True
        self._save(config.Settings(active=state, rules=self.settings.rules))
        return False

    def _profile_changed(self, combo: Gtk.ComboBoxText, net: system.Network) -> None:
        profile = combo.get_active_id()
        if profile == net.profile or profile not in config.PROFILES:
            return
        self._work(lambda: system.set_profile(net.uuid, profile),
                   _("Marking {name} as {profile}…").format(name=net.name, profile=profile))

    def _allow_app(self) -> None:
        dialog = Gtk.Dialog(title=_("Allow an App"), transient_for=self, modal=True)
        dialog.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        allow = dialog.add_button(_("Allow"), Gtk.ResponseType.ACCEPT)
        allow.get_style_context().add_class("suggested-action")
        area = dialog.get_content_area()
        area.set_spacing(8)
        area.set_border_width(12)
        combo = Gtk.ComboBoxText()
        for app in known.KNOWN_APPS:
            combo.append(app.service, _("{name}: {blurb}").format(name=app.name, blurb=app.blurb))
        combo.set_active(0)
        everywhere = Gtk.CheckButton(label=_("Also on public networks"))
        area.pack_start(_label(_("Which app should other devices be able to reach?")), False, False, 0)
        area.pack_start(combo, False, False, 0)
        area.pack_start(everywhere, False, False, 0)
        dialog.show_all()
        response = dialog.run()
        service, both = combo.get_active_id(), everywhere.get_active()
        dialog.destroy()
        if response == Gtk.ResponseType.ACCEPT and service:
            app = known.by_service(service)
            rule = config.Rule(name=app.name, service=service,
                               profiles=("home", "public") if both else ("home",))
            self._save(config.add(self.settings, rule))

    def _allow_port(self) -> None:
        dialog = Gtk.Dialog(title=_("Allow a Port"), transient_for=self, modal=True)
        dialog.add_button(_("Cancel"), Gtk.ResponseType.CANCEL)
        allow = dialog.add_button(_("Allow"), Gtk.ResponseType.ACCEPT)
        allow.get_style_context().add_class("suggested-action")
        area = dialog.get_content_area()
        area.set_spacing(8)
        area.set_border_width(12)
        name = Gtk.Entry(placeholder_text=_("What it is for, e.g. “Game server”"))
        port = Gtk.Entry(placeholder_text=_("Port, e.g. 8080 or 27015/udp"))
        everywhere = Gtk.CheckButton(label=_("Also on public networks"))
        for w in (name, port, everywhere):
            area.pack_start(w, False, False, 0)
        dialog.show_all()
        while True:
            response = dialog.run()
            if response != Gtk.ResponseType.ACCEPT:
                break
            try:
                number, protocol = cli.parse_port(port.get_text())
            except Exception as e:  # argparse.ArgumentTypeError
                port.get_style_context().add_class("error")
                port.set_tooltip_text(str(e))
                continue
            rule = config.Rule(name=name.get_text().strip() or f"Port {number}", port=number,
                               protocol=protocol,
                               profiles=("home", "public") if everywhere.get_active() else ("home",))
            dialog.destroy()
            self._save(config.add(self.settings, rule))
            return
        dialog.destroy()

    def _save(self, new: config.Settings) -> None:
        self._work(lambda: system.apply(new), _("Saving… (this can take a minute)"))

    def _work(self, job, text: str) -> None:
        self.spinner.start()
        self.status.set_text(text)
        self.list.set_sensitive(False)

        def done(ok: bool, out: str) -> bool:
            self.spinner.stop()
            self.status.set_text("")
            self.list.set_sensitive(True)
            if not ok:
                last = out.strip().splitlines()[-1] if out.strip() else _("unknown error")
                self._message(_("That didn't work: {error}").format(error=last), Gtk.MessageType.ERROR)
            self.load()
            return GLib.SOURCE_REMOVE

        def run() -> None:
            ok, out = job()
            GLib.idle_add(done, ok, out)

        threading.Thread(target=run, daemon=True).start()

    def _message(self, text: str, kind: Gtk.MessageType) -> None:
        self.bar.set_message_type(kind)
        self.bar_label.set_text(text)
        self.bar.show()
        self.bar_label.show()
