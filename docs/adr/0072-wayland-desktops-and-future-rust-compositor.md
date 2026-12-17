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

## Consequences

- The live ISO drops XLibre from the default boot and keeps the offline footprint lean (Ocimum Wayland + Hyprland only), while offering 6 total desktops in Calamares (2 offline Wayland, 2 online Wayland, 2 optional online X11/XLibre).
- Night Light (`ADR 0043`) continues working natively on Ocimum Wayland via `csd-color` -> `org.cinnamon.Muffin.DisplayConfig.SetCrtcGamma` -> KMS `GAMMA_LUT`.
