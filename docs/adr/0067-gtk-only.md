# ADR 0067: One toolkit family is a GTK-desktop choice

Status: accepted (2026-12-06). Amends ADR 0065 (one toolkit family).

## Context

ADR 0065 gave the installer a "Toolkit" page: "One toolkit family only" meant GTK
only on Ocimum Desktop and dwm, and Qt only on SonicDE. Before going further, the
three choices were measured on the reference installs (`nix/lib/reference-system.nix`
with `toolkitOnly`, lock db7940c), by walking their runtime closures:

- **Ocimum and dwm, GTK only: no Qt at all.** No qtbase, PyQt or PySide anywhere.
  They do have GTK 4 and libadwaita next to GTK 3 (Nautilus' helpers, Calculator,
  Document Scanner, zenity, Brave …), and Ocimum two webkitgtk builds (Calendar's
  evolution-data-server, Yelp, xepub): one family, two major versions.
- **SonicDE, "Qt only": far from it.** About 147 MB of GTK libraries (GTK 3 and 4,
  libadwaita, gtkmm, libhandy, gtk-layer-shell), and 122 MB of Qt 5 for hplip's
  setup windows. GTK came in four ways:
  - TulsiOS's own choices: webapp-manager (XApp brings MATE's panel, marco and
    dconf-editor, 162 MB), Celluloid, Lunduke Paint, LocalSend,
    system-config-printer, gnome-keyring, the GTK portal and kde-gtk-config;
  - Plasma's own dependencies: ibus (its GTK input modules), SDL3's zenity
    fallback, flatpak and geoclue under the portal, gpsd, openconnect's stoken,
    mesa-demos' libdecor, libbluray's Java;
  - **qtbase itself**, through its GTK 3 platform-theme plugin; without it means a
    second build of all of Qt, KF6 and Sonic, to build, cache and keep up to date;
  - TulsiOS's own tools (Drivers, Firewall, Update Manager, Themes, the Nix Editor,
    Backup, File History, the Assistant, Stick, Windows Box, the file tools, Starah's
    session, the greeter) and Brave: Chromium needs GTK for its dialogs. KDE has
    counterparts for some of these tools, none for others.

## Decision

- **SonicDE stays hybrid.** It is the full desktop, with both toolkits; Qt's stack
  is the bigger one and brings GTK along by itself. The Qt Software Center (ADR 0066)
  stays: SonicDE still prefers its own toolkit for its own windows.
- **The minimal install is GTK only, on Ocimum Desktop and dwm.** The Toolkit page's
  item is "GTK only (Ocimum Desktop and dwm)"; its description says that with SonicDE
  it changes nothing (a packagechooser page can't hide an item depending on the
  desktop page). The installer ignores it with SonicDE, and `tulsi.toolkit.only` is
  refused there by an assertion, so nobody gets a promise that isn't kept. No
  installed system has it: 0.4.0 predates ADR 0065.
- **Families, not major versions.** GTK 4 and webkitgtk on a GTK-only install are
  fine; so is Qt 5 next to Qt 6 on SonicDE.
- **Kept so by a check.** `checks.gtk-only-closure` walks the closure of the ISO's
  Ocimum GTK-only reference install and fails on any Qt, PyQt or PySide path, naming
  what refers to it. dwm's is checked in `checks.default-apps`.
- The Software Center's marks are unchanged: Qt apps marked on GTK desktops, GTK apps
  on SonicDE, as information.

## Consequences

- People who want the smallest install pick Ocimum Desktop or dwm; the wiki says so.
- The installer rule is simpler: only the Qt extras (VLC, Lutris) are ever left out,
  in `tulsi_installer.render.toolkit_extras` and the online check, kept in step.
- If the TulsiOS tools ever get Qt front ends, a Qt-only SonicDE could be measured
  again; it would still need a Qt built without its GTK plugin.

## Verification

- `apps/tulsi-installer` tests: GTK only on Ocimum and dwm as before; with SonicDE,
  every extra stays, no `tulsi.toolkit.only` line, and `validate` refuses it.
- Evaluating SonicDE with `tulsi.toolkit.only = true` fails with the assertion.
- `checks.gtk-only-closure` passes (no Qt in 1846 store paths), and fails on the
  Ocimum reference install without GTK only, naming hplip as what brings Qt 5.
