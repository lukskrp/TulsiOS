# What each extra on the installer's "Extra software" page downloads: one
# <id>.txt per extra, every store path in its closure (ADR 0032, 0047).
#
# The online check (tulsios-online) ships these and verifies the TulsiOS cache
# holds a ticked extra before anything is written to the disk, instead of
# compiling it for hours. Pure evaluation (closureInfo): no builds, no network.
#
# The id → package mapping mirrors apps/tulsi-installer render.PACKAGE_EXTRAS
# (packages) plus the settings extras (vlc, msfonts), as in extras-cache.nix.
{ self, pkgs }:
let
  inherit (pkgs) lib;
  # An installed system's own package set (its overlays and settings).
  installed = (import ./reference-system.nix { inherit self; boot = "uefi"; desktop = "ocimum"; }).pkgs;
  # The same packages with unfree ones allowed, as tulsi.fonts.microsoft needs.
  unfree = import self.inputs.nixpkgs {
    inherit (pkgs.stdenv.hostPlatform) system;
    inherit (installed) overlays;
    config.allowUnfree = true;
  };
  roots = {
    libreoffice = [ installed.libreoffice ];
    bottles = [ installed.bottles ];
    lutris = [ installed.lutris-free ];
    # Ticked, VLC is a setting (tulsi.defaultApps.vlc), but it still downloads.
    vlc = [ installed.vlc ];
    # The same for Lunduke Video (tulsi.defaultApps.lundukeVideo, ADR 0065).
    lunduke-video = [ installed.lunduke-video ];
    # Microsoft's fonts (unfree).
    msfonts = [ unfree.corefonts ];
    xournal = [ installed.xournalpp ];
    gimp = [ installed.gimp ];
    # The one game (AisleRiot; tulsipkgs drops its Guile's stray gcc reference).
    solitaire = [ installed.aisleriot ];
  };
  infos = lib.mapAttrs (_: paths: pkgs.closureInfo { rootPaths = paths; }) roots;
in
pkgs.runCommand "tulsios-extras-closures" { } ''
  mkdir -p $out
  # One manifest per extra, so the check verifies only what was ticked.
  ${lib.concatMapStrings (id: "cp ${infos.${id}}/store-paths $out/${id}.txt\n") (builtins.attrNames roots)}
''
