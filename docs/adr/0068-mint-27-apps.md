# ADR 0068: Linux Mint 27's apps on Ocimum Desktop

Status: accepted (2026-12-06). Amends ADR 0021 (themes: the terminal's colours) and
the Ocimum Desktop defaults (ADR 0010's desktop module).

## Context

- **Linux Mint 27 "Adrien"** (renamed from 23; beta in November 2026, release around
  Christmas) replaces several GNOME apps with its own XApps:
  - Clockenstein ("Calendar") replaces GNOME Calendar, and on Mint's ISO GNOME
    Online Accounts and Evolution Data Server;
  - Velocitty replaces GNOME Terminal;
  - Unfold (7-Zip inside) replaces File Roller;
  - Superlight replaces System Monitor, Disk Usage Analyzer and Power Statistics;
  - Xepub (Book Reader) takes over EPUB books from Xreader;
  - Xenity replaces Zenity, and Mint's spices now call `xenity`.
  - Calculator, Simple Scan, Screenshot, Disks and Yelp stay GNOME's.
- **Ocimum Desktop** is a fork of Cinnamon 6.8.0, installed through nixpkgs' Cinnamon
  module, whose app list still had GNOME Terminal, GNOME Calendar and File Roller.
  Superlight and Xepub were already in it.
- **The panel calendar showed no events.** Cinnamon 6.8 moved its calendar server
  to Clockenstein (`calendar-backend`, default `clockenstein`, upstream `bb4e38b`),
  and Ocimum didn't install Clockenstein; GNOME Calendar's events live in EDS, which
  the applet no longer reads.
- All six apps are packaged in nixpkgs (through tulsipkgs), maintained by its
  Cinnamon team. Velocitty is GTK 4 with libadwaita, like GNOME Terminal 3.60 before
  it; the others are GTK 3.

## Decision

On Ocimum Desktop (dwm and SonicDE are unchanged):

- **Calendar: Clockenstein** instead of GNOME Calendar. Its daemon and reminder agent
  are user units (`systemd.packages`), started at login by their autostart entries
  and by D-Bus activation; the panel calendar reads its events.
- **Terminal: Velocitty** instead of GNOME Terminal: in the panel's launchers,
  Cinnamon's default terminal (`org.cinnamon.desktop.default-applications.terminal`),
  `tulsi-terminal` and Try. Velocitty is one process for all its windows, so a
  command started in it returns at once (GNOME Terminal had `--wait`); nothing in
  TulsiOS waits for it. The Themes app writes a Velocitty palette of its own
  (`~/.local/share/velocitty/palettes/tulsios-theme.palette`) and selects it, next to
  the GNOME Terminal profile it already wrote.
- **Archives: Unfold** instead of File Roller, the handler for archives. tulsipkgs'
  `nemo-with-extensions` leaves out its File Roller extension (only Ocimum uses Nemo):
  Unfold brings Extract Here, Extract To and Compress as Nemo actions. This is in
  tulsipkgs, not TulsiOS's overlay: installed systems don't use the overlay (the
  modules call packages directly), only the checks do.
- **Xenity** is installed, next to zenity (SDL uses zenity), so spices made for Mint 27
  work.
- **Evolution Data Server goes:** nothing reads it any more. tulsipkgs' `cinnamon`
  (6.8.0-ocimum.7) is built without it, and the service is off. If someone sets
  `calendar-backend` to `eds`, the calendar server logs why and uses Clockenstein (an
  Ocimum change to `cinnamon-calendar-server.py`).
- **GNOME Online Accounts stays**, for the online drives gvfs opens in Nemo.
- The fork's own defaults follow upstream 6.8 again: Velocitty in the panel
  launchers, Clockenstein's Calendar in the favourites.
- The Software Center's catalogue: "Calendar" is Clockenstein, "Archive Manager" and
  the WinRAR equivalent are Unfold. System Monitor and Disk Usage Analyzer stay
  there as choices.

## Consequences

- Ocimum looks and behaves like Mint 27, and the panel calendar works.
- Disk, measured on the ISO's Ocimum reference install (GTK only): 28 store paths,
  162 MB, leave (GNOME Terminal, File Roller and with them Nautilus, localsearch,
  gnome-user-share and its Apache httpd; GNOME Calendar; EDS and Evolution's plugins).
  About 260 MB come, nearly all Clockenstein's Python stack for Google and CalDAV
  (Google's API client, grpc, caldav, icalendar). Net about 100 MB more. Both webkitgtk
  builds stay (Yelp through Onboard, Xepub).
- The apps are young (1.x, 2.x). They are Mint's defaults and nixpkgs' Cinnamon team
  keeps them current; they reach TulsiOS through tulsipkgs, built for TulsiOS's cache.
- Velocitty has no "wait for the command" option: a future caller that needs it must
  wait on the command itself, not on the terminal.

## Verification

- Unit tests: the Themes app writes a Velocitty palette with every key Velocitty's
  own have (Color1-16 as GNOME Terminal's), selects it, and removes it on "back to
  default"; Try opens a terminal program in Velocitty with a window of its own.
- `checks.ocimum-desktop`: the panel launchers are Files, Brave and Velocitty, and
  Cinnamon's default terminal is Velocitty; Clockenstein, Velocitty, Unfold, Xenity,
  Superlight and Xepub are installed, GNOME Calendar, GNOME Terminal and File Roller
  aren't; no EDS, nemo-fileroller or Nautilus in the system, GNOME Online Accounts
  is; Unfold's Nemo actions are there and it opens ZIP files; Clockenstein's daemon
  answers `GetEvents` on the session bus and runs as a user unit, and Cinnamon's
  calendar server runs with the Clockenstein backend; Velocitty opens a window.
- `checks.codecs`: 7z opens with Unfold. `checks.ocimum-themes-vm`: a theme sets
  Velocitty's palette, with the theme's colours.
- Still passing: `gtk-only-closure` (no Qt), `vm-toplevel`, `ocimum-spices`,
  `file-actions`, `default-apps`, `software-center`.
