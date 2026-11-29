# ADR 0042: Cinnamon Spices on Ocimum

Status: accepted (2026-11-27).

## Context

Ocimum Desktop (the Cinnamon fork) ships all 34 of Cinnamon's own applets, and
System Settings → Applets → Download installs third-party applets, desklets and
extensions ("spices") from cinnamon-spices.linuxmint.com into
`~/.local/share/cinnamon`. On TulsiOS:
- the `cinnamon` package carries `requests`, certificates and the spice updater;
- Ocimum reports Cinnamon 6.8.0, so the spices' version check passes;
- **but the Applets, Desklets, Extensions and Themes pages crashed on open.** They
  import `Spices.py`, which imports `cinnamon.harvester` from the package's
  site-packages, and `cinnamon-settings.py` didn't have that on its path. So no spice
  could be downloaded or managed. Found when this ADR's test opened the Applets page.

And spices are written for Mint. A survey of the 40 highest-rated applets (at
cinnamon-spices-applets 27e131c, 2026-11-27) found what they expect from it:

| Need | How common |
| --- | --- |
| Python scripts with `#!/usr/bin/python3` (`/usr/bin/env python3` in a few) | 136 scripts across the repository; 14 of the top 40 applets |
| Cinnamon's files under `/usr/share/cinnamon`, incl. `cinnamon-settings/bin` for their settings windows | 22 of 275 applets |
| Typelibs Cinnamon doesn't load itself: GTop, GUdev, Geoclue, GeocodeGlib | System Monitor, multicore and hardware monitors, Weather (#1) |
| Tools: notify-send, xclip, play, playerctl, sensors, xdotool | a few each |

NixOS has none of the paths and Cinnamon's wrapper carries only its own typelibs,
so those applets failed to load or to open their windows. Nothing tested a spice.

## Decision

**The settings pages open again:** the tulsipkgs `cinnamon` package puts its own
Python modules on the path of `cinnamon-settings.py`, `xlet-settings.py` and
`cinnamon-install-spice` (`patchPythonScript`, as nixpkgs does for the spice
updater).

`ocimum.desktop.spices.enable` (`nix/modules/ocimum-spices.nix`), on with Ocimum:
- **`/usr/bin/python3`** (a tmpfiles link): Python with pygobject, pycairo,
  python-xapp, setproctitle, requests, dbus-python and pillow. It is wrapped with
  the typelibs a GTK 3 script needs, so scripts work from a terminal too. It is also
  on PATH at low priority, for `#!/usr/bin/env python3`; a Python installed on
  purpose wins.
- **`/usr/share/cinnamon`** links to the Ocimum package's.
- **The extra typelibs** are gathered into one store path, appended to the session's
  `GI_TYPELIB_PATH`. Cinnamon's wrapper prepends its own, so they can't shadow
  Cinnamon's. The build fails if a library stops shipping its typelib.
- **The tools** above are installed.

This is a TulsiOS module, not a change to the `cinnamon` package. It can be switched
off, needs no Cinnamon rebuild, and keeps the fork close to upstream.

**When a spice still doesn't load**, Ocimum's Applets, Desklets and Extensions
pages say why instead of Cinnamon's "report the issue to its developer". This is
in the fork's `cinnamon-settings/bin/ExtensionCore.py` and `OcimumSpiceHelp.py`,
so the `cinnamon` package is rebuilt (6.8.0-ocimum.5).
- **The text:** the row's tooltip and a note above the list explain that spices are
  made for Mint, and that some need apt or dnf, which TulsiOS doesn't use.
- **Ask the Assistant** runs `ocimum-assistant --ask` with a request naming the
  spices, their uuids and descriptions. The request asks the Assistant to make them
  work the TulsiOS way: declarative installs, or a spice of the person's own, saying
  what it will change first.
- **AI Agents…** opens the Software Center's page for coding agents.
- Built-in spices keep Cinnamon's message, since a broken one is an Ocimum bug.

Spices stay imperative, per user, as on Mint: they are user data like browser
profiles, and home snapshots keep them. Tracking them in `state.json` would need the
Software Center to learn the spices API; it can come later if people ask.

## Consequences

- The popular applets work: `checks.ocimum-spices` installs four from the spices
  repository at a fixed commit and checks that Cinnamon runs each, with a screenshot
  of the panel:
  - System Monitor (GTop);
  - hardware monitor (GUdev);
  - Weather;
  - Places Center, whose Python GTK window opens.
- Spices that install packages with `apt`/`dnf` still don't run as they are. The
  Applets page points people to an agent that makes them work the TulsiOS way, and
  TulsiOS's adopt flow (ADR 0013) catches the `apt` command itself.
- The same test adds a spice that can't load, opens System Settings → Applets
  (screenshot of the note), and checks that `ocimum-assistant --ask` opens the
  Assistant.
- Every Ocimum system has `/usr/bin/python3` and a `python3` on PATH. Scripts
  written for other distributions run as a result; that is intended on a Mint-like
  desktop.
- dwm and SonicDE don't use spices and don't get any of this.
