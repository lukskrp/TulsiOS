# ADR 0041: A paint app by default, VLC as an installer extra

Status: accepted (2026-11-27). Amends ADR 0035 (default apps) and ADR 0032 (the
installer's "Extra software" page).

## Context

- **TulsiOS had no paint program.** Mint ships a simple one, and people expect one to
  crop a screenshot, draw an arrow or touch up a picture. GIMP and Krita are one click
  away in the Software Center, but they are large and not simple.
- **VLC wasn't offered during installation.** Many people know it by name and want
  it as their player. Celluloid (Ocimum, SonicDE video) and mpv (dwm) already play
  every format once the codecs are on.

The paint apps we compared, by what they add to an Ocimum install (GTK 3, X11 only):

| | Stack | Adds | Fits Ocimum |
| --- | --- | --- | --- |
| Pinta 3.1 | C# on .NET 8, GTK 4, libadwaita | ~400 MB (.NET runtime alone 171 MiB) | No: libadwaita ignores TulsiOS themes (ADR 0021) |
| Drawing 1.0 | Python, GTK 3 | ~50–100 MB | Yes, but no layers |
| Lunduke Paint 1.1 | C++17, gtkmm 3, X11 only | ~17 MB (gtkmm, libarchive, pugixml) | Yes |

Lunduke Paint has layers, undo, selections (magic wand included), adjustments and
effects, saves OpenRaster projects and exports PNG, JPEG, BMP and GIF. It is GPL-3.0
or later. Upstream supports X11 only, which is all TulsiOS runs (XLibre).

VLC 3.0 is free software (LGPL) in nixpkgs. It is a Qt 5 app, about 400–500 MB on
Ocimum, and carries its own FFmpeg, x264, x265 and DVD libraries.

## Decision

- **Lunduke Paint on every desktop** (`tulsi.defaultApps.paint.enable`, default on
  with Ocimum, SonicDE or dwm; `nix/modules/default-apps.nix`). It is not the
  default for any file type: pictures still open in the viewers, and Lunduke Paint is
  in "Open with". tulsipkgs packages it pinned to a commit
  (`pkgs/by-name/lu/lunduke-paint`), with upstream's whole test suite run under Xvfb.
- **VLC on the installer's "Extra software" page**, unticked. Ticked, it writes
  `tulsi.defaultApps.vlc.enable = true;` into `configuration.nix`:
  - VLC is installed;
  - it becomes the player for all music and video, above each desktop's own
    `mkDefault` and below a person's choice in their file manager.

  It is a setting, not a `state.json` package, because it changes the defaults too:
  `tulsi config` and History undo both together. Its description says that VLC plays
  patented formats itself, even with "Patent-free formats only" on the Media page.
  It needs the TulsiOS cache (`tulsios-online`); `extras-cache` holds it.

## Consequences

- Every install can draw and edit pictures with no download, for ~17 MB.
- Lunduke Paint is young: about six weeks of history, one maintainer, much of it
  written with an AI agent, no long track record. Upstream does have a large test
  suite, and we run it on every build. If it stalls or regresses, replace it with
  Drawing (same stack) or Pinta; the option name stays.
- People who pick "Patent-free formats only" and VLC get a player that plays patented
  formats. The installer says so; it is their choice.
- VLC installed later from the Software Center is a plain package and does not change
  the defaults.
- `checks.default-apps` starts Lunduke Paint on a picture (screenshot in the output)
  and proves VLC's defaults win over Ocimum's while the other defaults stay.
