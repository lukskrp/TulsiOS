# What the TulsiOS cache must hold for KDE Plasma 6 (ADR 0072), which installs
# online only: the KDE reference installs (both boot loaders), what nixos-install
# needs to rebuild their per-machine parts, and popular upstream KDE apps.
{ self, pkgs }:
let
  inherit (pkgs) lib;
  references = map (boot: import ./reference-system.nix { inherit self boot; desktop = "kde"; }) [
    "uefi"
    "bios"
  ];
  popularApps = with pkgs.kdePackages; [
    kate
    okular
    gwenview
    ark
    kcalc
    elisa
    kdenlive
    filelight
    partitionmanager
    kcharselect
    kolourpaint
    kdeconnect-kde
    skanlite
  ];
  paths =
    map (r: r.config.system.build.toplevel) references
    ++ lib.concatMap (import ./offline-rebuild-inputs.nix) references
    ++ popularApps;
in
pkgs.writeText "tulsios-kde-cache" (lib.concatMapStrings (p: "${p}\n") paths)
