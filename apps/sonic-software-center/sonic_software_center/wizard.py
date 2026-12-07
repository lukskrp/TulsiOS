"""The "Install the TulsiOS Way" window on SonicDE (ADR 0066, milestone 3), ported
from the GTK wizard.py: the same six steps, the same side paths, the same keys.

1. What it is      what was typed, or what the download is (from `tulsi inspect`)
2. In TulsiOS      what TulsiOS has for it (tulsid's `Match`); installing one ends here
3. How to package  a recipe, the Assistant, or just for me in the home system
4. Details         the recipe's few questions
5. Build and try   the recipe's build log
6. Install         what was built, then the Software Center's confirmation

The flow is here, the look in qml/Adopt.qml. What it means (the texts, the recipe's
commands, the home system's choice) is tulsi_software's, shared with GTK. Alt keys
are the GTK version's mnemonics; they are handled for the window (KeyFilter), not
by Kirigami's automatic ones, so each does what it says whatever has the focus.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
from importlib import resources

from PySide6.QtCore import Property, QEvent, QObject, Qt, Signal, Slot
from shiboken6 import getCppPointer

from tulsi_i18n import _
from tulsi_software import home_model as hm
from tulsi_software import recipe
from tulsi_software.adopt import (
    AUTOMATIC_EXPLANATION,
    AUTOMATIC_LABEL,
    EXPLANATION,
    KIND_TITLES,
    KIND_WORDS,
    RUN_ANYWAY_WARNING,
    STEPS,
    WINDOWS_BOX_TEXT,
    WINDOWS_TEXT,
    WINDOWS_WARNING,
    Request,
    add_file_to_store,
    assistant_prompt,
    automatic_enabled,
    bottles_program,
    home_option,
    inspect_file,
    match_hint,
    run_anyway_command,
    run_anyway_program,
    set_automatic,
    windows_action,
    windows_box_command,
    windows_box_program,
)
from tulsi_software.model import Package

from . import home
from .adopt import ASSISTANT, SOFTWARE_CENTER, activate
from .mainthread import MainThread
from .prompts import Prompts
from .runner import Runner


def log(text: str) -> None:
    print(f"tulsi-adopt: {text}", file=sys.stderr, flush=True)


def mnemonic(label: str) -> tuple[str, str]:
    """GTK's "_Next" -> ("Next", "n"): the text shown and its Alt key."""
    at = label.find("_")
    if at < 0 or at + 1 >= len(label):
        return label, ""
    return label[:at] + label[at + 1:], label[at + 1].lower()


def keyring_has_key() -> bool:
    """Whether the keyring holds the Assistant's API key (as libsecret's lookup for
    the GTK version: the Secret Service's items with its schema and service)."""
    try:
        from jeepney import DBusAddress, MessageType, new_method_call
        from jeepney.io.blocking import open_dbus_connection

        address = DBusAddress("/org/freedesktop/secrets", bus_name="org.freedesktop.secrets",
                              interface="org.freedesktop.Secret.Service")
        query = {"service": "anthropic", "xdg:schema": "org.tulsi.Assistant"}
        with open_dbus_connection(bus="SESSION") as conn:
            reply = conn.send_and_get_reply(new_method_call(address, "SearchItems", "a{ss}", (query,)),
                                            timeout=3)
        if reply.header.message_type == MessageType.error:
            return False
        unlocked, locked = reply.body
        return bool(unlocked or locked)
    except Exception:  # noqa: BLE001 - no keyring
        return False


def about_rows(req: Request, info: dict) -> list[dict]:
    """"What it is": what was typed and what `tulsi inspect` found."""
    rows = []
    if req.command:
        rows.append((_("You typed"), req.command))
    if req.file:
        rows.append((_("Kind"), KIND_TITLES.get(req.kind, _("File"))))
    for key, title in (("name", _("Name")), ("version", _("Version")), ("description", _("About")),
                       ("homepage", _("Website")), ("license", _("Licence"))):
        if info.get(key):
            rows.append((title, str(info[key])))
    if info.get("programs"):
        progs = info["programs"]
        rows.append((_("Programs inside"), ", ".join(progs[:8]) + (" …" if len(progs) > 8 else "")))
    if req.file and os.path.isfile(req.file):
        rows.append((_("Size"), recipe.size_text(req.file)))
    return [{"key": k, "value": v} for k, v in rows]


