"""Milestone 3 (ADR 0066): tulsi-adopt's "Install the TulsiOS Way" window in Qt, with
stand-in tulsi, tulsi-home and tulsi-run programs and a stand-in tulsid. It goes by
the GTK version's Alt keys, as the VM tests do."""

from __future__ import annotations

import json
from importlib import resources

import pytest
from PySide6.QtCore import QEvent, QtMsgType, Qt, QUrl, qInstallMessageHandler
from PySide6.QtGui import QKeyEvent

from test_milestone2 import PLAN, script, wait

INSPECT = {"kind": "archive", "name": "frob", "version": "1.0", "programs": ["frob"]}
RECIPE = {"recipe": "prebuilt", "title": "A prebuilt program", "name": "frob", "version": "1.0",
          "programs": ["frob", "frob-helper"], "program": "frob", "license": ""}
BUILT = {"ok": True, "name": "frob", "version": "1.0", "expression": "{ stdenv }: …", "programs": ["frob"],
         "tried": {"ok": True, "program": "frob"}, "keepSource": True, "origin": "prebuilt frob-1.0.tar.gz"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A PATH with only the stand-ins and the basics, a home of its own."""
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OCIMUM_ASSISTANT_PROVIDER", raising=False)
    # Nothing of a real system's (/run/current-system) is found.
    import tulsi_software.adopt_settings as settings

    assert settings.run_anyway_program() is None
    return folder


def fake_tulsi(folder, log, built=BUILT):
    script(folder, "tulsi", f"""
import json, sys
open({str(log)!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "inspect":
    print(json.dumps({INSPECT!r}))
elif sys.argv[1:3] == ["recipe", "plan"]:
    print(json.dumps({RECIPE!r}))
elif sys.argv[1:3] == ["recipe", "build"]:
    print("tulsi-recipe: building frob", file=sys.stderr)
    print("tulsi-recipe: trying frob", file=sys.stderr)
    print(json.dumps({built!r}))
""")


class MatchClient:
    """tulsid's Match, answered at once."""

    def __init__(self, candidates=()):
        self.candidates = list(candidates)
        self.hints = []

    def match(self, hint, limit, ok, _err):
        self.hints.append(hint)
        ok(self.candidates)


@pytest.fixture
def handed(monkeypatch):
    """What the wizard hands to the Software Center or the Assistant."""
    import sonic_software_center.wizard as wizard

    calls = []
    monkeypatch.setattr(wizard, "activate", lambda app, action, arg: calls.append((app[0], action, arg)) or True)
    return calls


def make(req, client, qml=False):
    from sonic_software_center.mainthread import MainThread
    from sonic_software_center.wizard import Wizard

    w = Wizard(req, MainThread(), client, keyring=lambda: False)
    closed = []
    w.closeRequested.connect(lambda: closed.append(True))
    w.closed_signal = closed
    return w


@pytest.fixture
def window(qapp):
    """Adopt.qml, loaded for a wizard; QML warnings collected."""
    from PySide6.QtQml import QQmlApplicationEngine

    warnings: list[str] = []
    previous = qInstallMessageHandler(
        lambda kind, _c, text: warnings.append(text) if kind != QtMsgType.QtDebugMsg else None)
    engines = []

    def load(wizard):
        engine = QQmlApplicationEngine()
        engine.rootContext().setContextProperty("wizard", wizard)
        engine.load(QUrl.fromLocalFile(str(resources.files("sonic_software_center").joinpath("qml", "Adopt.qml"))))
        engines.append(engine)
        assert engine.rootObjects(), warnings
        return engine.rootObjects()[0]

    yield load, warnings
    qInstallMessageHandler(previous)
    for engine in engines:
        for root in engine.rootObjects():
            root.deleteLater()


def qml_warnings(warnings):
    return [w for w in warnings if "qml" in w.lower() or "file:" in w]


def test_the_command_line_is_the_cores(monkeypatch, capsys, world):
    import subprocess

    import sonic_software_center.adopt as adopt

    seen, launched = [], []
    monkeypatch.setattr(adopt, "run_gui", lambda req: seen.append(req) or 0)
    monkeypatch.setattr(adopt, "lookup", lambda hint: [{"attr": "hello", "reason": "Debian's name"}])
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **_kw: launched.append(cmd))
    monkeypatch.setenv("DISPLAY", ":0")
    assert adopt.main(["--file", "/home/a/frob_1.0_amd64.deb"]) == 0
    assert seen[0].file == "/home/a/frob_1.0_amd64.deb" and seen[0].kind == "deb"
    # A shim explains in the terminal and opens the window beside it.
    assert adopt.main(["shim", "apt", "install", "-y", "hello"]) == 1
    err = capsys.readouterr().err
    assert "does not install software with apt" in err and "tulsi install hello" in err
    assert launched and launched[0][1:5] == ["--tool", "apt", "--command", "apt install -y hello"]
    # A browser extension's link goes to the Software Center.
    sc = []
    monkeypatch.setattr(adopt, "software_center", lambda action, arg: sc.append((action, arg)))
    url = "https://chromewebstore.google.com/detail/ublock-origin/cjpalhdlnbpafiamejdnhcphjbkeiagm"
    assert adopt.main(["--url", url]) == 0
    assert sc == [("add-extension", url)]


def test_the_shims_load_no_qt():
    import os
    import subprocess
    import sys

    code = ("import sys, sonic_software_center.adopt as a; "
            "a.main(['shim', 'apt', 'search', 'x']); "
            "print(sorted(m for m in sys.modules if m.startswith('PySide6')))")
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert out.stdout.strip() == "[]", out


def test_mnemonics_are_gtks():
    from sonic_software_center.wizard import mnemonic

    assert mnemonic("_Next") == ("Next", "n")
    assert mnemonic("None of These: _Package It") == ("None of These: Package It", "p")
    assert mnemonic("As_k the Assistant") == ("Ask the Assistant", "k")
    assert mnemonic("Close") == ("Close", "")


def test_step_by_step_with_the_keys_to_an_install(qapp, world, tmp_path, handed, window):
    from tulsi_software.adopt import Request

    calls = tmp_path / "tulsi-calls"
    fake_tulsi(world, calls)
    archive = tmp_path / "frob-1.0.tar.gz"
    archive.write_bytes(b"x" * 2048)
    w = make(Request("install", [], file=str(archive), kind="archive"), MatchClient())
    load, warnings = window
    root = load(w)
    w.start()
    qapp.processEvents()
    # Nothing in TulsiOS matches, so it stays on "What it is".
    assert w.step == "about" and w.matches == []
    assert {"key": "Programs inside", "value": "frob"} in w.page["rows"]
    assert w.press("n") and w.step == "match"
    assert "can be packaged" in w.page["text"]
    assert w.press("n") and w.step == "how"
    assert w.choice == "recipe" and w.page["options"][0]["note"] == "A prebuilt program."
    assert w.page["showRemember"] is False  # only the recipe can be used here
    assert w.press("n") and w.step == "details"
    assert w.form["name"] == "frob" and w.form["program"] == "frob"
    # The licence has to be chosen before it builds.
    assert not w.nextEnabled and not w.press("u")
    assert w.press("f") and w.nextEnabled
    assert w.press("u") and w.step == "build"
    qapp.processEvents()
    assert wait(qapp, lambda: w.step == "install")
    assert w.page["heading"] == "frob 1.0 is ready" and "frob starts (tried in a sandbox)." in w.page["text"]
    build = calls.read_text().splitlines()[-1]
    assert build.startswith(f"recipe build {archive} --name frob --version 1.0 --program frob")
    assert build.endswith("--free --no-menu --keep-source")
    assert w.press("i")
    assert wait(qapp, lambda: handed and w.closed_signal)
    app, action, arg = handed[0]
    assert (app, action) == ("org.tulsi.SoftwareCenter", "apply-ops")
    ops = json.loads(arg)
    assert ops["label"] == "Installing frob"
    assert ops["ops"] == [{"op": "addLocalPackage", "name": "frob", "expression": "{ stdenv }: …",
                           "version": "1.0", "description": "", "origin": "prebuilt frob-1.0.tar.gz",
                           "keepSource": True}]
    assert qml_warnings(warnings) == []
    assert root.property("title") == "Install the TulsiOS Way"


def test_a_remembered_recipe_goes_straight_to_the_questions(qapp, world, tmp_path, handed):
    from tulsi_software import recipe
    from tulsi_software.adopt import Request

    fake_tulsi(world, tmp_path / "calls")
    recipe.save_packaging_default("recipe")
    archive = tmp_path / "frob-1.0.tar.gz"
    archive.write_bytes(b"x")
    w = make(Request("install", [], file=str(archive), kind="archive"), MatchClient())
    w.start()
    assert w.step == "details" and w.history == ["about"]
    assert w.press("b") and w.step == "about"


def test_with_a_match_it_opens_on_it(qapp, world, handed, window):
    from tulsi_software.adopt import Request

    client = MatchClient([{"attr": "hello", "pname": "hello", "version": "2.12",
                           "description": "Hello, world", "reason": "Debian calls it `hello`"},
                          {"kind": "service", "name": "openssh", "enabled": True, "reason": "sshd"}])
    w = make(Request("install", ["hello"], tool="apt", command="apt install hello"), client)
    load, warnings = window
    load(w)
    w.start()
    qapp.processEvents()
    assert client.hints[0]["names"] == ["hello"] and client.hints[0]["tool"] == "apt"
    assert w.step == "match" and w.history == ["about"]
    rows = w.page["rows"]
    assert rows[0] == {"title": "hello 2.12", "description": "Hello, world", "reason": "Debian calls it “hello”",
                       "button": "Install", "enabled": True}
    assert rows[1]["button"] == "Turn On" and rows[1]["enabled"] is False
    assert w.nextText == "None of These: Package It"
    assert w.press("i")
    assert wait(qapp, lambda: handed)
    assert handed == [("org.tulsi.SoftwareCenter", "install", "hello")]
    assert qml_warnings(warnings) == []


def test_just_for_me_installs_in_the_home_system(qapp, world, tmp_path, handed, window):
    from tulsi_software.adopt import Request

    log = tmp_path / "home-calls"
    script(world, "tulsi-home", f"""
import json, sys
open({str(log)!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "find":
    print(json.dumps({{"found": [{{"name": "neofetch", "version": "7.1", "from": "aur", "votes": 44,
                                   "description": "A system information tool"}}]}}))
elif sys.argv[1] == "plan":
    print(json.dumps({PLAN!r}))
elif sys.argv[1] == "install":
    print("tulsi home: Building neofetch…", file=sys.stderr)
    print("neofetch is in your home system.")
""")
    w = make(Request("install", ["neofetch"], tool="apt", command="apt install neofetch"), MatchClient())
    load, warnings = window
    load(w)
    reviewed, asked = [], []
    w.review.requested.connect(lambda *a: reviewed.append(a))
    w.prompts.askRequested.connect(lambda *a: asked.append(a))
    w.start()
    assert wait(qapp, lambda: w.home_found)
    assert w.press("n") and w.step == "match"
    assert w.press("n") and w.step == "how"
    home = w.page["options"][-1]
    assert home["choice"] == "home" and home["usable"]
    assert home["note"].startswith("The AUR (44 votes) has neofetch 7.1: A system information tool.")
    assert w.choice == "home" and w.nextText == "Install for Me"
    assert w.press("i")
    # The PKGBUILD first; then the library Arch doesn't have.
    assert wait(qapp, lambda: reviewed)
    w.review.answer(True)
    assert wait(qapp, lambda: asked)
    w.prompts.answer(True)
    assert wait(qapp, lambda: w.step == "install")
    assert w.page["heading"] == "Installed in your home system"
    assert w.page["text"].startswith("neofetch is in your home system.")
    assert not w.nextVisible and w.closeText == "Close"
    assert log.read_text().splitlines()[-1] == f"install neofetch --reviewed=neofetch@{'c' * 40}"
    assert handed == []
    assert qml_warnings(warnings) == []


def test_run_anyway_and_always(qapp, world, tmp_path, window):
    from tulsi_software.adopt import Request, automatic_enabled

    ran = tmp_path / "ran"
    script(world, "tulsi-run", f"import sys\nopen({str(ran)!r}, 'w').write(' '.join(sys.argv[1:]))\n")
    program = tmp_path / "foreign-hello"
    program.write_bytes(b"\x7fELF\x02")
    w = make(Request("install", ["foreign-hello"], file=str(program), kind="binary"), MatchClient())
    load, warnings = window
    root = load(w)
    w.start()
    assert w.runAnywayVisible and w.alwaysVisible and not w.always
    # Alt+A ticks "Always run them this way", Alt+R runs it: through the window's keys.
    from sonic_software_center.wizard import KeyFilter

    keys = KeyFilter(w, root)
    override = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_A, Qt.AltModifier, "a")
    assert keys.eventFilter(root, override) and override.isAccepted()
    assert keys.eventFilter(root, QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.AltModifier, "a"))
    assert w.always
    # Not the window's own: left alone.
    assert not keys.eventFilter(w, QKeyEvent(QEvent.KeyPress, Qt.Key_R, Qt.AltModifier, "r"))
    assert keys.eventFilter(root, QKeyEvent(QEvent.KeyPress, Qt.Key_R, Qt.AltModifier, "r"))
    assert wait(qapp, lambda: ran.exists())
    assert ran.read_text() == str(program)
    assert automatic_enabled() and w.closed_signal
    assert qml_warnings(warnings) == []


