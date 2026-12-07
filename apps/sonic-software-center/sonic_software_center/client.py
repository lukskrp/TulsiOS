"""Asynchronous client for tulsid (D-Bus org.tulsi.Manager1), for the Qt Software Center.

The same calls, replies and errors as ocimum_software_center.client (Gio), over
jeepney: D-Bus with explicit signatures ("su", "uusb", …), which tulsid needs. Each
call runs in a worker thread; on_ok/on_error and the progress/finished signals
arrive on the main thread.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any, Callable

from jeepney import DBusAddress, MatchRule, MessageType, new_method_call
from jeepney.bus_messages import message_bus
from jeepney.low_level import HeaderFields, MessageFlag
from jeepney.io.threading import DBusRouter, open_dbus_connection
from PySide6.QtCore import QObject, Signal
from tulsi_i18n import _

from .mainthread import MainThread

BUS_NAME = "org.tulsi.Manager1"
OBJECT_PATH = "/org/tulsi/Manager1"
INTERFACE = "org.tulsi.Manager1"

# Apply/Undo may wait for the person at a polkit password prompt.
NO_TIMEOUT = None
DEFAULT_TIMEOUT = 30.0
# CheckUpgrade downloads the release branch's newest source.
CHECK_TIMEOUT = 300.0

UNAVAILABLE = ("org.freedesktop.DBus.Error.ServiceUnknown", "org.freedesktop.DBus.Error.NameHasNoOwner")


class TulsiError(Exception):
    """An error reported by tulsid (or by D-Bus on its behalf)."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message

    @classmethod
    def from_dbus(cls, name: str, message: str) -> "TulsiError":
        if name in UNAVAILABLE:
            return cls("Unavailable", _("The TulsiOS system service (tulsid) is not running."))
        kind = name.rsplit(".", 1)[-1] if name.startswith("org.tulsi.Error.") else "Error"
        return cls(kind, message)


OnOk = Callable[[Any], None]
OnError = Callable[[TulsiError], None]


def bus_kind() -> str:
    return "SESSION" if os.environ.get("TULSI_BUS") == "session" else "SYSTEM"


