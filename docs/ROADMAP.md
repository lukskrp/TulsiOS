# Roadmap

| Phase | Goal | Exit criteria | Status |
|---|---|---|---|
| 0 | Dev environment | WSL on D:, Nix with flakes, KVM available | done |
| 1 | Repo skeleton + state contract | `nix flake check` green; VM boots Cinnamon; editing `state.json` + rebuild installs a package | done |
| 2 | `tulsid` + CLI + polkit + git-backed state | `tulsi install <pkg>` works in the VM; `tulsi undo` works | done |
| 3 | Ocimum Software Center + GTK3-O | install/uninstall from GUI with progress and undo; GTK3-O used system-wide | done |
| 4 | Declarative browser extensions | store install → notice → adopted into policy (Firefox, Chromium, Chrome, Brave) | done |
| 5 | `tulsi-mcp` (agent interface) | agent request → plan/diff → human approves → applied; config edits | done |
| 5b | Ocimum Assistant | chat window: plain-language request → tulsi-mcp → approve → applied | done |
| 6a | tulsipkgs + TulsiOS cache | flake on tulsipkgs; CI builds TulsiOS-owned packages and pushes them to cache.skarptech.org | done |
| 6b | Ocimum Desktop | hard fork of Cinnamon 6.8 built by tulsipkgs; branding, TulsiOS defaults, Tulsi applets | in progress |
| 7 | Installer ISO + release | Calamares ISO installs TulsiOS (Ocimum & Hyprland offline; COSMIC, KDE, SonicDE & dwm online) | in progress |
| 8 | Road to 1.0 | the 1.0 exit criteria below: real hardware, proven upgrades, trusted releases, security baseline, translations and accessibility, a support promise | 0.7.0 forked Calamares installer (2026-12-18) |

## Phase 3 (done)
- [x] Toolkit decision: GTK 3 via GTK3-O, GUI apps in Python + PyGObject (ADR 0005)
- [x] GTK3-O package (flake input `gtk3-o`) + exported-symbol ABI check (`checks.gtk3-o-abi`)
- [x] GTK3-O grafted system-wide with `system.replaceDependencies` (`ocimum.gtk3o`, ADR 0006)
- [x] Package index of the pinned nixpkgs, built from nixpkgs' own `packages-info.nix` (~137k packages)
- [x] tulsid `Search` / `PackageInfo`; unknown names ("did you mean") and unfree packages refused before rebuild
- [x] `tulsi search`
- [x] Ocimum Software Center: Search / Installed / History, confirm dialog, live progress, Undo
- [x] `checks.software-center` (X11 VM test with screenshots; single libgtk-3 = GTK3-O in the app and in `yad`)
- [x] `scripts/vm-e2e.sh`: Cinnamon processes and the Software Center load GTK3-O; screenshots

Known limits, picked up later:
- Search ranking has no popularity signal, so for "video player" niche players can outrank VLC.
  Add curated "featured"/popular weighting or AppStream data. (Browsing has curated
  categories and All Software A–Z since ADR 0051; search ranking is unchanged.)
- No app icons for most packages (nixpkgs has no icon metadata); a generic icon is shown.
- Nested attributes (e.g. `python3Packages.*`) are not pre-validated; the rebuild still checks them.
- `tulsid` is not restarted on upgrade (`restartIfChanged = false`); new versions start after a reboot.

## Phase 4 (done)
- [x] Design change: adopt store installs instead of a bridge extension (ADR 0007; signing made the bridge impractical)
- [x] `tulsi-extwatch` user service: watches Firefox and Chromium/Chrome/Brave profiles, store installs only
- [x] Notice "Extension will be installed declaratively" with a "Keep it imperative" grace period (remembered)
- [x] polkit action `org.tulsi.extensions`; password-free for active local users (`adopt.withoutPassword`)
- [x] Software Center **Extensions** tab (list + remove)
- [x] `checks.browser-extensions` (non-admin adoption, side-loaded ignored, keep honored, packages still need admin)
- [x] `scripts/vm-e2e.sh`: adoption in Cinnamon with a real rebuild into Firefox policy