def match_rows(matches: list[dict]) -> list[dict]:
    """"In TulsiOS": a row per match, with its button."""
    rows = []
    for c in matches:
        why = re.sub(r"`([^`]*)`", "“\\1”", c.get("reason", ""))
        if c.get("kind") == "service":
            on = bool(c.get("enabled"))
            title = _("The {name} service").format(name=c["name"]) + (_(" (already on)") if on else "")
            rows.append({"title": title,
                         "description": "", "reason": why, "button": _("Turn On"), "enabled": not on})
        else:
            p = Package.from_json(c)
            rows.append({"title": f"{p.title} {p.version}".strip(), "description": p.description,
                         "reason": why, "button": _("Installed") if p.installed else _("Install"),
                         "enabled": not p.installed})
    return rows


class BuildRun(QObject):
    """`tulsi recipe build`: its log as it comes, then its JSON answer."""

    def __init__(self, command: list[str], main: MainThread, on_line, on_done):
        super().__init__()
        log("recipe: " + " ".join(command))
        self.proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True)
        out: list[str] = []
        reader = threading.Thread(target=lambda: out.append(self.proc.stdout.read()), daemon=True)
        reader.start()

        def read_err() -> None:
            for line in self.proc.stderr:
                main.post(lambda line=line: on_line(line.rstrip("\n")))
            self.proc.wait()
            reader.join(timeout=5)
            try:
                outcome = json.loads("".join(out))
            except ValueError:
                outcome = {}
            main.post(lambda: on_done(outcome))

        threading.Thread(target=read_err, daemon=True).start()

    def cancel(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()


class Wizard(QObject):
    stepChanged = Signal()
    pageChanged = Signal()
    buttonsChanged = Signal()
    choiceChanged = Signal()
    answersChanged = Signal()
    alwaysChanged = Signal()
    buildChanged = Signal()
    logLine = Signal(str)
    focusNext = Signal()
    closeRequested = Signal()

    def __init__(self, req: Request, main: MainThread, client=None, client_error: str = "",
                 keyring=keyring_has_key):
        super().__init__()
        self.req, self._main, self.client, self.client_error = req, main, client, client_error
        self.commands = Runner(main)
        self.prompts = Prompts()
        self.review = home.Review()
        self.plan: dict | None = None
        self.matches: list | None = None
        self.lookup_error = ""
        self.outcome: dict = {}
        self.answers: dict = {}
        self.history: list[str] = []
        self.build: BuildRun | None = None
        self.assistant_installed, self.assistant_ready = recipe.assistant_state(keyring)
        # The home system (ADR 0064): what Arch Linux and the AUR have (None: looking).
        self.home_program = hm.program()
        self.home_found: list[dict] | None = None if self.home_program else []
        self.home_outcome: tuple[bool, str] | None = None
        self.closed = False

        # What the download is, from its content (a .deb's own name, the programs inside).
        self.info = inspect_file(req.file) if req.file and req.kind != "binary" else {}
        if self.info.get("kind") and self.info["kind"] != "unknown":
            req.kind = self.info["kind"]
        self.hint = match_hint(req, self.info)
        self.what = (self.hint["names"] or [""])[0]
        self.run_anyway = run_anyway_command(req.file, req.kind, run_anyway_program())
        self._always = automatic_enabled()

        self._step = ""
        self._page: dict = {}
        self._next = (_("Next"), "n")
        self._next_enabled = True
        self._next_visible = True
        self._close = (_("Cancel"), "c")
        self._choice = ""
        self._remember = False
        self._url = req.url
        self._form: dict = {}
        self._build_status = ""
        self._keys: dict[str, object] = {}

    # ------------------------------------------------------------------ for QML

    step = Property(str, lambda self: self._step, notify=stepChanged)
    stepIndex = Property(int, lambda self: [n for n, _unused in STEPS].index(self._step) if self._step else 0,
                         notify=stepChanged)
    stepTitles = Property(list, lambda self: [t for _unused, t in STEPS], constant=True)
    page = Property("QVariantMap", lambda self: self._page, notify=pageChanged)
    nextText = Property(str, lambda self: self._next[0], notify=buttonsChanged)
    nextEnabled = Property(bool, lambda self: self._next_enabled, notify=buttonsChanged)
    nextVisible = Property(bool, lambda self: self._next_visible, notify=buttonsChanged)
    backVisible = Property(bool, lambda self: bool(self.history) and self._step != "build", notify=buttonsChanged)
    closeText = Property(str, lambda self: self._close[0], notify=buttonsChanged)
    runAnywayVisible = Property(bool, lambda self: self.run_anyway is not None, constant=True)
    runAnywayWarning = Property(str, lambda self: RUN_ANYWAY_WARNING, constant=True)
    alwaysVisible = Property(bool, lambda self: self.run_anyway is not None and self.req.kind == "binary",
                             constant=True)
    alwaysTip = Property(str, lambda self: AUTOMATIC_LABEL + ". " + AUTOMATIC_EXPLANATION
                         + _(" Turn it off in the Software Center's menu."), constant=True)
    always = Property(bool, lambda self: self._always, notify=alwaysChanged)
    choice = Property(str, lambda self: self._choice, notify=choiceChanged)
    remember = Property(bool, lambda self: self._remember, notify=choiceChanged)
    url = Property(str, lambda self: self._url, notify=choiceChanged)
    form = Property("QVariantMap", lambda self: self._form, notify=answersChanged)
    buildStatus = Property(str, lambda self: self._build_status, notify=buildChanged)
    building = Property(bool, lambda self: self.build is not None, notify=buildChanged)
    runner = Property(QObject, lambda self: self.commands, constant=True)
    questions = Property(QObject, lambda self: self.prompts, constant=True)
    pkgbuildReview = Property(QObject, lambda self: self.review, constant=True)

    # ------------------------------------------------------------------ helpers

    def go(self, name: str, remember: bool = True) -> None:
        current = self._step
        if remember and current and current != name and (not self.history or self.history[-1] != current):
            self.history.append(current)
        self._step = name
        self._keys = {}
        getattr(self, f"_enter_{name}")()
        self.stepChanged.emit()
        self.pageChanged.emit()
        self.buttonsChanged.emit()
        # Enter goes on; on Details, the name field has focus (Enter there does too).
        if name != "details":
            self.focusNext.emit()
        log(f"step: {name}")

    def set_next(self, label: str | None, sensitive: bool = True) -> None:
        if label is None:
            self._next_visible = False
        else:
            self._next, self._next_enabled, self._next_visible = mnemonic(label), sensitive, True
        self.buttonsChanged.emit()

    def get_plan(self) -> dict:
        if self.plan is None:
            self.plan = recipe.recipe_plan(self.req.file) if self.req.file else {}
        return self.plan

    def keys(self) -> dict:
        """The Alt keys of what the window shows now: the step's own, then the buttons'."""
        keys: dict[str, object] = {}
        if self.run_anyway is not None:
            keys["r"] = self.runAnyway
            if self.req.kind == "binary":
                keys["a"] = lambda: self.setAlways(not self._always)
        keys[self._close[1]] = self.close
        if self.backVisible:
            keys["b"] = self.back
        keys.update(self._keys)
        if self._next_visible and self._next_enabled and self._next[1]:
            keys[self._next[1]] = self.next
        return keys

    def press(self, letter: str) -> bool:
        """Alt+letter; False if it does nothing here."""
        action = self.keys().get(letter)
        if action is None:
            return False
        action()
        return True

    @Slot()
    def back(self) -> None:
        if self.history:
            self.go(self.history.pop(), remember=False)

    @Slot()
    def next(self) -> None:
        if not (self._next_visible and self._next_enabled):
            return
        handler = getattr(self, f"_next_{self._step}", None)
        if handler:
            handler()

    @Slot()
    def close(self) -> None:
        self.stop()
        self.closeRequested.emit()

    @Slot()
    def stop(self) -> None:
        """The window is closing: a build still running stops."""
        self.closed = True
        if self.build is not None:
            self.build.cancel()
        self.commands.cancel()

    def finish(self, action: str, arg: str) -> None:
        """Hands the change to the Software Center (its confirmation, history and Undo)."""
        log(f"to the Software Center: {action} {arg[:120]}")
        self._main.background(lambda: activate(SOFTWARE_CENTER, action, arg),
                              lambda _ok: self.close())

    def ask(self, prompt: str) -> None:
        log(f"asking the Assistant: {prompt[:200]}")
        self._main.background(lambda: activate(ASSISTANT, "ask", prompt), lambda _ok: self.close())

    # ------------------------------------------------------------ 1 What it is

    def _enter_about(self) -> None:
        req = self.req
        if req.kind == "windows":
            action, arg = windows_action(req.file, bottles_program())
            box = windows_box_command(req.file, windows_box_program())
            label = _("_Open with Bottles") if action == "open" else _("_Install Bottles to Run This")
            text, key = mnemonic(label)
            self._page = {"windows": True,
                          "title": _("“{name}” is a Windows program").format(name=os.path.basename(req.file)),
                          "text": WINDOWS_TEXT, "missing": action == "install", "warning": WINDOWS_WARNING,
                          "button": text, "boxText": WINDOWS_BOX_TEXT if box else "", "box": bool(box)}
            self._windows = (action, arg, box)
            self._keys = {key: lambda: self.windowsGo("bottles")}
            if box:
                self._keys["b"] = lambda: self.windowsGo("box")
            self.set_next(None)
            return
        if req.kind == "binary":
            title = _("“{name}” was made for another Linux distribution").format(name=os.path.basename(req.file))
        elif req.file:
            title = _("Install {name}").format(name=os.path.basename(req.file))
        else:
            title = _("Install {names}").format(names=", ".join(req.names) or _("software"))
        self._page = {"windows": False, "title": title,
                      "text": EXPLANATION.format(tool=req.tool or KIND_WORDS.get(req.kind, _("that"))),
                      "rows": about_rows(req, self.info)}
        self.set_next(_("_Next"))

    def _next_about(self) -> None:
        self.go("match")

    @Slot(str)
    def windowsGo(self, which: str) -> None:  # noqa: N802
        action, arg, box = self._windows
        if which == "box" and box:
            log(f"opening in Windows Box: {box}")
            subprocess.Popen(box, start_new_session=True)
            self.close()
        elif action == "open":
            log(f"opening with Bottles: {arg}")
            subprocess.Popen(arg, start_new_session=True)
            self.close()
        else:
            self.finish("install", arg)

    @Slot(bool)
    def setAlways(self, on: bool) -> None:  # noqa: N802
        self._always = on
        self.alwaysChanged.emit()

    @Slot()
    def runAnyway(self) -> None:  # noqa: N802
        if self.run_anyway is None:
            return
        if self.req.kind == "binary":
            set_automatic(self._always)
            log(f"run automatically: {self._always}")
        log(f"running anyway: {self.run_anyway}")
        subprocess.Popen(self.run_anyway, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.close()

    # ------------------------------------------------------------- 2 In TulsiOS

    def start_lookup(self) -> None:
        if not (self.hint["names"] or self.hint["programs"]):
            self._found([])
        elif self.client is None:
            self._lookup_failed(self.client_error or _("The TulsiOS system service (tulsid) is not running."))
        else:
            self.client.match(self.hint, 8, self._found, lambda e: self._lookup_failed(e.message))

    def _found(self, candidates: list) -> None:
        self.matches = list(candidates or [])[:5]
        self.lookup_error = ""
        log("matches: " + ", ".join(
            (f"service {c['name']}" if c.get("kind") == "service" else c.get("attr", "?"))
            + f" ({c.get('reason', '')})" for c in self.matches))
        self._after_lookup()

    def _lookup_failed(self, message: str) -> None:
        log(f"Match failed: {message}")
        self.matches = []
        self.lookup_error = message
        self._after_lookup()

    def _after_lookup(self) -> None:
        if self.closed:
            return
        current = self._step
        # Nothing matched and a way to package it was remembered: go straight there.
        if not self.matches:
            choice = self.remembered_choice()
            if choice == "recipe":
                return self.go("details")
            if choice == "assistant":
                return self.ask_assistant()
            if choice == "home":
                return self.install_home()
        if current == "match":
            self.go("match", remember=False)
        elif self.matches and current == "about":
            # TulsiOS has it: show that straight away (Back still shows "What it is").
            self.go("match")

    def remembered_choice(self) -> str:
        """The remembered way, if it can be used for this request."""
        default = recipe.packaging_default()
        if default == "recipe" and self.get_plan().get("recipe"):
            return "recipe"
        if default == "assistant" and self.assistant_ready:
            return "assistant"
        if default == "home" and self.home_targets():
            return "home"
        return ""

    # The home system's lookup runs beside tulsid's (ADR 0064).

    def start_home_lookup(self) -> None:
        if not self.home_program:
            return
        names = self.hint["names"][:3]
        self._main.background(lambda: hm.find(names) or [], self._home_found)

    def _home_found(self, found: list[dict]) -> None:
        self.home_found = found
        log("home system: " + (", ".join(f"{c['name']} ({c['from']})" for c in found) or "nothing"))
        if self.home_outcome is not None or self.closed:
            return
        current = self._step
        if (self.matches == [] and self.remembered_choice() == "home" and current in ("about", "match")
                and not self.home_package_file()):
            self.install_home()
        elif current in ("match", "how"):
            self.go(current, remember=False)

    def _enter_match(self) -> None:
        if self.matches is None:
            self._page = {"looking": True, "heading": _("Looking for “{name}” in TulsiOS…").format(name=self.what)}
            self.set_next(_("_Next"), sensitive=False)
            return
        can_package = (bool(self.get_plan().get("recipe")) or self.assistant_installed
                       or bool(self.home_targets()))
        page: dict = {"looking": False, "rows": [], "heading": "", "text": ""}
        if self.lookup_error:
            page["text"] = _("Could not look in TulsiOS: {error}").format(error=self.lookup_error)
        elif not self.matches:
            page["heading"] = _("TulsiOS has nothing for “{name}” yet").format(name=self.what)
            page["text"] = (_("It can be packaged for TulsiOS: built and tried on this computer, and "
                              "installed only after you say so.") if can_package else
                            _("Nothing on this computer can package it either."))
        else:
            page["heading"] = _("TulsiOS has")
            page["rows"] = match_rows(self.matches)
            first = next((i for i, r in enumerate(page["rows"]) if r["enabled"]), None)
            if first is not None:
                key = "t" if page["rows"][first]["button"] == _("Turn On") else "i"
                self._keys[key] = lambda i=first: self.installMatch(i)
        self._page = page
        if self.matches:
            self.set_next(_("None of These: _Package It"), sensitive=can_package)
        else:
            self.set_next(_("_Next"), sensitive=can_package)

    @Slot(int)
    def installMatch(self, i: int) -> None:  # noqa: N802
        c = (self.matches or [])[i]
        if c.get("kind") == "service":
            self.finish("service", c["name"])
        else:
            self.finish("install", c["attr"])

    def _next_match(self) -> None:
        choice = self.remembered_choice() if not self.matches else ""
        if choice == "recipe":
            self.go("details")
        elif choice == "assistant":
            self.ask_assistant()
        elif choice == "home":
            self.install_home()
        else:
            self.go("how")

    # ------------------------------------------------------- 3 How to package it

    def _enter_how(self) -> None:
        plan = self.get_plan()
        home_note, home_usable = home_option(self.home_found, bool(self.req.file), self.home_package_file())
        recipe_note = (plan.get("title") + "." if plan.get("recipe") else
                       _("No recipe fits: {reason}").format(
                           reason=plan.get("whyNot") or _("TulsiOS cannot read this file."))
                       if self.req.file else _("Recipes package downloaded files."))
        assistant_note = (_("It can package almost anything, and asks you before installing.") if
                          self.assistant_ready else
                          _("It needs an AI model, and none is set up.") if self.assistant_installed
                          else _("The Assistant is not installed."))
        # Alt keys on this page: r(ecipe), A(ssistant), j(ust for me), m(remember),
        # N(ext), B(ack), C(ancel); as GTK.
        options = [("recipe", _("Package it for TulsiOS with a _recipe (no AI model needed)"),
                    recipe_note, bool(plan.get("recipe"))),
                   ("assistant", _("Ask the _Assistant to package it (an AI agent)"),
                    assistant_note, self.assistant_installed)]
        if self.home_program:
            options.append(("home", _("_Just for me, in my home system") if self.home_package_file()
                            else _("_Just for me, from Arch Linux (in my home system)"), home_note, home_usable))
        rows = []
        for choice, label, note, usable in options:
            text, key = mnemonic(label)
            rows.append({"choice": choice, "label": text, "note": note, "usable": usable})
            if usable:
                self._keys[key] = lambda c=choice: self.setChoice(c)
        self._usable = {choice: usable for choice, _l, _n, usable in options}
        default = recipe.packaging_default()
        if default == "home" and home_usable:
            choice = "home"
        elif plan.get("recipe") and (default != "assistant" or not self.assistant_ready):
            choice = "recipe"
        elif self.assistant_installed or not home_usable:
            choice = "assistant"
        else:
            choice = "home"
        show_remember = sum(1 for *_x, usable in options if usable) >= 2
        if show_remember:
            self._keys["m"] = lambda: self.setRemember(not self._remember)
        self._page = {"heading": _("How should it be installed?"), "options": rows,
                      "showUrl": self.assistant_installed, "showRemember": show_remember,
                      "rememberText": _("Remember my choice (change it in Starah's window)")}
        self._choice = ""
        self.setChoice(choice)

    @Slot(str)
    def setChoice(self, choice: str) -> None:  # noqa: N802
        if self._step != "how":
            return
        self._choice = choice
        self.choiceChanged.emit()
        if choice == "recipe":
            self.set_next(_("_Next"))
        elif choice == "home":
            self.set_next(_("_Install for Me"), sensitive=self._usable.get("home", False))
        else:
            self.set_next(_("As_k the Assistant"), sensitive=self.assistant_installed)

    @Slot(bool)
    def setRemember(self, on: bool) -> None:  # noqa: N802
        self._remember = on
        self.choiceChanged.emit()

    @Slot(str)
    def setUrl(self, url: str) -> None:  # noqa: N802
        self._url = url

    def _next_how(self) -> None:
        choice = self._choice
        if self._remember:
            try:
                recipe.save_packaging_default(choice)
            except OSError as e:
                log(f"cannot save the choice: {e}")
        if choice == "recipe":
            self.go("details")
        elif choice == "home":
            self.install_home()
        else:
            self.ask_assistant()

    def install_home(self) -> None:
        """Arch Linux's or the AUR's package, just for the person (ADR 0064): the
        PKGBUILD shown first, then installed in their home system."""
        targets = self.home_targets()
        log(f"step: home ({' '.join(targets)})")

        def done(ok: bool, text: str) -> None:
            log(f"home system: ok={ok} {text}")
            if not ok and text in (_("Nothing was changed."),):
                return  # declined at the PKGBUILD: stay where it was
            self.home_outcome = (ok, text)
            self.go("install")

        home.install(self.commands, self.prompts, self.review, targets, done)

    def home_package_file(self) -> bool:
        """A downloaded .deb or .rpm, which the home system installs as it is."""
        return bool(self.home_program and self.req.file and hm.is_package_file(self.req.file))

    def home_targets(self) -> list[str]:
        if self.home_package_file():
            return [self.req.file]
        return [self.home_found[0]["name"]] if self.home_found else []

    def ask_assistant(self) -> None:
        req = self.req
        url = self._url.strip() if self._step == "how" else req.url

        def work() -> str:
            store_path = file_hash = ""
            if req.file and req.kind != "binary" and os.path.isfile(req.file):
                store_path, file_hash = add_file_to_store(req.file)
            return assistant_prompt(req, url, store_path, file_hash)

        def failed(e: Exception) -> None:
            log(f"could not add {req.file} to the store: {e}\n{getattr(e, 'stderr', '') or ''}")
            self.prompts.tell(_("The file couldn't be handed to the Assistant"), str(e), error=True)

        self._main.background(work, self.ask, failed)

    # ---------------------------------------------------------------- 4 Details

    def _enter_details(self) -> None:
        plan = self.get_plan()
        size = recipe.size_text(self.req.file)
        lic = plan.get("license", "")
        self._form = {"name": plan.get("name", ""), "version": plan.get("version", "0"),
                      "program": plan.get("program") or (plan.get("programs") or [""])[0],
                      "license": lic if lic in ("free", "unfree") else "",
                      "menu": bool(plan.get("menu")), "keep": recipe.keep_sources_default()}
        self._page = {
            "heading": _("A few details"),
            "intro": _("{title}. TulsiOS builds a package from it on this computer "
                       "and tries it; nothing is installed until you say so.").format(
                           title=plan.get("title", _("Recipe"))),
            "programs": list(plan.get("programs") or []),
            "licenseText": _("It says: {text}").format(text=plan["licenseText"]) if plan.get("licenseText") else "",
            "keepText": (_("Keep the downloaded file ({size}), so this package can always be rebuilt").format(size=size)
                         if size else _("Keep the downloaded file, so this package can always be rebuilt")),
            "keepTip": _("TulsiOS cannot download this file again by itself. Kept, it stays on this "
                         "computer as part of the system; otherwise a cleanup may remove it, and a later "
                         "upgrade would then need the file again."),
        }
        # Alt keys here: F(ree), P(roprietary), m(enu), K(eep), u (Build), B(ack), C(ancel).
        self._keys = {"f": lambda: self.setAnswer("license", "free"),
                      "p": lambda: self.setAnswer("license", "unfree"),
                      "m": lambda: self.setAnswer("menu", not self._form["menu"]),
                      "k": lambda: self.setAnswer("keep", not self._form["keep"])}
        self.answersChanged.emit()
        self.set_next(_("B_uild"), self.valid())

    def valid(self) -> bool:
        return bool(str(self._form.get("name", "")).strip()) and self._form.get("license") in ("free", "unfree")

    @Slot(str, "QVariant")
    def setAnswer(self, key: str, value) -> None:  # noqa: N802
        if self._form.get(key) == value:
            return
        self._form[key] = value
        self.answersChanged.emit()
        if self._step == "details":
            self.set_next(_("B_uild"), self.valid())

    def _next_details(self) -> None:
        if not self.valid():
            return
        f = self._form
        keep = bool(f["keep"])
        if keep != recipe.keep_sources_default():
            try:
                recipe.save_keep_sources_default(keep)
            except OSError:
                pass
        self.answers = {"keep_source": keep, "name": str(f["name"]).strip(),
                        "version": str(f["version"]).strip() or "0",
                        "program": f["program"] if self._page.get("programs") else "",
                        "unfree": f["license"] == "unfree", "menu": bool(f["menu"])}
        self.go("build")

    # ---------------------------------------------------------- 5 Build and try

    def _enter_build(self) -> None:
        self._page = {"heading": _("Building and trying it")}
        self.set_next(_("_Next"), sensitive=False)
        self._build_status = _("Building the package…")
        self.build = BuildRun(recipe.build_command(self.req.file, self.answers), self._main,
                              self._build_line, self._built)
        self.buildChanged.emit()

    def _build_line(self, line: str) -> None:
        if line.startswith("tulsi-recipe: "):
            self._build_status = line.removeprefix("tulsi-recipe: ").strip().capitalize() + "…"
            self.buildChanged.emit()
        self.logLine.emit(line)

    def _built(self, outcome: dict) -> None:
        self.build = None
        self.buildChanged.emit()
        if self.closed:
            return
        self.outcome = outcome
        log(f"recipe finished: ok={outcome.get('ok')} error={outcome.get('error', '')!r}")
        self.go("install")

    # ---------------------------------------------------------------- 6 Install

    def _enter_install(self) -> None:
        o = self.outcome
        self._close = (_("Close"), "c")
        if self.home_outcome is not None:
            ok, text = self.home_outcome
            if ok:
                self._page = {"heading": _("Installed in your home system"), "text":
                              _("{text} Its apps are in your app menu and its commands work in a terminal. "
                                "Remove it, update it or undo the change in the Software Center's My Home "
                                "System page, or with “tulsi home”.").format(text=text)}
            else:
                self._page = {"heading": _("It wasn't installed"), "text": text or _("It didn't work.")}
            self.set_next(None)
            return
        if o.get("ok"):
            lines = [_("Programs: {names}").format(names=", ".join(o.get("programs") or []))]
            tried = o.get("tried") or {}
            if tried.get("ok"):
                lines.append(_("{program} starts (tried in a sandbox).").format(program=tried.get("program", "")))
            lines += [f"⚠ {w}" for w in o.get("warnings") or []]
            lines.append(_("Installing adds it to this computer's configuration, like any other "
                           "package; Undo in the Software Center removes it again."))
            self._page = {"heading": _("{name} {version} is ready").format(
                              name=o["name"], version=o.get("version", "")),
                          "text": "\n".join(lines),
                          "code": o.get("expression", ""), "codeTitle": _("Show the package")}
            self.set_next(_("_Install"))
            return
        edit = recipe.edit_command(o)
        page = {"heading": _("The recipe could not finish"),
                "text": o.get("error") or _("The build could not be read."),
                "code": o.get("logTail", ""), "codeTitle": _("Show the end of the build log"),
                "edit": bool(edit), "editText": _("You can also finish it yourself: the Nix Editor opens the "
                                                  "recipe's draft with this log, explains what you see, and "
                                                  "builds and installs it from there.")}
        self._edit = edit
        if edit:
            self._keys["e"] = self.editYourself
        if self.assistant_installed:
            page["assistantText"] = (_("The Assistant can finish it: it gets the recipe's draft and this log.")
                                     + ("" if self.assistant_ready
                                        else _(" It needs an AI model, and none is set up.")))
            self.set_next(_("_Ask the Assistant to Finish It"))
        else:
            self.set_next(None)
        self._page = page

    @Slot()
    def editYourself(self) -> None:  # noqa: N802
        """Opens the draft in the Nix Editor, which builds and installs it from there.
        This window stays, so the Assistant can still be asked."""
        log("editing the draft: " + " ".join(self._edit))
        proc = subprocess.Popen(self._edit, start_new_session=True)
        threading.Thread(target=proc.wait, daemon=True).start()  # no zombie meanwhile

    def _next_install(self) -> None:
        o = self.outcome
        if o.get("ok"):
            ops = recipe.local_ops(o, bool(o.get("unfree", self.answers.get("unfree"))))
            self.finish("apply-ops", json.dumps({"ops": ops, "label": _("Installing {name}").format(name=o["name"])}))
        else:
            self.ask(recipe.failure_prompt(self.req.file, self.get_plan(), o))

    # -------------------------------------------------------------------- run

    def start(self) -> None:
        self.go("about", remember=False)
        # A Windows program isn't packaged: nothing to look up.
        if self.req.kind != "windows":
            self.start_lookup()
            self.start_home_lookup()


class KeyFilter(QObject):
    """The wizard's Alt keys and Enter, for its window whatever has the focus there.
    They are claimed at "shortcut override", so no automatic mnemonic takes them."""

    def __init__(self, wizard: Wizard, window):
        super().__init__()
        self.wizard, self.window = wizard, window
        self._window = getCppPointer(window)[0]

    @staticmethod
    def letter(event) -> str:
        key = event.key()
        if Qt.Key_A <= key <= Qt.Key_Z and event.modifiers() & Qt.AltModifier \
                and not event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            return chr(ord("a") + key - Qt.Key_A)
        return ""

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt's name
        if event.type() not in (QEvent.ShortcutOverride, QEvent.KeyPress) \
                or getCppPointer(obj)[0] != self._window:
            return False
        letter = self.letter(event)
        if letter and letter in self.wizard.keys():
            if event.type() == QEvent.ShortcutOverride:
                event.accept()
                return True
            return self.wizard.press(letter)
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Return, Qt.Key_Enter) \
                and not event.modifiers() & (Qt.AltModifier | Qt.ControlModifier):
            # A focused button presses itself (Adopt.qml); anything else goes on, as
            # GTK's default button.
            focus = self.window.activeFocusItem()
            if focus is not None and focus.inherits("QQuickAbstractButton") and not focus.property("checkable"):
                return False
            if self.wizard.nextEnabled and self.wizard.nextVisible:
                self.wizard.next()
                return True
        return False


def run(req: Request) -> int:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QIcon
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle
    from PySide6.QtWidgets import QApplication

    from .client import Client

    app = QApplication(sys.argv[:1])
    app.setDesktopFileName("tulsi-adopt")
    app.setWindowIcon(QIcon.fromTheme("system-software-install"))
    if not os.environ.get("QT_QUICK_CONTROLS_STYLE"):
        QQuickStyle.setStyle("org.kde.desktop")
    main = MainThread()
    client, error = None, ""
    if req.kind != "windows":
        try:
            client = Client(main=main)
        except Exception as e:  # noqa: BLE001 - shown as "Could not look in TulsiOS"
            error = str(e)
    wizard = Wizard(req, main, client, error)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("wizard", wizard)
    engine.load(QUrl.fromLocalFile(str(resources.files(__package__).joinpath("qml", "Adopt.qml"))))
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    keys = KeyFilter(wizard, window)
    app.installEventFilter(keys)
    wizard.closeRequested.connect(window.close)
    wizard.start()
    app.exec()
    wizard.stop()
    return 0
