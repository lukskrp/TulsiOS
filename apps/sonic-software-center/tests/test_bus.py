"""The client and the actions on a real (private) session bus: a fake tulsid answers
with jeepney, as tulsid answers; the Software Center's actions are called as the
wizard and gdbus call them ("sava{sv}")."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time

import pytest

pytestmark = pytest.mark.skipif(not shutil.which("dbus-daemon"), reason="needs dbus-daemon")


@pytest.fixture(scope="module")
def session_bus():
    config = os.environ.get("DBUS_CONFIG") or "/etc/dbus-1/session.conf"
    proc = subprocess.Popen(["dbus-daemon", f"--config-file={config}", "--print-address", "--nofork"],
                            stdout=subprocess.PIPE, text=True)
    address = proc.stdout.readline().strip()
    old = os.environ.get("DBUS_SESSION_BUS_ADDRESS")
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = address
    yield address
    proc.terminate()
    if old is None:
        os.environ.pop("DBUS_SESSION_BUS_ADDRESS", None)
    else:
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = old


def fake_tulsid(stop: threading.Event, seen: list) -> None:
    """org.tulsi.Manager1 with Search, Plan (refused) and Apply (job 7, then its signals)."""
    from jeepney import DBusAddress, MessageType, new_error, new_method_return, new_signal
    from jeepney.bus_messages import message_bus
    from jeepney.io.blocking import open_dbus_connection
    from jeepney.low_level import HeaderFields

    conn = open_dbus_connection(bus="SESSION")
    conn.send_and_get_reply(message_bus.RequestName("org.tulsi.Manager1"))
    emitter = DBusAddress("/org/tulsi/Manager1", interface="org.tulsi.Manager1")
    seen.append("ready")
    while not stop.is_set():
        try:
            msg = conn.receive(timeout=0.2)
        except TimeoutError:
            continue
        if msg.header.message_type != MessageType.method_call:
            continue
        member = msg.header.fields.get(HeaderFields.member)
        signature = msg.header.fields.get(HeaderFields.signature, "")
        seen.append((member, signature, msg.body))
        if member == "Search":
            conn.send(new_method_return(msg, "s", ('[{"attr": "cowsay"}]',)))
        elif member == "Plan":
            conn.send(new_error(msg, "org.tulsi.Error.NotAuthorized", "s", ("not allowed",)))
        elif member == "Apply":
            conn.send(new_method_return(msg, "t", (7,)))
            conn.send(new_signal(emitter, "Progress", "ts", (7, "building")))
            conn.send(new_signal(emitter, "Finished", "tbs", (7, True, "")))
        else:
            conn.send(new_error(msg, "org.freedesktop.DBus.Error.UnknownMethod", "s", ("?",)))
    conn.close()


def wait(qapp, condition, seconds=10.0):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.01)
    return condition()


def test_client_against_a_fake_tulsid(qapp, session_bus):
    from sonic_software_center.client import Client

    stop, seen = threading.Event(), []
    server = threading.Thread(target=fake_tulsid, args=(stop, seen), daemon=True)
    server.start()
    assert wait(qapp, lambda: "ready" in seen)
    client = Client(bus="SESSION")
    got = {}
    signals = []
    client.progress.connect(lambda job, line: signals.append(("progress", job, line)))
    client.finished.connect(lambda job, ok, msg: signals.append(("finished", job, ok)))
    try:
        client.search("cow", 200, lambda v: got.update(search=v), lambda e: got.update(search=e))
        client.plan([{"op": "addPackage", "name": "cowsay"}], lambda v: got.update(plan=v),
                    lambda e: got.update(plan=(e.kind, e.message)))
        assert wait(qapp, lambda: "search" in got and "plan" in got)
        assert got["search"] == [{"attr": "cowsay"}]
        assert got["plan"] == ("NotAuthorized", "not allowed")
        # tulsid's signatures, exactly: Search(su), not (si).
        assert ("Search", "su", ("cow", 200)) in seen
        client.apply([], lambda v: got.update(apply=v), lambda e: got.update(apply=e))
        assert wait(qapp, lambda: "apply" in got and len(signals) == 2)
        assert got["apply"] == 7
        assert signals == [("progress", 7, "building"), ("finished", 7, True)]
    finally:
        stop.set()
        client.close()
        server.join(5)  # it gives the name back before the next test


def test_unavailable_when_tulsid_is_not_running(qapp, session_bus):
    from sonic_software_center.client import Client

    client = Client(bus="SESSION")
    got = {}
    try:
        client.history(5, lambda v: got.update(v=v), lambda e: got.update(e=e))
        assert wait(qapp, lambda: got)
        assert got["e"].kind == "Unavailable"
    finally:
        client.close()


def test_actions_answer_like_gtk_application(qapp, session_bus):
    from sonic_software_center import actions

    calls = []
    exported = actions.Actions(lambda name, value: calls.append((name, value)))
    assert exported.register()
    # A second Software Center can't have the name: it forwards instead.
    assert not actions.Actions(lambda *a: None).register()
    result = {}

    def call():
        result["ok"] = actions.forward("show-page", "ai")
        result["undo"] = actions.forward("undo", None)

    threading.Thread(target=call, daemon=True).start()
    assert wait(qapp, lambda: len(calls) == 2)
    assert calls == [("show-page", "ai"), ("undo", None)]
    assert wait(qapp, lambda: result.get("undo") is not None) and result["ok"] and result["undo"]