Known limits, picked up later:
- The Extensions tab shows extension ids, not names (state.json stores ids only).
- Extensions apply to all users of the machine (policies are system-wide).
- Extensions installed from sources other than the two official stores stay imperative.

## Phase 5 (done): tulsi-mcp
- [x] MCP server (stdio, JSON-RPC, protocol 2024-11-05 … 2025-11-25), 10 tools (docs/MCP.md)
- [x] Mandatory approval: `ocimum-approve` desktop dialog (Reject by default) → MCP elicitation → refuse
- [x] tulsid `GetConfig` / `PlanConfig` / `ApplyConfig`: configuration.nix edits with syntax check, diff,
      rollback on failed rebuild, history and undo (transactions now cover any managed file)
- [x] Tests: 9 protocol unit tests (fake backend), `checks.mcp` VM test (approve, deny, invalid input,
      config edit, failed-rebuild rollback, undo, real dialog), `vm-e2e.sh` agent config edit with a real rebuild

Known limits, picked up later:
- Validation before approval is syntax-only; option/type errors show up in the rebuild (then rolled back).
- Approval cannot stop an agent that also has a shell; see docs/MCP.md.

## Phase 5b (done): Ocimum Assistant
- [x] Chat window (Python/GTK 3): streaming answers, thinking summary in the status line, tool activity,
      Stop, new conversation, example prompts
- [x] Claude provider (`claude-opus-5-5` default; Sonnet/Haiku selectable; effort low/medium/high),
      prompt caching, refusal fallbacks, error mapping; pluggable provider interface
- [x] API key in the keyring (libsecret); falls back to `ANTHROPIC_API_KEY` / `ant auth login`
- [x] Tests: agent loop, MCP client, Markdown, offline SDK integration (local stand-in API server),
      `checks.assistant` VM test (scripted model -> real tulsi-mcp -> tulsid -> state)

Known limits, picked up later:
- No live test against the real Anthropic API in CI (needs a key and costs money); try it with your key.
- Conversations are not saved between sessions.
- Panel applet and global keyboard shortcut come with the Cinnamon fork (Phase 6).

## Phase 6a (done): tulsipkgs and the TulsiOS cache (ADR 0008)
- [x] tulsipkgs, a hard fork of nixpkgs (branch `tulsi-unstable`), is the flake's `nixpkgs` input
- [x] `gtk3-o` and `otk` packaged in tulsipkgs (the `gtk3-o` flake input is gone)
- [x] `tulsi-release.nix` (`built` / `curated`) and `check-upstream.sh`; `tulsi-build` and daily `tulsi-sync` workflows
- [x] Attic deployment files for cache.skarptech.org (SkarpTech_Website `deploy/attic/`); `tulsi.cache` module
- [x] Cache server running; CI secrets set; `tulsi.cache.publicKey` filled in
- [x] A clean machine downloads Cinnamon from the TulsiOS cache instead of building it
      (an Ocimum Desktop install on a ThinkCentre E72, online)

## Phase 6b (in progress): Ocimum Desktop
- [x] `lukskrp/ocimum-desktop` branch `ocimum`: hard fork of Cinnamon 6.8.0 with session name, logo,
      System Info and pinned Software Center / Assistant
- [x] The whole Cinnamon 6.8 suite built by tulsipkgs; `cinnamon` PAM service for the 6.8 screen locker
- [x] `ocimum.desktop`: Mint-Y-Dark, Tulsi Leaf wallpaper, TulsiOS start button (colour, or white
      for dark panels), Super+A opens the Assistant; `checks.ocimum-desktop`
- [ ] Panel applet for the Assistant; TulsiOS default panel layout
- [x] Brave Origin comes with the desktop (also on the live USB): installed, the default browser,
      and in the panel's launchers (Files, Brave Origin, Terminal) for new users
      (`ocimum.desktop.browser`, `ocimum.desktop.panelLaunchers`); `checks.ocimum-desktop`
