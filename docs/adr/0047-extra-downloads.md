# ADR 0047: the Extra software page shows download sizes, and the installer checks each ticked extra is in the cache

Status: accepted (2026-11-27). Amends ADR 0032 (the installer's "Extra software"
page) and ADR 0020 (what installs online).

## Context

The "Extra software" page lists what ticking downloads, but its sizes were
hand-written guesses — LibreOffice said "about 300 MB" and is really 727 MB,
Lutris named no size at all and is 1.6 GB, Xournal++ said 15 MB for a 125 MB
closure. And the online check only pinged the cache: when the cache lacked a
ticked extra, the install went ahead and compiled it for hours.

A Nix binary cache is a dumb file server: the installer cannot ask it to
prepare anything. But it can ask what IS there (narinfos), and Nix only
downloads the ticked extras' closures anyway.

## Decision

- **Sizes are computed, then baked into the page.** `update_extras_sizes.py`
  (in `apps/tulsi-installer`) resolves each extra against the locked tulsipkgs
  (plus the TulsiOS overlay for GIMP, unfree for the Microsoft fonts), sums
  narinfo FileSize over the TulsiOS cache first and cache.nixos.org second,
  and rewrites the `(download: about …)` marker in
  `packagechooser-extras.conf`. Run it with network before cutting an ISO
  (docs/RELEASING.md); it exits non-zero listing store paths missing from both
  caches, so the numbers are always complete. The page itself is unchanged
  Calamares `packagechooser` — one item per extra, all unticked by default.
- **Each ticked extra is verified before anything is written to the disk.**
  `nix/lib/extras-closures.nix` produces one `<id>.txt` manifest per extra
  (pure evaluation via `closureInfo`: no builds, no network), shipped on the
  ISO with the Calamares extensions (`tulsi.installer.extrasClosures`). The
  online check (`tulsios-online`) looks up every store path of each ticked
  extra's manifest (16 narinfo lookups at a time; the TulsiOS cache first,
  cache.nixos.org second) and stops, naming the extra and the missing path,
  at the first one neither has — installing it would compile it for hours. Every
  path rather than a sample: `closureInfo` sorts paths by name, so the "top" path
  isn't known, and a few hundred lookups take seconds. Without manifests (plain
  package builds) it keeps the old behaviour of pinging the cache.
- **One list of extras everywhere:** render.EXTRAS, ONLINE_EXTRAS, the Calamares
  page and the manifests all name the same ids; `test_extras.py` proves it
  without network, and the online tests prove the naming with a local cache.

## Consequences

- The sizes are upper bounds (whole closures): on Ocimum much is already
  installed, so ticking downloads less. The page says "about" for that reason.
- After `extras-cache` is pushed for a release, rerun the sizes script: exit 0
  proves the cache holds every extra and the page is current. Commit the result.
- A missing extra fails the install fast with its name and the missing store
  path, instead of compiling for hours after partitioning.
- `tulsi-install-system` is unchanged: only ticked extras reach `state.json`.

## Verification

- **Installer tests:** the consistency test (ids and size markers); the online
  check names a missing extra, passes a present one, and keeps the old
  ping-only behaviour without manifests.
- **Manifests build** with the Calamares extensions and land on the ISO.
