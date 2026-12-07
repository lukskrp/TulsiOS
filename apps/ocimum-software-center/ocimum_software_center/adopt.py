"""tulsi-adopt: when someone installs software the imperative way, show the TulsiOS way.

The command line and everything toolkit-free are tulsi_software.adopt, shared with
SonicDE's Qt wizard (ADR 0066); this is Ocimum's GTK front end: tulsid and the
Software Center over Gio, and the window in wizard.py.
"""

from __future__ import annotations

import json
import os
import subprocess
import time

from tulsi_software import adopt as _core
from tulsi_software.adopt import *  # noqa: F401,F403 - this module's names, as before
from tulsi_software.adopt import _go_name, _strip_version, _words  # noqa: F401

def lookup(hint: dict, limit: int = 5) -> list[dict] | None:
    """tulsid's `Match`, synchronously (for terminals); None if it cannot be asked."""
    try:
        from gi.repository import Gio, GLib

        session = os.environ.get("TULSI_BUS") == "session"
        bus = Gio.bus_get_sync(Gio.BusType.SESSION if session else Gio.BusType.SYSTEM, None)
        reply = bus.call_sync("org.tulsi.Manager1", "/org/tulsi/Manager1",
                              "org.tulsi.Manager1", "Match",
                              GLib.Variant("(su)", (json.dumps(hint), limit)),
                              GLib.VariantType.new("(s)"), Gio.DBusCallFlags.NO_AUTO_START,
                              5000, None)
        return json.loads(reply.unpack()[0])
    except Exception:  # noqa: BLE001 - no bus, no tulsid, no gi: just no matches
        return None


def _activate(bus_name: str, path: str, launch: list[str], action: str, arg: str) -> None:
    """Activates a Gtk.Application action, starting the application if needed."""
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def running() -> bool:
        reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                              "org.freedesktop.DBus", "NameHasOwner",
                              GLib.Variant("(s)", (bus_name,)), None,
                              Gio.DBusCallFlags.NONE, 2000, None)
        return reply.unpack()[0]

    if not running():
        subprocess.Popen(launch, start_new_session=True, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        for _unused in range(100):
            if running():
                break
            time.sleep(0.2)
    group = Gio.DBusActionGroup.get(bus, bus_name, path)
    group.activate_action(action, GLib.Variant("s", arg))
    # activate_action only queues the call; tulsi-adopt exits right after, so send it now.
    bus.flush_sync(None)


def _software_center(action: str, arg: str) -> None:
    _activate("org.tulsi.SoftwareCenter", "/org/tulsi/SoftwareCenter",
              ["ocimum-software-center"], action, arg)


def run_gui(req: Request) -> int:
    """The step-by-step window (wizard.py)."""
    from .wizard import Wizard

    return Wizard(req).run()


def main(argv: list[str] | None = None) -> int:
    # Looked up when called, so they can be replaced (the tests do).
    return _core.run(argv, lookup=lambda hint: lookup(hint),
                     software_center=lambda action, arg: _software_center(action, arg),
                     run_gui=lambda req: run_gui(req))


if __name__ == "__main__":
    import sys

    sys.exit(main())