- [x] Background daemon on OTK (OTK 1 API: monitor list model, connector, `gtk_disable_portals()`);
      Ocimum is X11-only; `checks.ocimum-desktop` checks the painted wallpaper colour live
- [x] OSK core (ADR 0009): GTK 4.24's render nodes, `.node` format, textures and Cairo renderer as
      `libosk-3` (`osk-3.0`, `Osk-3.0`); GTK 4's GSK tests pass with the Cairo renderer
- [x] OSK: `GtkSnapshot` and the widget `snapshot` vfunc (OTK 2, `libotk-3.so.1`),
      `OTK_RENDERER=legacy|cairo|gl`; GTK 3's suites give identical results with both renderers
- [x] XLibre 25.1.11 is the X server (tulsipkgs' `xorg-server`), with XLibre's forks of every
      `xf86-*` driver; `checks.ocimum-desktop` checks the session runs on XLibre's server and drivers
- [x] Login screen (ADR 0010): greetd + the Ocimum Greeter (OTK) on XLibre, X servers run as
      the user; no LightDM/SDDM/GDM; `checks.greeter-login` logs in through it
- [x] TulsiOS boots the newest stable kernel (`linuxPackages_latest`, 7.3.4) with redistributable
      firmware (`nix/modules/kernel.nix`); LTS via `boot.kernelPackages = pkgs.linuxPackages`
- [x] Starah (ADR 0011, `~/Starah`): levels of privilege for agents; the Assistant's tulsi-mcp runs as
      the sandboxed agent `assistant`; first-login setup window; `checks.starah-setup`
- [x] Starah learns rules, optionally (ADR 0070): Allow Always / Deny Always with a scope,
      Learned Rules with Forget, off by default
- [ ] Starah: a local A2A broker (agents reach each other only through Starah, asked
      the first time, learnable) (ADR 0070, planned)
- [ ] Starah Gate (ADR 0070, planned): paired machines' agents (e.g. on a NAS) as Starah
      principals, reaching only exposed MCP tools, A2A, shared folders and sandboxed
      commands; `starah-peer` OCI image; a Connections page
- [ ] Starah: Landlock/network rules per agent, panel indicator for requests
- [x] AI agent CLIs (ADR 0012): tulsipkgs fast-tracks free ones (`tulsi-agents.yml`, PR per release);
      proprietary ones install after a person accepts their licence in the Software Center
- [x] Install the TulsiOS way (ADR 0013): `apt`/`dnf`/… shims, downloaded packages and foreign
      binaries open `tulsi-adopt`; the Assistant packages unpackaged software as a local package
      (`tulsi/pkgs/<name>`), a person approves, Undo removes it; `checks.adopt`, `checks.local-package-eval`
- [ ] Share local packages back to tulsipkgs (opt-in)
- [x] Find the package first (ADR 0018, milestone 1): tulsid `Match` (curated names and
      services, other distributions' naming rules, `pip`/`npm`/… package sets, the program
      index from nix-index-database), `tulsi-inspect` (`tulsi inspect`: .deb/.rpm metadata,
      programs inside), `pip`/`npm -g`/`cargo`/`gem`/`go`/`flatpak` install shims, extension
      store links ("Add by Link", `tulsi-adopt --url`); `checks.adopt`
- [x] Recipes (ADR 0018, milestone 2): `tulsi-recipes` (`tulsi recipe plan|build|install`)
      packages AppImages, prebuilt programs (.deb, .rpm, tar, zip) and CMake/Meson/autotools/
      make/Cargo/Go source without a model, fixing missing libraries, build dependencies and
      dependency hashes itself, and tries the result in a bubblewrap sandbox; the popup's
      Recipe-or-Assistant choice, remembered (`~/.config/tulsi/packaging.json`, also in
      Starah's window); kept downloads (state.json `keepSources`, `tulsi keep-source`);
      `checks.adopt`, `checks.local-package-eval`
- [ ] Recipes: fonts, Qt applications (`wrapQtAppsHook`), Python projects
- [x] Install wizard (ADR 0018, milestone 3): step-by-step `tulsi-adopt` (What it is, In
      TulsiOS, How to package it, Details, Build and try, Install; opens on the matches when
      there are any); "Install from a File or Link…" in the Software Center; `checks.adopt`
      walks it by keyboard to an install
- [x] Nix Editor (ADR 0019): `ocimum-nix-editor` with nixd (completion, hover, problems,
      offline against the pinned nixpkgs), TulsiOS's local-package rules, and a Nix guide
      written for TulsiOS beside the file; "Edit It Yourself" opens a failed Recipe's draft,
      with Build and Try and Install (`tulsi recipe check|build-draft|ops`);
      `checks.nix-editor`, `checks.nix-guide`, `checks.adopt`
- [ ] tulsi-index-database-xx: TulsiOS's own program index (packages' main programs,
      nix-index-database with a weekly PR, a hand-kept list); shelved for now
- [x] Reversible changes don't ask (ADR 0014): `org.tulsi.apply` (rollback undoes it) vs
      `org.tulsi.configure` (accounts, boot, scripts, local packages; `configuration.nix` edits
      are checked by `tulsi_state::unreversible_settings`); the Assistant's agent defaults to
      level 2; tulsi-mcp receipts; the Assistant's receipt line with Undo and claim check
- [x] Undo any change (ADR 0015): `UndoChange`/`PlanUndo` (state.json by meaning,
      configuration.nix three-way with a conflict refusal), `Tulsi-By` records who; History page
      rows with Undo and "by the Assistant", `tulsi undo ID`, tulsi-mcp `undo_change`
- [ ] Greeter: several monitors, user list with avatars, accessibility (screen reader, on-screen keyboard)
- [x] `cinnamon-session-quit` works: tulsipkgs' cinnamon-session wraps its typelibs; `otk`
      propagates `graphene`, so Python OTK apps need only `otk`
- [ ] OSK: GSK's GL renderer on X11
- [x] Package Velocitty, or choose the default terminal for good (ADR 0068: Velocitty, as in Linux Mint 27)

Known limits:
- Super+Space stays Cinnamon's keyboard-layout switcher, so the Assistant uses Super+A.
- Cinnamon no longer uses GTK 4, but upstream `ibus` (its GTK 4 input-method module) still
  brings `gtk4` into the desktop closure, and `xapp` brings the GTK 3 `gtk-layer-shell`.
- No Wayland session: Ocimum runs on X11, served by XLibre (ADR 0009).
- `tigervnc` (and Xvfb in build sandboxes) still use Xorg 21.1, as `xorg-server-xorg` in tulsipkgs.

## Phase 7 (in progress): installer, ISO, release (ADR 0016)
- [x] `tulsi.desktop.session = "ocimum" | "dwm"`; only the chosen desktop is installed
- [x] dwm 6.8 + systray patch (ported), TulsiOS `config.h` (Super, Super+A/S); XDG autostart,
      polkit agent, dunst, nm-applet, slstatus, GTK theme; `checks.dwm-session`
- [x] `nix/hosts/desktop` for installed machines; one flake template for tulsid and the installer
- [x] `tulsi-install-system` (`apps/tulsi-installer`): validated answers -> system flake ->
      `nixos-install --flake`, offline (`tulsi.installer.offlineSystems`, `nix/lib/install-closure.nix`,
      `nix/lib/offline-rebuild-inputs.nix`)
- [x] Calamares: `calamares-tulsios-extensions` (desktop page, `tulsios` job, branding, slideshow)
- [x] Calamares hard fork (`lukskrp/calamares`, branch `tulsios-ui`, ADR 0073): per-item
      icons, checkable Extra software (none/one/several), exclusive media-player pair,
      GTK-only greys out Qt extras; boot splash exact-fit (800×600 BIOS, 1920×1080 GRUB);
      `checks.calamares-pages` drives the choice pages in a VM
- [x] `checks.install-dwm`, `checks.install-ocimum`: empty disk -> offline install -> boots, greeter
      login, `/etc/nixos` evaluates to the running system
- [x] Live ISO `nixosConfigurations.tulsi-iso` (hybrid ISO = the dd image), artwork (boot menus);
      `checks.live-session`, `checks.install-iso-references`, `checks.iso-boot`
- [ ] Calamares run by hand in QEMU (BIOS and UEFI), Hyper-V Gen 2 and one bare-metal machine
- [ ] Artwork package of its own for the desktops (boot menus already use TulsiOS's
      vendored leaf/logo from `data/`, ADR 0073), dwm wallpaper
- [x] Upgrades (ADR 0017): installed flakes follow `stable`, pinned offline at install;
      `tulsi upgrade [--check]`, tulsid `CheckUpgrade`/`Upgrade` (undoable), daily
      notification, Software Center Updates page; `VERSION`; `docs/RELEASING.md`
- [ ] Create the `stable` branch; a real upgrade over the network, checked by hand
- [x] Live ISO boot hang under UEFI (2026-11-20): Plymouth raced the graphics driver's
      takeover from the firmware framebuffer and stopped forwarding the console it
      redirects, stalling systemd. The ISO has no boot splash now (boot messages show)
- [ ] Release v0.1.0: ISO + SHA-256 on GitHub Releases

### SonicDE, the third desktop (ADR 0020)
- [x] tulsipkgs `sonicPackages` (`pkgs/sonic`): the whole Sonic stack (Frameworks 6.31.0.x,
      Plasma 6.8.2, apps 26.08.3) on nixpkgs' KDE recipes; sonic-win, Silver, SonicLogging/Ipc
- [x] `sonic.desktop` module, `tulsi.desktop.session = "sonic"`: XLibre, Ocimum Greeter,
      Ecco / Sonic Terminal / System Monitor / Screenies, TulsiOS apps, Brave Origin;
      look-and-feel "TulsiOS (Silver)" (wallpaper, start button, pinned apps), Super+A;
      `kdePackages` is Sonic's set on SonicDE machines
- [x] Calamares: third desktop item (online only); `tulsios-online` job refuses before
      partitioning when the cache does not answer
- [x] `checks.sonic-desktop`
- [x] `checks.install-sonic`: install from a cache node (Harmonia); the refusal without one is covered by the installer's unit tests (`test_online_job.py`)
- [ ] The release pipeline pushes the SonicDE closure and popular Sonic-built KDE apps to the cache
- [ ] QXLibre (Qt's XLibre platform plugin); the splash screen's D-Bus timeout at login

### Themes from palettes (ADR 0021)
- [x] `tulsi-theme`: Omarchy's `colors.toml` → Mint-Y (GTK 3 + Cinnamon, recoloured and
      compiled at switch time), Mint-Y icon colour, GNOME Terminal profile, background;
      per person, no rebuild; undo back to the desktop's own look
- [x] Ten stock palettes (Tulsi Leaf + nine MIT schemes), credited; no Omarchy wallpapers
- [x] The rest of Omarchy's freely licensed themes (12 more, MIT or CC0, at acfaaa5;
      Vantablack as Pitch Black); Ristretto, Lumon, Anduril BlueChip left out; Tulsi Leaf
      stays the default and is listed first
