# ADR 0046: GIMP with Photoshop's layout, as an installer extra

Status: accepted (2026-11-27). Amends ADR 0032 (the installer's "Extra software"
page) and ADR 0034 (the Featured page).

## Context

GIMP is the photo editor on the Software Center's Featured page, but people
coming from Photoshop bounce off it: its tools are in GIMP's order, its
shortcuts are GIMP's (not V, Ctrl+J, Ctrl+T), and its panels sit where GIMP
puts them. PhotoGIMP (Diolinux, GPL-3.0-or-later) is a config set for GIMP 3
that rearranges all three to Photoshop's, with a Photoshop-like splash screen.
It is not a program: upstream installs it by copying its `.config/GIMP/3.0`
set into the config dir GIMP reports. TulsiOS ships GIMP 3 (3.2.8), which is
what PhotoGIMP targets, and GIMP 3 is the best-supported line anyway.

## Decision

- **One GIMP everywhere:** the overlay (`nix/overlays/default.nix`) wraps
  `gimp` with `--run ${photogimp}/share/photogimp/seed-photogimp`
  (`nix/packages/photogimp.nix`, pinned to upstream master with GIMP 3.2
  support). On first launch the seed copies PhotoGIMP into the person's GIMP
  config (backing up what was there, as upstream does) and leaves a marker;
  afterwards it does nothing, so a person's own layout is never touched again.
- **The installer's "Extra software" page** offers GIMP unticked, next to
  Xournal++. Ticked, `gimp` goes into `state.json`'s packages (an ordinary
  Software Center package, removable later). It needs the TulsiOS cache
  (`tulsios-online` checks it); `extras-cache` holds it.
- **Featured and donations:** the Featured page's GIMP blurb says it comes
  with Photoshop's layout and shortcuts, and `donations.json` links GIMP's
  donation page next to Install/Remove.

## Consequences

- Everyone who installs GIMP — from the installer or the Software Center —
  gets the same Photoshop-like editor on first launch. Existing GIMP users
  keep their layout unless they delete their config and let it seed again.
- GIMP is a large download with its libraries; ticking it needs the cache, as
  do the other large extras. If the cache lacks the release's GIMP, the
  install compiles it, which takes hours. Push `extras-cache` before
  publishing an ISO.
- Upstream PhotoGIMP moves on its own schedule. The pin is a commit, like
  Ocimum: bump `rev` and `hash` in `photogimp.nix` to follow it.

## Verification

- **Installer tests:** GIMP ticked lands in `state.json`; the online check
  names it without the cache and passes with it.
- **Index check:** Featured's `gimp` exists and is free; the donation link
  resolves for `gimp` and for nothing else new.
- **VM test `checks.default-apps`:** GIMP starts on a plain session, its
  window opens (screenshot in the output), the marker file is there, and the
  seeded shortcuts carry Photoshop's duplicate-layer on Ctrl+J.
