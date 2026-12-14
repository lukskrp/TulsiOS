# ADR 0072: Side-by-Side `xstans` Display Server Evaluation & Coexistence

Status: accepted (2026-12-14)

## Context

ADR 0009 moved TulsiOS onto XLibre (`xlibre-xserver`) and documented two remaining
display-stack gaps: no native per-output fractional scaling protocol and no
runtime capability broker for default cross-client isolation (including Starah
AI agents). `xstans` (`github.com/lukskrp/xstans`) is a Linux-only hard fork of
XLibre that statically links DRM/KMS `modesetting` + `glamor_egl` + native
`libinput`, ships `XSTANS-DISPLAY` v1.0 (1/120 fixed-point per-output fractional
scaling & HDR/color control), and enforces default-deny cross-client isolation
through the `xstans-cap` Rust `staticlib` + `XSTANS-CAP` v1.0 opt-in bus.

## Decision

- **Side-by-side packaging in `tulsipkgs`:** `pkgs.xstans` builds with
  `-Dxorg_compat_symlink=false` and installs `bin/xstans`, `bin/xstans-headless`,
  `bin/xstans-ctl`, `bin/xstans-starah-bridge`, `include/xstans/*.h`,
  `lib/pkgconfig/xstans.pc`, and `xstans`-namespaced manpages. It coexists in the
  same Nix profile as `pkgs.xlibre-xserver` with zero file collisions.
- **Opt-in NixOS toggle (`tulsi.display.server`):** `nix/modules/display-server.nix`
  introduces `tulsi.display.server = "xlibre" | "xstans"`. Production TulsiOS
  keeps `"xlibre"` as the default during Phase 5 evaluation. Selecting `"xstans"`
  switches `ocimum.greeter` and `ocimum-x-session` to `bin/xstans`, generates
  `/etc/xstans/cap-policy.conf` (matching `/system.slice/starah-` first so Starah
  agents always go through `XSTANS_CAP_ASK`), and runs `xstans-starah-bridge.service`.
- **`GTK3-O` `XSTANS-DISPLAY` scaling (`tulsipkgs`):** `pkgs.gtk3-o` includes an
  ABI-preserving patch (`gdk/x11/gdkxstans-x11.{h,c}`, verified by `gtk3-o.abiCheck`
  with 0 added/removed symbols and 0 runtime `xstans` references) that queries
  `XSTANS-DISPLAY` `ListOutputs` when running on `xstans` and is a no-op on XLibre.

## Consequences

- Existing TulsiOS installations and XLibre tests are unaffected unless
  `tulsi.display.server = "xstans"` is enabled.
- TulsiOS 1.0 promotion to `tulsi.display.server = "xstans"` by default becomes a
  single-line default flip once KVM VM tests (`dwm` + `ocimum-desktop`) and
  benchmarks confirm readiness, while users retain the option to switch back to
  `"xlibre"` side-by-side at any time.