- [x] Themes app (`ocimum-themes`): cards, Dark/Light, backgrounds, credits, Install from Git
      (data only: colours, images, text)
- [x] tulsi-mcp `list_themes`, `set_theme`, `undo_theme`; `checks.ocimum-themes-vm`
- [ ] Licensed, credited backgrounds for the stock themes
- [ ] SonicDE: `checks.sonic-desktop` switches a palette (the colour scheme writer is done)
- [x] dwm: TulsiOS' colour patch reloads dwm's colours on `xrdb -merge` (bars, borders,
      tray, dmenu); st's patch takes the terminal colours; GTK settings and the wallpaper
      survive login; `checks.dwm-session` switches a palette and back

### Agent skills (ADR 0022)
- [x] `tulsios`, `tulsios-make-theme`, `tulsios-diagnose-crash` skills and a shared AGENTS.md
- [x] `tulsi.agentSkills`: linked into coding-agent CLIs at login, never over a person's files;
      `checks.agent-skills`
- [x] The `tulsios` skill covers every kind of change: the right scope (`nix run`/`nix shell`,
      dev shells, `tulsi install`, services, `tulsi config` for other settings, Recipes),
      approval and refusals, undo, pip/npm, upgrades, tulsi-mcp; `tulsi config` added to the
      CLI; `checks.agent-skills-commands` keeps the skills' commands real

