# What the TulsiOS cache must hold for COSMIC DE (ADR 0072), which installs
# online only: the COSMIC reference installs (both boot loaders) plus what
# nixos-install needs to rebuild their per-machine parts.
{ self, pkgs }:
let
  inherit (pkgs) lib;
  references = map (boot: import ./reference-system.nix { inherit self boot; desktop = "cosmic"; }) [
    "uefi"
    "bios"
  ];
  paths =
    map (r: r.config.system.build.toplevel) references
    ++ lib.concatMap (import ./offline-rebuild-inputs.nix) references;
in
pkgs.writeText "tulsios-cosmic-cache" (lib.concatMapStrings (p: "${p}\n") paths)
