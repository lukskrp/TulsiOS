"""tulsi-adopt on SonicDE (ADR 0066): the same command as Ocimum's, its window Qt.

The command line and what it understands are tulsi_software.adopt, shared with the
GTK version; this gives it tulsid and the Software Center over jeepney, and the
window (wizard.py). The shims (`apt install …` in a terminal) come through here
too, so Qt is loaded only when the window opens.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

from tulsi_software import adopt as core

SOFTWARE_CENTER = ("org.tulsi.SoftwareCenter", "/org/tulsi/SoftwareCenter", ["ocimum-software-center"])
ASSISTANT = ("org.tulsi.Assistant", "/org/tulsi/Assistant", ["ocimum-assistant"])


def lookup(hint: dict, limit: int = 5) -> list[dict] | None:
    """tulsid's `Match`, synchronously (for terminals); None if it cannot be asked."""
    try:
        from jeepney import DBusAddress, MessageType, new_method_call
        from jeepney.io.blocking import open_dbus_connection
        from jeepney.low_level import MessageFlag

        bus = "SESSION" if os.environ.get("TULSI_BUS") == "session" else "SYSTEM"
        address = DBusAddress("/org/tulsi/Manager1", bus_name="org.tulsi.Manager1",
                              interface="org.tulsi.Manager1")
        message = new_method_call(address, "Match", "su", (json.dumps(hint), limit))
        # Like Gio's NO_AUTO_START: a stopped tulsid isn't started for a terminal's hint.
        message.header.flags |= MessageFlag.no_auto_start
        with open_dbus_connection(bus=bus) as conn:
            reply = conn.send_and_get_reply(message, timeout=5)
        if reply.header.message_type == MessageType.error:
            return None
        return json.loads(reply.body[0])
    except Exception:  # noqa: BLE001 - no bus, no tulsid: just no matches
        return None


def _session_call(conn, bus_name: str, path: str, interface: str, method: str, signature: str, body: tuple):
    from jeepney import DBusAddress, new_method_call

    address = DBusAddress(path, bus_name=bus_name, interface=interface)
    return conn.send_and_get_reply(new_method_call(address, method, signature, body), timeout=10)


def activate(app: tuple[str, str, list[str]], action: str, arg: str) -> bool:
    """Activates one of an application's org.gtk.Actions (the Software Center's, the
    Assistant's), starting it first if it isn't running. False if it never answered."""
    from jeepney import MessageType
    from jeepney.io.blocking import open_dbus_connection

    bus_name, path, launch = app
    try:
        with open_dbus_connection(bus="SESSION") as conn:
            def running() -> bool:
                reply = _session_call(conn, "org.freedesktop.DBus", "/org/freedesktop/DBus",
                                      "org.freedesktop.DBus", "NameHasOwner", "s", (bus_name,))
                return bool(reply.body and reply.body[0])

            if not running():
                subprocess.Popen(launch, start_new_session=True, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                for _unused in range(100):
                    if running():
                        break
                    time.sleep(0.2)
            reply = _session_call(conn, bus_name, path, "org.gtk.Actions", "Activate", "sava{sv}",
                                  (action, [("s", arg)], {}))
            return reply.header.message_type != MessageType.error
    except Exception as e:  # noqa: BLE001 - no session bus
        print(f"tulsi-adopt: cannot reach {bus_name}: {e}", file=sys.stderr, flush=True)
        return False


def software_center(action: str, arg: str) -> None:
    activate(SOFTWARE_CENTER, action, arg)


def run_gui(req: core.Request) -> int:
    from .wizard import run

    return run(req)


def main(argv: list[str] | None = None) -> int:
    # Looked up when called, so they can be replaced (the tests do).
    return core.run(argv, lookup=lambda hint: lookup(hint),
                    software_center=lambda action, arg: software_center(action, arg),
                    run_gui=lambda req: run_gui(req))


if __name__ == "__main__":
    sys.exit(main())