### AI onboarding (ADR 0023)
- [x] Software Center "AI Agents" page: agent CLIs, agent IDEs and local runners (Ollama,
      llama.cpp) from a curated list (`ai-agents.json`), installed like any package;
      `--page ai`; `checks.ai-agents-index` keeps the list in the package index
- [x] `tulsi-ai-check`: hardware → which model size classes fit, where and how fast;
      `tulsi-terminal` opens it in the desktop's own terminal
- [x] The "AI Agents" launcher: Ocimum's desktop, SonicDE's panel, every menu; dwm
      Super+Shift+A
- [ ] Translations of the launcher (ADR 0024: `po/`, 78 languages listed; `.po` files to come)
- [ ] The Software Center's own strings marked for gettext

### Disk, agents in terminals, home folder history (ADRs 0025-0027)
- [x] Weekly cleanup: system versions older than 30 days (the newest 10 kept), `nix-store --gc`,
      store optimisation, 10 boot entries, journal capped at 1 GB; `checks.cleanup`
- [x] Coding agents started in a terminal change the system as their own Starah accounts
      (recognised by their environment variables, or `TULSI_AGENT`); people's approvals are
      no longer remembered; `checks.agent-gating`
- [x] Step 2 (ADR 0028): agent CLIs installed through TulsiOS start under Starah
      (`starah run --interactive`: a terminal, the project folder through an idmapped mount,
      their own home with TulsiOS' skills, API keys); "May use my whole home folder" per agent
      in Agent Privileges, explained in the Welcome window
- [x] The TulsiOS Wiki, offline (`docs/wiki` → HTML, app menu, `tulsi-wiki`): AI agents and
      Starah (with the warning about agents installed outside TulsiOS), file history, disk space
- [x] btrfs by default; opt-in snapshots of /home from the Welcome window; File History
      (restore, Free Space Now, right-click "Previous Versions…"); the trash empties after
      30 days; `checks.home-snapshots`

### Standing out: trust, safety, trying, switching (ADRs 0055-0058)
- [x] Agent Activity (ADR 0055): every agent change with who approved it (Starah's
      `Record`) and an Undo; pre/post snapshots of /home around agent sessions, with the
      files each changed and Put Back; `checks.agent-activity`
- [x] Safe upgrades (ADR 0056): upgrades at the next restart, kept by a health check
      (failed services, login screen, network, sound and graphics devices) or undone;
      `tulsi upgrade --now`; `checks.safe-upgrade` (systemd-boot)
- [x] Try before install (ADR 0057): `mainProgram` in the index, a Try button,
      `tulsi-try` (nothing installed); `checks.software-center`
- [x] Coming from Windows (ADR 0058): Bring Your Things (files, bookmarks), the Welcome
      page, "Instead of…" in search, os-prober on the ISO for Install alongside, a wiki
      page; `checks.windows-import`
- [x] Weekly upkeep (ADR 0059): `scripts/upkeep.sh` updates the engines
      (`ci/tulsi/engines.txt`, update scripts + GPU-free smoke tests), builds TulsiOS
      against the newest tulsipkgs, lists catalogues due for a review; `docs/MAINTAINING.md`
- [ ] Windows on its own EFI partition: a systemd-boot entry for it
- [ ] A diff of a changed text file in Agent Activity

Known limits:
- The Calamares GUI's choice pages are covered by `checks.calamares-pages` (keyboard-driven
  VM test with screenshots, trimmed sequence); a full GUI run through partitioning is not
  covered — its install job is (`tulsi-install-system`, `checks.install-*`).

