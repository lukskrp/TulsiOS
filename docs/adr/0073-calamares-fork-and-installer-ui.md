# ADR 0073: Hard-Forked Calamares and the Installer Choice Pages

- **Status:** Accepted (TulsiOS 0.7.0)
- **Date:** 2026-12-18
- **Updates:** ADR 0016 (Desktops & Installer), ADR 0065/0067 (Toolkit)

## Context

Through TulsiOS 0.6.0 the installer's choice pages were upstream Calamares
`packagechooser` (3.4.2) with TulsiOS configuration only. Three limits of
that module hurt daily use:

1. **No icons.** Items support a `screenshot` (shown large beside the
   description) but no per-item icon, so the six desktops and nine extras
   were indistinguishable text rows.
2. **Undiscoverable multi-select.** The *Multiple modes use
   `ExtendedSelection`: a plain click replaces the selection and only
   Ctrl-click adds more. The Extra software page (`optionalmultiple`)
   therefore looked and behaved like single-choice, with no visible
   checkboxes.
3. **No cross-page conditions.** A page cannot hide or disable an item
   based on another page's answer. Under the Toolkit page's "GTK only",
   the Qt extras (VLC, Lutris) stayed tickable and were silently dropped
   or substituted at install time (`tulsi_installer.render.toolkit_extras`),
   and VLC + Lunduke Video could both be ticked.

Config-only workarounds (screenshots for icons; the `netinstall` module
for a checkbox tree) were rejected: screenshots are the wrong shape for
a list icon, and netinstall exports through the `packages` module
TulsiOS does not use, loses the extras' HTML descriptions and warnings,
and has neither icons nor exclusivity either.

## Decision

1. **Hard-fork Calamares** at `github.com/lukskrp/calamares`, branch
   `tulsios-ui` based on upstream v3.4.2 (GitHub's `calamares/calamares`
   mirror is stale at 3.3.x, so the fork is seeded from Codeberg).
   tulsipkgs' `calamares` package fetches the fork by revision; the
   theme-toggle patch (ADR 0069) still applies on top, and the three
   pre-existing tulsipkgs patches are unchanged. Fork commits, one per
   change: per-item `icon:` (DecorationRole/IconRole); checkable
   *Multiple modes (checked set = selection, single-focus list,
   configured default pre-checked, none allowed in OptionalMultiple);
   `exclusive-group:` (checking one unchecks its peers — VLC vs.
   Lunduke Video, exactly one media player or neither) and
   `not-gtk-only:` availability (greyed out + unchecked while the
   Toolkit page's "GTK only" is in effect, except on KDE/SonicDE where
   it changes nothing — read from GlobalStorage on every activation);
   a wider item list; `Q_OBJECT` for the model; widget-level tests.
   Install-time filtering in `render.py`/`tulsios-online` stays as a
   safeguard behind the UI state. The GlobalStorage contract
   (`packagechooser_*` comma-separated ids) is unchanged.
2. **Icons are vendored** as 48×48 PNGs in
   `installer/calamares/branding/tulsios/icons/` (sources and licences
   in its `CREDITS.md`), referenced by `icon:` on Desktop and Extra
   software items. Checkboxes are styled visible in both branding
   stylesheets (Fusion's unchecked indicator was near-invisible on the
   dark palette; checked is filled TulsiOS green).
3. **Choice pages are VM-tested**: `checks.calamares-pages` drives the
   real installer (Desktop → Toolkit → Extra software → Media) by
   keyboard with per-state screenshots — icons, GTK-only greying,
   several/one/no ticked extras, the exclusive pair.
4. **Boot artwork fits exactly.** vesamenu *tiles* its background
   (never scales, rejects images larger than the mode) and upstream's
   default theme pins `MENU RESOLUTION 800 600`, so the BIOS splash is
   generated at exactly 800×600 (was 640×480: repeated strips).
   The GRUB theme background is rendered at 1920×1080 center-crop
   (was the raw 1672×941 leaf) and cropped by the theme to any mode;
   tulsipkgs' iso-image prefers 3840×2160/2560×1440 GRUB modes.
   Wallpaper and white logo now come from TulsiOS `data/` (vendored),
   not the Ocimum Desktop sources, for ISO and installed GRUB alike.

## Consequences

- TulsiOS carries a Calamares fork to maintain: rebase `tulsios-ui`
  onto each upstream release (commits are small and per-feature),
  bump the tulsipkgs pin, and rebuild CI's `installer-cache`.
  The fork's additions are generic config keys (`icon`,
  `exclusive-group`, checkable modes) except the GTK-only guard,
  which reads TulsiOS' two GlobalStorage keys like the earlier
  theme-toggle patch reads `tulsiosAppearance`.
- The installer now shows what will happen before anything is
  written: choices are visible checkboxes, incompatible extras are
  greyed out where the choice is made, and "no extra software" is a
  first-class answer.
- Boot menus render the leaf once, full-frame, on BIOS and UEFI.
