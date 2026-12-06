# ADR 0054: An Unfree section in the Software Center

Status: accepted (2026-12-01).

## Context

- **Unfree software was offered for AI agents only.** tulsid lets a person install an
  unfree package once they accept its licence. The package has to be on
  `tulsi.daemon.unfreeAgents`, which only held agent CLIs (ADR 0023).
- **People ask for proprietary apps.** Chrome, Spotify, Discord, Zoom, VS Code, LM Studio
  and Iron-Jarvis were found only by searching. Installing them failed, because they
  weren't allowed.
- **Featured and the categories offer free software only** (ADRs 0034, 0051).

## Decision

- **A new option, `tulsi.daemon.unfreeApps`**, lists unfree desktop apps. tulsid gets
  `unfreeAgents ++ unfreeApps`, each with the licence from the package's metadata, so
  the licence flow is unchanged:
  - the Software Center shows the licence and asks before installing;
  - an accepted licence is recorded in state.json (`acceptedLicenses`) and allows exactly
    that package;
  - an agent can't accept a licence.
- **An "Unfree" category,** last in the sidebar (`"unfree": true` in `categories.json`):
  - **Its intro** says it is proprietary software, that each app asks for its licence to
    be accepted, and that everything else is free software.
  - **Its rows** are marked "unfree".
  - **The starting list:**
    - browsers: Google Chrome, Microsoft Edge;
    - entertainment and chat: Spotify, Discord, Slack, Zoom;
    - tools: Obsidian, Visual Studio Code, Postman, AnyDesk, Dropbox;
    - AI: LM Studio, Open WebUI, Iron-Jarvis.
- **Steam is not in the list.** It needs the `programs.steam` system module (32-bit
  libraries and udev rules), not just a package. Offering it is a follow-up.
  (Done 2026-12-02: see the addendum.)
- **`checks.ai-agents-index`** enforces both directions:
  - free categories hold only free software;
  - the Unfree category holds only unfree software, each allowed by
    `unfreeAgents`/`unfreeApps`.

## Consequences

- **Free and unfree software stay apart.** The default pages don't change; proprietary
  apps are one click away, labelled, and need a person's consent.
- **Each list has its own job.** `unfreeApps` decides what can be installed;
  `categories.json` decides what is shown. The check keeps them in step.
- **A downstream system can trim `unfreeApps`** to allow less.

## Testing

- **`tests/test_categories.py`:** the `unfree` flag is loaded, and Unfree is the last
  category and the only unfree one.
- **`checks.ai-agents-index`:** both rules, and a deliberately misplaced entry tried
  once to see it fail.
- **`checks.software-center`:** the Unfree page, with a screenshot.

## Addendum (2026-12-02): Steam

- **Steam is on `unfreeApps` and in the Unfree category,** and is installed like the
  others: the licence once, then `state.json`, History and Undo.
- **`tulsi-state.nix` turns its module on.** A small table of packages that need their
  module (`modulePackages`) turns `steam` in the state's packages into
  `programs.steam.enable`.
  - That brings 32-bit graphics, the controllers' udev rules and Steam's runtime.
  - The package isn't added a second time.
  - Accepting Steam's licence also allows the unfree packages the module brings along
    (`licenceCompanions`: `steam-unwrapped`, `steam-run`).
- **Removing Steam turns the module off.**
- **Remote Play's firewall ports stay closed;** the Firewall app allows them.
- **Heroic** (free, GPL-3.0) joins the Games category and Featured, next to Lutris.
- **`checks.steam-state`** evaluates a system with Steam in its state, and without.

## Addendum (2026-12-06): where the proprietary app has no Linux build

Asked for: Telegram, WhatsApp, Discord, X, Zoom, Microsoft Teams, RustDesk, Tailscale
and Zed, as desktop Linux apps.

- **Only Discord and Zoom are proprietary, and both were already in Unfree.**
  Telegram (Internet) and Zed (Development) were already offered too. The others are
  free software, so they go in free categories: Unfree stays unfree-only, as
  `checks.ai-agents-index` enforces and its intro promises.
- **Where there is no official Linux app, a free one in its place:**
  - WhatsApp: **Karere**, an unofficial GTK 4 client (GPL), in Internet; it fits
    "GTK only" (ADR 0067).
  - Microsoft Teams (Microsoft dropped its Linux app in 2022): **Teams for Linux**,
    the maintained unofficial client (GPL), in Internet.
  - X has no desktop app: **X as a web app** on Featured (ADR 0036).
  - Searching "WhatsApp" or "Teams" shows them as Windows equivalents (ADR 0058).
- **RustDesk** (AGPL) gets its own row in Internet; before, only searching
  "TeamViewer" showed it.
- **Tailscale** (BSD) is in System & Utilities, and installs like Steam: `tailscale`
  in the state's packages turns on `services.tailscale` (`modulePackages` in
  `tulsi-state.nix`), so tailscaled runs, and removing it turns it off.
  `tulsi service enable/disable tailscale` sets the same option and wins.
  - **Its interface is Home** for the firewall (ADR 0048): a tailnet is the person's
    own devices, and NetworkManager doesn't manage the interface, so the first-network
    prompt never asks; without this it would be Public, where nothing reaches the
    computer.
- All four packages come from cache.nixos.org, and none brings Qt.
- **`checks.tailscale-state`** (eval): Tailscale in the state turns on tailscaled,
  the package isn't listed twice, `tailscale0` is in the home zone; without it, both
  are off. `checks.ai-agents-index` checks the new rows (they exist, they are free).