class Client(QObject):
    """Wraps the tulsid D-Bus API; re-emits its signals as Qt signals."""

    progress = Signal("qulonglong", str)
    finished = Signal("qulonglong", bool, str)

    def __init__(self, bus: str | None = None, main: MainThread | None = None):
        super().__init__()
        self._main = main or MainThread()
        self._address = DBusAddress(OBJECT_PATH, bus_name=BUS_NAME, interface=INTERFACE)
        # A router over one connection, kept for the app's life (open_dbus_router is
        # a context manager in jeepney 0.9).
        self._connection = open_dbus_connection(bus=bus or bus_kind())
        self._router = DBusRouter(self._connection)
        rule = MatchRule(type="signal", interface=INTERFACE, path=OBJECT_PATH)
        self._router.send_and_get_reply(message_bus.AddMatch(rule), timeout=DEFAULT_TIMEOUT)
        self._signals = self._router.filter(rule, bufsize=0)
        threading.Thread(target=self._listen, daemon=True).start()

    def close(self) -> None:
        self._router.close()
        self._connection.close()

    def _listen(self) -> None:
        queue = self._signals.queue
        while True:
            msg = queue.get()
            member = msg.header.fields.get(HeaderFields.member)
            if member == "Progress":
                job, line = msg.body
                self._main.post(lambda job=job, line=line: self.progress.emit(job, line))
            elif member == "Finished":
                job, success, message = msg.body
                self._main.post(lambda job=job, s=success, m=message: self.finished.emit(job, bool(s), m))

    def _call(self, method: str, signature: str | None, body: tuple, on_ok: OnOk, on_error: OnError,
              *, timeout: float | None = DEFAULT_TIMEOUT, decode_json: bool = False) -> None:
        msg = new_method_call(self._address, method, signature, body)
        # As the GTK client: polkit may ask for a password; tulsid isn't D-Bus activated.
        msg.header.flags |= MessageFlag.allow_interactive_authorization | MessageFlag.no_auto_start

        def work() -> None:
            try:
                reply = self._router.send_and_get_reply(msg, timeout=timeout)
            except Exception as e:  # noqa: BLE001 - the connection or a timeout
                text = _("No reply from tulsid: {error}").format(error=e)
                self._main.post(lambda: on_error(TulsiError("Error", text)))
                return
            if reply.header.message_type == MessageType.error:
                name = reply.header.fields.get(HeaderFields.error_name, "")
                text = reply.body[0] if reply.body and isinstance(reply.body[0], str) else name
                self._main.post(lambda: on_error(TulsiError.from_dbus(name, text)))
                return
            value = reply.body[0] if reply.body else None
            if decode_json:
                try:
                    value = json.loads(value)
                except (TypeError, ValueError) as e:
                    text = _("Unexpected reply from tulsid: {error}").format(error=e)
                    self._main.post(lambda: on_error(TulsiError("Error", text)))
                    return
            self._main.post(lambda: on_ok(value))

        threading.Thread(target=work, daemon=True).start()

    def get_state(self, on_ok: OnOk, on_error: OnError) -> None:
        self._call("GetState", None, (), on_ok, on_error, decode_json=True)

    def search(self, query: str, limit: int, on_ok: OnOk, on_error: OnError) -> None:
        self._call("Search", "su", (query, limit), on_ok, on_error, decode_json=True)

    def browse(self, offset: int, limit: int, start: str, top_level: bool,
               on_ok: OnOk, on_error: OnError) -> None:
        """A page of every package A–Z (ADR 0051): {total, offset, packages}."""
        self._call("Browse", "uusb", (offset, limit, start, top_level), on_ok, on_error,
                   decode_json=True)

    def match(self, hint: dict, limit: int, on_ok: OnOk, on_error: OnError) -> None:
        self._call("Match", "su", (json.dumps(hint), limit), on_ok, on_error, decode_json=True)

    def package_info(self, attr: str, on_ok: OnOk, on_error: OnError) -> None:
        self._call("PackageInfo", "s", (attr,), on_ok, on_error, decode_json=True)

    def plan(self, ops: list[dict], on_ok: OnOk, on_error: OnError) -> None:
        self._call("Plan", "s", (json.dumps(ops),), on_ok, on_error, decode_json=True)

    def apply(self, ops: list[dict], on_ok: OnOk, on_error: OnError) -> None:
        """on_ok receives the job id (0 = nothing to change)."""
        self._call("Apply", "s", (json.dumps(ops),), on_ok, on_error, timeout=NO_TIMEOUT)

    def undo(self, on_ok: OnOk, on_error: OnError) -> None:
        self._call("Undo", None, (), on_ok, on_error, timeout=NO_TIMEOUT)

    def undo_change(self, commit: str, on_ok: OnOk, on_error: OnError) -> None:
        self._call("UndoChange", "s", (commit,), on_ok, on_error, timeout=NO_TIMEOUT)

    def plan_undo(self, commit: str, on_ok: OnOk, on_error: OnError) -> None:
        self._call("PlanUndo", "s", (commit,), on_ok, on_error, decode_json=True)

    def history(self, limit: int, on_ok: OnOk, on_error: OnError) -> None:
        self._call("History", "u", (limit,), on_ok, on_error, decode_json=True)

    def check_upgrade(self, on_ok: OnOk, on_error: OnError) -> None:
        self._call("CheckUpgrade", None, (), on_ok, on_error, timeout=CHECK_TIMEOUT, decode_json=True)

    def upgrade(self, on_ok: OnOk, on_error: OnError) -> None:
        self._call("Upgrade", None, (), on_ok, on_error, timeout=NO_TIMEOUT)
