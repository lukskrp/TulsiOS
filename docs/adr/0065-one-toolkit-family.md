# ADR 0065: One toolkit family, Brave on every desktop, Ladybird and Lunduke Video

Status: accepted (2026-12-05); amended by ADR 0067 (2026-12-06): the choice is
"GTK only", for Ocimum Desktop and dwm; SonicDE stays hybrid. Amends ADR 0016 (the initial software), ADR 0032 and
0047 (the Extra software page), ADR 0034 (Featured) and ADR 0041 (the players).

## Context

- **Two toolkits cost twice.** Ocimum Desktop and dwm are GTK; SonicDE is Qt. On a
  computer with little storage or memory, a second toolkit's libraries are pure
  overhead. Measured on the ISO's reference installs (2026-12-05), with no extras:
  - **both Ocimum and dwm already carried about 870 MB of Qt**, none of it used by
    anything the person sees;
  - **firewalld** (ADR 0048): NixOS's GUI build has a Qt tray applet. Its Python
    environment brings PyQt6, which brings all of Qt 6, QtWebEngine (420 MB)
    included. TulsiOS hides that applet already; firewall-config, the window
    TulsiOS uses, is GTK;
  - **hplip**, HP's printer driver: its setup windows (hp-toolbox, hp-setup's GUI)
    are Qt 5, and its udev rules pull them in. Printing doesn't need them;
  - **Brave Origin** (Ocimum, SonicDE): optional Qt "shims" for Qt theming, which it
    loads only if they are there.
  - Of the extras, **VLC** (Qt 5) and **Lutris** (Qt 5 and 6 through its tools) bring
    Qt; LibreOffice, GIMP, Bottles, Xournal++ and AisleRiot don't.
- **Firefox was a default for every desktop** (`state/initial.json`), next to Brave
  Origin on Ocimum and SonicDE. dwm had only Firefox.
- **Ladybird** reached alpha on 2026-11-23: a browser with its own engine, written
  from scratch. Its Linux UI is Qt 6.
- **Lunduke Video** (Bryan Lunduke, GPL-3.0-or-later) is a small player made with
  GTK 3 (gtkmm) and libmpv, with CRT and VHS effects. Its tests check that it
  doesn't link Qt.

## Decision

### The installer's "Toolkit" page
- **A page after the desktop** (`packagechooser@toolkit`): "Any software" (the
  default) or **"One toolkit family only"**, described as "1 toolkit family software
  only, to avoid bloat". Calamares' packagechooser can't show hover tooltips; the
  item's description beside the list says it.
- **One item for both families:** GTK only on Ocimum Desktop and dwm, Qt only on
  SonicDE. A Calamares page can't change another page, so the choice is one item
  whose meaning follows the desktop, and the Extra software page still lists
  everything.
- **The choice is one line**, `tulsi.toolkit.only = true;`, in configuration.nix
  (the `tulsi.toolkit` module, `nix/modules/toolkit.nix`).

### GTK only (Ocimum Desktop, dwm)
- **Nothing made with Qt is installed:**
  - firewalld is built with firewall-config but without the Qt applet and PyQt6
    (`firewall.nix`);
  - hplip is built `withQt5 = false` (`printing-scanning.nix`), and so is the plugin
    build of the unfree drivers;
  - Brave Origin is built without its Qt shims; it uses GTK anyway.
- **Extras:** VLC and Lutris are left out at install time. A ticked VLC becomes
  Lunduke Video, so the person still gets a player of their own choosing.
- **Offline, like the rest:** the ISO carries a third reference install (Ocimum,
  GTK only), so the Qt-free builds are on it. dwm's GTK only uses the same builds.

### Qt only (SonicDE): superseded by ADR 0067
Measured, SonicDE can't keep to Qt: Qt and KDE themselves bring GTK along. With
SonicDE the choice now changes nothing, and `tulsi.toolkit.only` is refused. What
this section said before:
- The GTK extras (Bottles, Lutris, Xournal++, GIMP, Solitaire, Lunduke Video) are
  left out. TulsiOS's own tools (the Software Center, Firewall, Drivers, …) stay
  GTK 3: they are TulsiOS, and there is no Qt version of them.

### The Software Center marks the other family
- **Always, not only with "One toolkit family only":** on a GTK desktop, apps made
  with Qt get a small "Qt" beside their name; on SonicDE, GTK apps get "GTK". The
  tooltip says why it matters (disk space and memory), and says so more firmly when
  the computer keeps to one family.
- **The toolkit index** (`nix/packages/toolkit-index`): which package is made with
  which toolkit, read from each package's own inputs (qtbase or wrapQtAppsHook; gtk3,
  gtk4 or libadwaita, also through `unwrapped`). Pure evaluation of every package in
  the package index, about three minutes, built and cached like the package index.
  The few packages that don't evaluate are left out; `extra.json` names wrappers
  whose inputs don't show it (Lutris' FHS environment).
- It reads `/etc/tulsi/toolkit.json` (family, `only`, where the index is).

### Browsers
- **Firefox is no longer a default.** `state/initial.json` starts empty. Firefox
  stays one click away in the Software Center (Internet), and extensions still make
  it declarative when someone installs it.
- **dwm gets Brave Origin**, as Ocimum and SonicDE do (`tulsi.dwm.browser`), as the
  browser for web links.
- **Ladybird (alpha) is in the Software Center only:** Featured ("A new web
  browser") and Internet, never preinstalled or an installer extra. It is Qt, so on a
  GTK desktop the Software Center marks it. The package is nixpkgs' (via tulsipkgs),
  downloaded from cache.nixos.org; its snapshot (2026-11-01) predates the alpha
  announcement and moves forward with tulsipkgs.

### Lunduke Video
- **Packaged in tulsipkgs** (`lunduke-video`, pinned to a commit: upstream has no
  tags), with its whole test suite run at build time (Xvfb, Mesa's software
  renderer and a session bus).
- **An extra** ("Lunduke Video (frugal player)"), a setting like VLC
  (`tulsi.defaultApps.lundukeVideo`): it becomes the player for music and video, just
  below VLC when both are on. Also in the Software Center (Sound & Video).

## Consequences

- A GTK-only Ocimum or dwm install has no Qt at all, about 870 MB less on the disk;
  extras ticked against the family are skipped, and the installed system says why in
  configuration.nix.
- People who pick "Any software" get what they had, minus Firefox, plus marks in the
  Software Center.
- The release has more to build and push: the toolkit index, the Qt-free firewalld,
  hplip and Brave (on the ISO), and Lunduke Video (the TulsiOS cache, as an extra).
- **The rule lives in two places**: `tulsi_installer.render.toolkit_extras` and the
  online check (`tulsios-online`), which runs inside Calamares and can't import it.
  Both carry a note to keep them in step.

## Verification

- `apps/tulsi-installer` tests: the toolkit rule for each desktop, configuration.nix,
  Lunduke Video as a setting; `test_extras.py` keeps the page, the online check and
  the manifests in step.
- Software Center tests: the marks for each family, with and without `only`, and
  without settings.
- The GTK-only reference installs for Ocimum and dwm, built: no Qt or PyQt path in
  their closures.