## Road to 1.0

1.0 is a promise to people who are not developers: TulsiOS installs on their hardware,
upgrades without breaking, can be undone, speaks their language, and is supported for a
stated time. So it's mostly hardening, not more features.

### 1.0 exit criteria
- [ ] **Real hardware:** a matrix of at least 8 machines passes the hand-install checklist
      in [TESTING.md](TESTING.md) on all three desktops.
      - Machines: Intel, AMD and NVIDIA desktops; 2–3 laptops, one with Broadcom or
        Realtek Wi-Fi; one HiDPI; one old BIOS-only.
      - This covers Phase 7's open "Calamares run by hand" item.
- [ ] **Upgrades proven:**
      - every release upgrades from the previous one over the network;
      - `tulsi undo` takes it back;
      - CI installs the previous tag's system, upgrades it to HEAD and boots it.
      - This covers Phase 7's open "a real upgrade over the network" item.
- [ ] **Release engineering:**
      - **CI:** green on GitHub, or a self-hosted runner, for every release commit.
      - **The ISO:** on a durable host, with a signed `SHA256SUMS` (key documented in
        RELEASING.md).
      - **Releasing:** scripted (cache pushes, extras sizes, ISO, notes) instead of hand
        steps; the Attic cache backed up.
- [ ] **Security baseline:**
      - a tested LUKS option in the installer;
      - a written policy for how fast upstream security fixes reach `stable`, using point
        releases (0.x.y);
      - [x] Secure Boot supported, or documented as off (ADR 0063: own keys, from Drivers);
      - Starah's sandbox matches its docs (Phase 6b: "Landlock/network rules per agent").
