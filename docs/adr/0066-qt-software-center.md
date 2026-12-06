# ADR 0066: A Qt Software Center for SonicDE

Status: accepted (2026-12-06). All three milestones are done: the main window; AI
Agents, Express, My Home System, Try and Approve; the install wizard. SonicDE gets
only the Qt Software Center.
Amends ADR 0005 (GTK 3 and Python for TulsiOS's apps), ADR 0020 (SonicDE) and
ADR 0065 ("TulsiOS's own tools stay GTK" under Qt only).

## Context

- **SonicDE is TulsiOS's Qt desktop** (a Plasma 6 fork on X11, ADR 0020), and the
  Software Center is the TulsiOS window people use most: it is pinned to Sonic's
  panel. It was GTK 3, so on SonicDE it looked foreign and brought GTK along, even
  with "Qt only" (ADR 0065).
- **About 2,500 lines of the Software Center never touched GTK:** the catalogue
  (featured, categories, AI agents, web apps, donations, Windows equivalents), the
  view-model (`model.py`: packages, change descriptions, history, the job tracker),
  toolkit marks, the home-system and Express wrappers, `tulsi-ai-check` and
  `tulsi-webapp`.
- **Other TulsiOS tools rely on the Software Center's outside:** the command
  `ocimum-software-center` (`--page`, `--history`, `--upgrade`), its menu entries,
  and `org.gtk.Actions` on `org.tulsi.SoftwareCenter` (`install`, `apply-ops`,
  `show-page`, `undo-change`, …), which the install wizard, `tulsi-try`, the Nix
  Editor, Agent Activity, the Welcome app and the tests call.

## Decision

- **A second front end, Qt and Kirigami, for SonicDE only.** Python with PySide6
  and QML, so it shares the toolkit-free code instead of rewriting it. Kirigami and
  the desktop style are Sonic's own builds, so it looks and behaves like Sonic's apps.
  Ocimum Desktop and dwm keep the GTK one; the module refuses the Qt one without
  SonicDE.
- **A shared core**, `apps/tulsi-software-core` (`tulsi_software`): the toolkit-free
  modules and their data and tests moved there unchanged (git renames). The GTK
  package's old module names stay importable: each is the moved module itself
  (`sys.modules` aliases), so nothing that imports them changed.
- **The same outside.** The Qt version installs the same command and menu entries
  and exports the same `org.gtk.Actions` with the same names and parameters. A second
  start hands its request to the running one, as `Gtk.Application` does. Dialogs are
  windows of their own with the GTK version's titles ("Confirm Changes", "Software
  Licence"), Enter applies, Alt+A accepts a licence.
- **D-Bus:**
  - tulsid is called with **jeepney**, which writes D-Bus signatures exactly
    (`Search(su)`, `Browse(uusb)`); PySide6's QtDBus guesses them from Python types.
    Each call runs in a thread; replies and tulsid's signals come back to the Qt
    thread.
  - `org.gtk.Actions` is exported with **QtDBus** (an adaptor taking the whole
    message; the `av` parameter is decoded by hand).
- **A slim PySide6** (`nix/packages/pyside6-slim.nix`): the stock package binds every
  Qt module it finds and adds QtWebEngine (about 420 MB). This one binds Core, Gui,
  Widgets, DBus, Network, OpenGL, Qml, Quick, QuickControls2 and Svg, all from Qt
  builds SonicDE already has (`python3Packages.qt6` is `pkgs.qt6`, as Sonic's).
- **Milestones; nobody got a half port.** `ocimum.softwareCenter.qt.enable` was off by
  default until the last milestone, and while on, the Qt package was installed over
  the GTK one. Now it is on by default when SonicDE is the only desktop; then the
  GTK package isn't installed at all. A machine that also has Ocimum Desktop or dwm
  keeps the GTK one, which works on all three. `ocimum.softwareCenter.finalPackage`
  is the one installed; `tulsi.adopt`'s shims, file handlers and loader stub use it.
  - **1. The main window** (done): Featured with web apps, the categories, All
    Software, Search with Windows equivalents and "Install from a File or Link…",
    Installed (keeping downloads), Extensions, Updates, History; the change flow, its
    dialogs and progress panel; Settings; toolkit marks, Try and Donate.
  - **2.** (done) The AI Agents page (the hardware check, its verdict, Express's
    "Newest now"); Express (Add a Tool with mise's registry, Update, Undo, History,
    the licence of unfree agents); My Home System (Install…, Install a File…, Update
    All, Undo, Earlier States) and Arch Linux's and the AUR's results under Search,
    with the same flow as GTK: plan, each AUR PKGBUILD shown first, "Install Anyway"
    for missing libraries, a log with Cancel as Ctrl+C; `tulsi-try` ("Try X") and
    `ocimum-approve` (Reject the default). Their toolkit-free parts (`trying.py`,
    `approval.py`) moved into the core.
  - **3.** (done) The "Install the TulsiOS Way" wizard (`tulsi-adopt`): the same six
    steps, side paths (Windows programs, Run Anyway and "Always", the Assistant,
    "Just for me" in the home system with the PKGBUILD review) and Alt keys. Its
    command line, texts and recipe logic moved into the core (`tulsi_software.adopt`,
    `tulsi_software.recipe`); each front end gives the command line its own ways to
    ask tulsid, reach the Software Center and open its window. The shims in a
    terminal load no Qt. Then `qt.enable` defaults to SonicDE.

### What SonicDE taught (milestone 1)
- **Dialog keys are handled by the dialog itself.** In a KDE session Kirigami gives
  controls automatic Alt mnemonics; in a dialog that is its own window, Shortcut
  objects and those mnemonics don't fire, and a mnemonic on Alt+A took the key from
  everything else. Each dialog focuses an item of its own when it opens, which claims
  its keys (Enter, Escape, Alt+A) at "shortcut override", before any shortcut.
- **Icons are looked up in a list of the themes' app icons**, made once. Asking
  KDE's icon loader about each app's name (most have no icon installed) searched
  every size of every theme each time: a category page took seconds, startup minutes.

- **A window's Alt keys belong to the window** (milestone 3). The wizard's keys are the
  GTK version's mnemonics, and they work whatever has the focus, the name field
  included. One application event filter claims them for the wizard's window at
  "shortcut override" and does what the current step offers. Kirigami's automatic
  mnemonics are off there.

## Consequences

- Behaviour lives twice where it is toolkit code: `window.py` and the Qt `store.py`
  follow the same flow, and their tests check the same things. New features land in
  the core where they can.
- The wizard's flow is also twice, `wizard.py` in each package; its meaning (texts,
  the remembered choice, recipe commands, the home system's option) is the core's.
- SonicDE's closure gets PySide6 (bindings only) and jeepney, and loses the GTK
  Software Center. TulsiOS's other tools on SonicDE stay GTK.

## Verification

- `tulsi-software-core`: the moved tests (47). `ocimum-software-center`: its own (59).
- `sonic-software-center` (45 tests): the store's change flow, licence, undo, history,
  search, paging, upgrade and settings against a fake tulsid; the jeepney client
  against a fake tulsid on a private bus (signatures, errors, signals); the actions
  and the command line; icons and row state; the long-command runner (Cancel as
  SIGINT); the home system's flow against a stand-in tulsi-home (the PKGBUILD shown,
  "Install Anyway", exactly the reviewed commit installed; declining builds nothing);
  Express against a stand-in tulsi-express; Try against a stand-in nix; Approve; every
  page, dialog and window loads with Kirigami without warnings. Milestone 3 adds 10:
  - `tulsi-adopt`'s command line is the core's; the terminal shims load no Qt.
  - The wizard, driven by its Alt keys against stand-in tulsi, tulsi-home and
    tulsi-run, does each of these:
    - goes step by step from a download to the Software Center's `apply-ops`, with
      exactly the GTK version's build command;
    - goes straight to the questions when recipes are the remembered choice;
    - opens on a match and installs it;
    - installs "Just for me" through the PKGBUILD review;
    - runs a foreign program anyway, with "Always";
    - opens a Windows program with Bottles;
    - says why a recipe failed.
  - The window's key filter claims its keys.
- `checks.software-center-qt`: in a SonicDE session, the window opens, its process has
  Sonic's Kirigami and Qt and no GTK, `--page` hands over, and installing, undoing and
  accepting a licence go through "Confirm Changes" and "Software Licence" by keys, as
  in `checks.software-center`; the AI Agents, Express and My Home System pages show;
  `tulsi-try` (Qt, no GTK) runs `sl` in Konsole and installs nothing; `ocimum-approve`
  (Qt) rejects on Enter. Milestone 3, on SonicDE with the defaults:
  - the system has no GTK Software Center, and `tulsi-adopt` and the `apt` shim are
    the Qt package's;
  - `apt install cowsay` opens the Qt wizard (no GTK) on the match, and Alt+I
    installs it through "Confirm Changes";
  - for a foreign program, Alt+A then Alt+R runs it with tulsi-run and turns on
    "Always";
  - a .deb from the Software Center's "Install from a File" goes through every step
    by keys (Alt+N ×3, Alt+F, Alt+U), is built by its recipe offline, and is
    installed with Alt+I and Enter, as in `checks.adopt`.
- Unchanged and still passing: `checks.adopt` (the GTK wizard, after the core split),
  `checks.software-center`, `checks.sonic-desktop`, `checks.mcp`, `checks.webapps`,
  `vm-toplevel`.