def test_a_windows_program_opens_with_bottles(qapp, world, tmp_path, window):
    from tulsi_software.adopt import Request

    opened = tmp_path / "opened"
    script(world, "bottles", f"import sys\nopen({str(opened)!r}, 'w').write(' '.join(sys.argv[1:]))\n")
    exe = tmp_path / "Setup.exe"
    exe.write_bytes(b"MZ")
    client = MatchClient()
    w = make(Request("install", [], file=str(exe), kind="windows"), client)
    load, warnings = window
    load(w)
    w.start()
    assert w.page["windows"] and w.page["button"] == "Open with Bottles" and not w.nextVisible
    assert client.hints == []  # nothing to look up
    assert w.press("o")
    assert wait(qapp, lambda: opened.exists())
    assert opened.read_text() == str(exe)
    assert qml_warnings(warnings) == []


def test_a_failed_recipe_says_why(qapp, world, tmp_path, window):
    from tulsi_software.adopt import Request

    fake_tulsi(world, tmp_path / "calls", built={"ok": False, "name": "frob", "error": "frob needs libfoo",
                                                 "logTail": "ld: cannot find -lfoo"})
    archive = tmp_path / "frob-1.0.tar.gz"
    archive.write_bytes(b"x")
    w = make(Request("install", [], file=str(archive), kind="archive"), MatchClient())
    load, warnings = window
    load(w)
    w.start()
    w.go("details")
    w.setAnswer("license", "unfree")
    w.next()
    assert wait(qapp, lambda: w.step == "install")
    assert w.page["heading"] == "The recipe could not finish" and w.page["text"] == "frob needs libfoo"
    assert w.page["code"] == "ld: cannot find -lfoo" and not w.page["edit"]
    # No Assistant here: nothing to go on to.
    assert not w.nextVisible and w.closeText == "Close"
    assert qml_warnings(warnings) == []
