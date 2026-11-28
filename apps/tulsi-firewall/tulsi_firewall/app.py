"""Firewall (ADR 0048): the window."""

from __future__ import annotations

import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, Gtk  # noqa: E402

APP_ID = "org.tulsi.Firewall"


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window = None

    def do_activate(self):
        from .window import Window

        if self.window is None:
            self.window = Window(self)
        self.window.show_all()
        self.window.present()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--watch-networks" in argv:
        # At login: ask about each network nobody has classified yet (prompt.py).
        from .prompt import watch

        return watch()
    return App().run([sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