- [ ] **Everyone can use it:**
      - **Translations:** the installer, the greeter, the Welcome window and the core TulsiOS
        apps, in about 10 languages (ADR 0024's `po/`; "The Software Center's own strings
        marked for gettext").
      - **Accessibility:** Orca and the on-screen keyboard from the greeter on (Phase 6b's
        greeter accessibility item).
      - **HiDPI:** scaling decided and working on X11.
- [ ] **Support promise:**
      - written down: how long a release gets fixes;
      - what stays stable: the `tulsi` CLI, `state.json` (ADR 0002), upgrades from the
        previous release;
      - issue templates on GitHub (Issues are already on), and "Report a problem" in the
        Wiki and the Welcome window.
- [ ] **Polish and legal:**
      - own artwork with licensed, credited backgrounds (Phase 7's artwork item, the
        themes' backgrounds item);
      - a licence check across the ISO (unfree software only opt-in);
      - no Mint or KDE trademarks in the branding;
      - a Wiki page for every TulsiOS app.

### Milestones
Each one is a release people can test.
- [x] **0.2.0** (2026-11-30): features complete enough to test widely.
- [x] **0.3.0** (2026-12-02):
      - from testing 0.2.0: browsing the Software Center by category and A–Z (ADR 0051),
        and Open With Starah from the file manager (ADR 0052);
      - the Local AI category (Strata, Basalt, Radiance and more) and Iron-Jarvis
        (ADR 0053); the Unfree section (ADR 0054);
      - Agent Activity (ADR 0055), safe upgrades (ADR 0056), Try before install
        (ADR 0057), Coming from Windows (ADR 0058), the weekly upkeep (ADR 0059);
      - twelve more Omarchy themes, a partition editor and a calculator on every desktop;
      - CI green with the split groups.
- [ ] **0.3.x "Real hardware"** (carried over from 0.3):
      - the hardware matrix and hand-install checklist ([TESTING.md](TESTING.md)) filled in;
      - fix what breaks, laptops first (suspend, keys, touchpad, Wi-Fi);
      - the first network upgrade by hand (0.2 → 0.3). The 0.1.0 → 0.2.0 upgrade from the
        terminal already worked on a real machine (an ASUS desktop, 2026-11-30);
      - the upgrade-from-the-previous-release check;
      - FreeToken (it needs PyTorch with CUDA in the cache).
- [x] **0.4.0** (2026-12-02), an update for installed machines (no new ISO):
      - Windows Box (ADR 0060): a real Windows for the programs Bottles can't run;
      - Express (ADR 0061): the newest agents and tools right away, in ~/Express;
      - Steam (Unfree, turning on `programs.steam`) and Heroic in the Software Center;
      - Starah: read-only home folders in sessions, a Setup window for small screens.
- [x] **0.5.0** (2026-12-16), what was done after 0.4.0, with a new ISO:
      - [x] compressed swap in RAM (zram), opt-in: an installer page or one line (ADR 0062);
      - [x] the Secure Boot decision: own keys, opt-in from Drivers (ADR 0063);
      - the home system (ADR 0064): software just for one person, from Arch Linux and
        the AUR, in ~/.local/system:
        - [x] milestone 1: `tulsi home` (pacman in rootless namespaces, AUR PKGBUILDs,
          menu and PATH exports, a snapshot before every change);
        - [x] milestone 2: "Just for me" in the install wizard, the My Home System page
          and Arch/AUR search results in the Software Center, PKGBUILD review (built
          exactly as looked at), weekly update notices;
        - [x] milestone 3: .deb and .rpm files turned into Arch packages, their
          libraries found in Arch (`pacman -F`);
      - [x] one toolkit family (ADR 0065): the installer's "Toolkit" page (GTK only
        on Ocimum and dwm, Qt only on SonicDE), Qt/GTK marks in the Software Center,
        Lunduke Video as an extra, Ladybird (alpha) featured, Brave instead of Firefox
        on every desktop;
      - [x] GTK only, not Qt only (ADR 0067): measured, SonicDE can't keep to Qt (Qt
        and KDE bring GTK along), so it stays hybrid; the Toolkit page's choice is
        "GTK only" for Ocimum and dwm, refused with SonicDE, and
        `checks.gtk-only-closure` keeps Ocimum's GTK-only install free of Qt;
      - [x] Linux Mint 27's apps on Ocimum (ADR 0068): Clockenstein (the panel
        calendar works again), Velocitty, Unfold and Xenity instead of GNOME Calendar,
        GNOME Terminal, File Roller; no Evolution Data Server;
      - [x] chat, meetings, remote desktop and Tailscale (ADR 0054, second addendum):
        Karere (WhatsApp), Teams for Linux, RustDesk, X as a web app; Tailscale from
        the Software Center turns on tailscaled, its interface a Home network;
      - [x] dark or light in the installer (ADR 0069): Calamares starts dark, a switch
        in its sidebar (a TulsiOS patch, no fork), and `tulsi.appearance` gives the
        installed desktop the same look (Mint-Y/Mint-Y-Dark, Silver Light/Dark);
      - [x] a Qt Software Center for SonicDE (ADR 0066), PySide6 and Kirigami over a core
        shared with the GTK one:
        - [x] milestone 1: the main window (browsing, search, installed, extensions,
          updates, history, the change flow and its dialogs);
        - [x] milestone 2: AI Agents, Express, My Home System, Try, Approve;
        - [x] milestone 3: the install wizard ("Install the TulsiOS Way"); SonicDE
          now gets only the Qt one;
- [ ] **0.6 "Trust":**
      - signed checksums and a hosted ISO;
      - a scripted release pipeline;
      - a tested LUKS install;
      - the security-update policy and its first point release;
      - cache backups.
- [ ] **0.7 "Everyone":**
      - gettext across the apps;
      - about 10 languages, the installer first;
      - Orca and the on-screen keyboard at the greeter;
      - HiDPI.
- [ ] **0.8 "Feature freeze":** finish or drop the open items above, then no new apps.
      The open items are:
      - the Assistant's panel applet;
      - Recipes for fonts, Qt and Python;
      - QXLibre and the Sonic splash timeout;
      - the greeter on several monitors;
      - the program index;
      - sharing local packages back.
- [ ] **0.9, betas and release candidates:**
      - public testers, with issue templates;
      - bug fixes only;
      - the support policy published.
- [ ] **1.0:** every exit criterion met, and a release candidate unchanged for about two
      weeks of testing.
