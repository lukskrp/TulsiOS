# ADR 0069: Dark or light in the installer, carried into the system

Status: accepted (2026-12-06). Amends ADR 0016 (the installer).

## Context

- **The installer looked half-dark.** Calamares' sidebar used TulsiOS's dark
  green-black (its branding), and the pages used Qt's light Fusion default, because
  the live session (Ocimum) is GTK and nothing gives Qt a theme there.
- **The installed desktops differ.** Ocimum Desktop and dwm start dark (Mint-Y-Dark);
  SonicDE starts light ("TulsiOS (Silver)", based on Silver Light).
- **Calamares 3.4.2 can be styled but not switched.** It applies a branding
  stylesheet (`stylesheet.qss`) to its window once, at start. Its QML parts can only
  reach Branding, ViewManager, GlobalStorage and Network. Nothing switches a theme
  while it runs.

## Decision

- **A patch, not a fork.** `nix/packages/calamares-theme-toggle.patch` (about 140
  lines, in `CalamaresWindow.cpp`) is applied in `tulsi.installer`'s Calamares
  override, the way TulsiOS carries other patches:
  - With a branding that ships `stylesheet-dark.qss` and `stylesheet-light.qss`,
    Calamares starts dark. A flat **Light mode** / **Dark mode** button sits at the
    bottom of the sidebar, next to About.
  - The button swaps the application's palette (Fusion with a TulsiOS dark palette,
    or Qt's light one) and stylesheet. Every page, list, partition bar and dialog
    follows.
  - The choice is in GlobalStorage as `tulsiosAppearance` ("dark"/"light").
  - Without the two stylesheets (another distribution's branding) nothing changes.
    The patch could be offered to Calamares.
- **TulsiOS's styles** (`installer/calamares/branding/tulsios/`): the palette colours
  the pages; the stylesheets keep the sidebar TulsiOS's green-black in both modes and
  give the default button TulsiOS green.
  - The window is 820×620 (was 560), so all thirteen steps fit in the sidebar with
    the switch below them.
- **The choice carries over.** The `tulsios` job passes `tulsiosAppearance`, and
  configuration.nix gets `tulsi.appearance = "dark";` or `"light"`.
  - The option (`nix/modules/appearance.nix`) sets each desktop's look for new users:
    - Ocimum: Mint-Y-Dark or Mint-Y (GTK and Cinnamon themes);
    - dwm: the same GTK theme and GTK's prefer-dark setting;
    - SonicDE: "TulsiOS (Silver)" based on Silver Dark or Silver Light.
  - Unset (existing systems), each desktop keeps its own default.
  - So someone who leaves the installer dark and picks SonicDE gets a dark SonicDE:
    what the installer showed is what they get.

## Consequences

- One look from the installer to the desktop, chosen once, with one line to change
  later.
- The patch is TulsiOS's to keep. It applies to Calamares 3.4.2; a Calamares update
  that moves the sidebar code fails the build, rather than losing the switch quietly.
- The button's text is English only: Calamares' translations don't have it.

## Verification

- `apps/tulsi-installer` tests: the appearance line for dark and light, an invalid
  value refused; `tulsiosAppearance` read from global storage (missing, or anything
  else, means dark).
- `checks.appearance` (eval): light and dark reach Ocimum's GTK and Cinnamon themes,
  dwm's GTK settings and SonicDE's Silver base; unset keeps today's defaults.
- `checks.live-session`: Calamares starts dark (a page pixel of (27, 31, 28)); a click
  on the sidebar's switch makes it light ((255, 255, 255)), and another click dark
  again. Screenshots of both.
- Still passing: `vm-toplevel`, `ocimum-desktop`, `dwm-session`, `sonic-desktop`,
  `install-dwm`.
