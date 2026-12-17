# What the TulsiOS cache must hold for dwm (ADR 0072), which installs online
# only on XLibre: the dwm reference installs (both boot loaders) plus what
# nixos-install needs to rebuild their per-machine parts.
{ self, pkgs }:
let
  inherit (pkgs) lib;
  references = map (boot: import ./reference-system.nix { inherit self boot; desktop = "dwm"; }) [
    "uefi"
    "bios"
  ];
  paths =
    map (r: r.config.system.build.toplevel) references
    ++ lib.concatMap (import ./offline-rebuild-inputs.nix) references;
in
pkgs.writeText "tulsios-dwm-cache" (lib.concatMapStrings (p: "${p}\n") paths)
