"""The Firewall prompt (ADR 0048): asks, the first time a network connects, whether
it is a home network you trust or a public one, as Windows does.

Started at login (`tulsi-firewall-app --watch-networks`, xdg autostart). Every few
seconds it looks at the active networks; one nobody has classified yet (no
NetworkManager zone, so firewalld treats it as public) gets a small window. The
answer is saved on the connection. Closing the window leaves the network public,
and it isn't asked about again (remembered in ~/.local/state/tulsi/firewall-asked);
the Firewall app can change it any time.
"""

from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import system  # noqa: E402
from tulsi_i18n import _  # noqa: E402

POLL_SECONDS = 5


def asked_file() -> Path:
    return system.state_dir() / "firewall-asked"


def load_asked() -> set[str]:
    try:
        return set(asked_file().read_text().split())
    except OSError:
        return set()


def remember(uuid: str) -> None:
    asked = load_asked() | {uuid}
    path = asked_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(sorted(asked)) + "\n")


def to_ask(networks: list[system.Network], asked: set[str]) -> list[system.Network]:
    """The unclassified networks not asked about yet."""
    return [n for n in networks if n.profile == "unset" and n.uuid not in asked]


class Prompt(Gtk.Window):
    def __init__(self, network: system.Network, done):
        super().__init__(title=_("Firewall"), resizable=False, window_position=Gtk.WindowPosition.CENTER)
        self.set_keep_above(True)
        self.set_icon_name("security-high")
        self.network, self.done = network, done
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=18)
        title = Gtk.Label(xalign=0, wrap=True, max_width_chars=52)
        # Translators: keep the <b> tags
        title.set_markup(_("<b>Do you trust “{name}”?</b>").format(name=GLib.markup_escape_text(network.name)))
        text = Gtk.Label(xalign=0, wrap=True, max_width_chars=52, label=_(
            "Home: devices on this network can find this computer and use LocalSend, "
            "printer sharing and the apps you allow. Choose it for your own home or work "
            "network.\n\nPublic: nothing on this network can reach this computer. Choose it "
            "for a café's, hotel's or other shared Wi-Fi. Until you choose, it is public."))
        box.pack_start(title, False, False, 0)
        box.pack_start(text, False, False, 0)
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        public = Gtk.Button(label=_("Public"))
        home = Gtk.Button(label=_("Home"))
        home.get_style_context().add_class("suggested-action")
        public.connect("clicked", lambda _b: self._choose("public"))
        home.connect("clicked", lambda _b: self._choose("home"))
        buttons.pack_start(public, False, False, 0)
        buttons.pack_start(home, False, False, 0)
        box.pack_start(buttons, False, False, 0)
        self.add(box)
        self.connect("delete-event", lambda *_: self._close())

    def _choose(self, profile: str) -> None:
        self.set_sensitive(False)

        def work() -> None:
            system.set_profile(self.network.uuid, profile)
            GLib.idle_add(self._close)

        threading.Thread(target=work, daemon=True).start()

    def _close(self) -> bool:
        remember(self.network.uuid)
        self.destroy()
        self.done(self.network.uuid)
        return False


class Watcher:
    def __init__(self):
        self.open: set[str] = set()

    def check(self) -> bool:
        if system.running():
            asked = load_asked() | self.open
            for network in to_ask(system.networks(), asked):
                self.open.add(network.uuid)
                Prompt(network, self.open.discard).show_all()
        return GLib.SOURCE_CONTINUE


def watch() -> int:
    watcher = Watcher()
    GLib.idle_add(lambda: watcher.check() and False)
    GLib.timeout_add_seconds(POLL_SECONDS, watcher.check)
    Gtk.main()
    return 0
