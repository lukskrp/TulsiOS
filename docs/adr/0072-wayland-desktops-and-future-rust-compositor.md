# ADR 0072: Native Wayland Desktops, XLibre Pin, and Future Rust Compositor

- **Status:** Accepted (TulsiOS 0.6.0)
- **Date:** 2026-12-17
- **Updates:** ADR 0009 (GTK3-O / OTK), ADR 0016 (Desktops & Installer), ADR 0020 (SonicDE)

## Context

Through TulsiOS 0.5.0, every TulsiOS desktop ran on X11 via XLibre (`xlibre-xserver 25.1.11`), and we explored a Linux-first C17 hard fork (`xstans`) to modernize X11 with atomic KMS, native compositing, HDR, fractional scaling, and capability-based isolation. Two practical realities shaped TulsiOS 0.6.0:

1. Upstream XLibre offered zero collaboration or outreach, and maintaining a full C17 display server fork (`xstans`, shelved cleanly at `v1.0.3` on `origin/xstans`) is too costly on current development hardware before TulsiOS 1.0.
2. Meanwhile, Cinnamon 6.8 (our Ocimum Desktop base), Hyprland `0.57.2`, System76's Rust/Smithay COSMIC DE `1.11.0`, and upstream KDE Plasma `6.8.3` all provide mature native Wayland sessions with HiDPI fractional scaling, atomic KMS, zero tearing, and XWayland fallback for legacy apps.

## Decision

1. **Native Wayland becomes the primary display architecture of TulsiOS 0.6.0**, spanning four flagship desktops:
   - **Ocimum Desktop (Wayland, default, offline on ISO):** Cinnamon `6.8.0-ocimum.8` (`-Dwayland=true`, `cinnamon-wayland`, in-tree `bg-wayland.c` via `gtk4` + `gtk4-layer-shell`, zero Qt, zero XLibre).
   - **Hyprland `0.57.2` (Wayland tiling, offline on ISO):** Native Lua config (`hyprland.lua`), Waybar, `fuzzel`, `swaybg`, `mako`, `hyprlock`, `velocitty`, live `tulsi-theme` support, zero XLibre.
   - **COSMIC DE `1.11.0` (Rust/Smithay, online-cached):** Unpatched upstream `cosmic-comp` + `cosmic-panel` via `ocimum-greeter`, zero XLibre.
   - **KDE Plasma `6.8.3` (Wayland, online-cached):** Upstream `kwin_wayland` + `plasmashell` via `ocimum-greeter` (no SDDM), paired with TulsiOS's native Qt/Kirigami Software Center (ADR 0066), zero XLibre.

2. **Dual-mode Wayland greeter (`ocimum-greeter` inside `cage` on VT1):**
   - Runs TulsiOS's GTK3-O / OTK greeter natively on Wayland (`GDK_BACKEND=wayland`) with zero X server on VT1.
   - Launches `wayland-sessions/*.desktop` via `ocimum-wayland-session` and only builds `ocimum-x-session` (XLibre) when `services.xserver.enable` is true.

3. **Keep GTK3-O / OTK for TulsiOS's own apps:**
   - OTK already compiles native Wayland support (`otk-wayland-3.0` / `odk-wayland-3.0`), so `ocimum-greeter`, `ocimum-software-center`, `ocimum-assistant`, `ocimum-themes`, `tulsi-drivers-app`, and `velocitty` run natively on Wayland without XWayland.
   - `checks.gtk-only-closure` remains 100% Qt-free for Ocimum Wayland.

4. **Preserve optional online XLibre sessions (`sonic` and `dwm`) and pin `xlibre-xserver` at `25.1.11`:**
   - `origin/xlibre` preserves the clean TulsiOS `0.5.0` XLibre checkpoint (`e0a8c2b`).
   - `SonicDE` and `dwm` remain installable online (`tulsios-online` via `sonic-cache` and `dwm-cache`) as secondary X11 options.
   - `tulsipkgs` keeps `xlibre-xserver` pinned at **`25.1.11`**, which retains full `modesetting` `TearFree` support enabled by default (`OPTION_TEARFREE` default `TRUE`), avoiding upstream regressions without maintaining a custom XLibre patchset.

5. **Future display-server path:**
   - `xstans` (`v1.0.3`) remains archived on `origin/xstans`. Any future TulsiOS-native display server or compositor effort should be evaluated in **Rust (Smithay / Wayland)** rather than legacy C17 Xorg internals.

6. **Hyprland runs Omarchy's shell and defaults (added 2026-12-19, extended 2026-12-20):**
   - Omarchy is the Hyprland distribution people arrive from, so the session now runs the real Omarchy shell on Quickshell: its bar, dock, menus, notifications, lock, idle, OSD and polkit agent, with Omarchy's own keybindings (`Super+Space` menu, `Super+K` keybindings, `Super+Escape` system, `Super+Tab` workspaces, `Super+M` dock, media keys), Left Alt + Right Alt layout switching, and Omarchy's theme engine.
   - Omarchy is vendored under `data/omarchy` (MIT) and adapted at build time (`data/omarchy/adapt.sh`); its scripts are patched for NixOS paths. The desktop themes TulsiOS already integrated are exposed to Omarchy's theme switcher, and the Hyprland session takes its colours, GTK settings and wallpaper from Omarchy's theme state. `tulsi-theme` stays for the other desktops.
   - Qt comes into the Hyprland session for Quickshell; the GTK-only promise does not cover the Omarchy-style Hyprland session.
   - TulsiOS keeps its own apps' shortcuts (`Super+A` Assistant, `Super+S` Software Center) and its PAM-backed lock through Omarchy's lock plugin.
   - The menu's Arch-specific rows are ported (`data/omarchy/menu-port.py`): software installs and removals open the Software Center, the update row opens its updates page, Windows VM rows open Windows Box, and Omarchy release/setup rows that would rewrite the NixOS system (channels, preinstalls, firmware, config refreshes, PAM/sudo security, DNS, region editions) are hidden.
   - Calamares shows Omarchy's mark beside Hyprland's and says "Omarchy defaults are included".

## Consequences

- The live ISO drops XLibre from the default boot and keeps the offline footprint lean (Ocimum Wayland + Hyprland only), while offering 6 total desktops in Calamares (2 offline Wayland, 2 online Wayland, 2 optional online X11/XLibre).
- Omarchy's shell and defaults (MIT, (c) David Heinemeier Hansson) are vendored and adapted for the Hyprland session, and its icon is used in the installer: Omarchy's LICENSE stays in `data/omarchy/`, the themes are credited in `apps/ocimum-themes/THIRD_PARTY.md`, and the installer icons in their `CREDITS.md`. Quickshell, the Qt shell host, is LGPL-3.0-only.
- Night Light (`ADR 0043`) continues working natively on Ocimum Wayland via `csd-color` -> `org.cinnamon.Muffin.DisplayConfig.SetCrtcGamma` -> KMS `GAMMA_LUT`.
