"""org.gtk.Actions on the session bus, as Gtk.Application exports it (ADR 0066).

The wizard, tulsi-try, the Nix Editor, Agent Activity, the Welcome app and the tests
call org.gtk.Actions.Activate(s action, av parameter, a{sv} platform_data) on
org.tulsi.SoftwareCenter at /org/tulsi/SoftwareCenter. The Qt Software Center answers
the same names with the same parameters:

    install(s) remove(s) service(s) add-extension(s) apply-ops(s) install-file(s)
    search(s) show-page(s) undo-change(s) undo history upgrade quit

Exported with QtDBus (incoming calls only); a second start hands its request to
the running instance with jeepney, which writes "sava{sv}" exactly.
"""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import ClassInfo, QObject, QTimer, Slot
from PySide6.QtDBus import (
    QDBusAbstractAdaptor,
    QDBusArgument,
    QDBusConnection,
    QDBusMessage,
    QDBusVariant,
)

from . import APP_ID

OBJECT_PATH = "/org/tulsi/SoftwareCenter"
INTERFACE = "org.gtk.Actions"
WITH_STRING = ("install", "remove", "service", "add-extension", "apply-ops", "install-file",
               "search", "show-page", "undo-change")
WITHOUT = ("undo", "history", "upgrade", "quit")
ACTIONS = WITH_STRING + WITHOUT

INTROSPECTION = """
  <interface name="org.gtk.Actions">
    <method name="Activate">
      <arg type="s" name="action_name" direction="in"/>
      <arg type="av" name="parameter" direction="in"/>
      <arg type="a{sv}" name="platform_data" direction="in"/>
    </method>
  </interface>
"""


def variants(arg: Any) -> list:
    """An incoming `av` as Python values. PySide6 hands it over as a QDBusArgument."""
    if not isinstance(arg, QDBusArgument):
        return [v.variant() if isinstance(v, QDBusVariant) else v for v in (arg or [])]
    out = []
    arg.beginArray()
    while not arg.atEnd():
        value = arg.asVariant()
        out.append(value.variant() if isinstance(value, QDBusVariant) else value)
    arg.endArray()
    return out


def parameter(name: str, params: list) -> str | None:
    """The one string parameter of `name`, None for the actions without; ValueError if wrong."""
    if name not in ACTIONS:
        raise ValueError(f"no action {name!r}")
    if name in WITHOUT:
        return None
    if len(params) != 1 or not isinstance(params[0], str):
        raise ValueError(f"{name} takes one string")
    return params[0]


@ClassInfo({"D-Bus Interface": INTERFACE, "D-Bus Introspection": INTROSPECTION})
class _Adaptor(QDBusAbstractAdaptor):
    def __init__(self, parent: QObject, handler: Callable[[str, str | None], None]):
        super().__init__(parent)
        self._handler = handler

    @Slot(QDBusMessage)
    def Activate(self, message: QDBusMessage) -> None:  # noqa: N802 - D-Bus name
        args = message.arguments()
        try:
            name = str(args[0])
            value = parameter(name, variants(args[1]) if len(args) > 1 else [])
        except (ValueError, IndexError) as e:
            QDBusConnection.sessionBus().send(message.createErrorReply(
                "org.freedesktop.DBus.Error.InvalidArgs", str(e)))
            return
        # Outside the D-Bus dispatch, so dialogs can open (as the GTK version does).
        QTimer.singleShot(0, lambda: self._handler(name, value))


class Actions(QObject):
    """Owns org.tulsi.SoftwareCenter and exports org.gtk.Actions while the app runs."""

    def __init__(self, handler: Callable[[str, str | None], None]):
        super().__init__()
        self._holder = QObject(self)
        self._adaptor = _Adaptor(self._holder, handler)

    def register(self) -> bool:
        """False if another Software Center already runs (it owns the name)."""
        bus = QDBusConnection.sessionBus()
        if not bus.isConnected() or not bus.registerService(APP_ID):
            return False
        return bus.registerObject(OBJECT_PATH, self._holder, QDBusConnection.ExportAdaptors)


def forward(action: str, value: str | None) -> bool:
    """Hands an action to the running Software Center; False if none answers."""
    from jeepney import DBusAddress, MessageType, new_method_call
    from jeepney.io.blocking import open_dbus_connection

    address = DBusAddress(OBJECT_PATH, bus_name=APP_ID, interface=INTERFACE)
    params = [] if value is None else [("s", value)]
    try:
        with open_dbus_connection(bus="SESSION") as conn:
            reply = conn.send_and_get_reply(
                new_method_call(address, "Activate", "sava{sv}", (action, params, {})), timeout=10)
    except Exception:  # noqa: BLE001 - no session bus or no answer
        return False
    return reply.header.message_type != MessageType.error
