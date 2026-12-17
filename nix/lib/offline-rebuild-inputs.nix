# What nixos-install needs, besides a reference system's own closure, to rebuild
# the parts of that system that differ per machine (hostname, users, time zone,
# keyboard, file systems) without a network.
#
# Those answers change small leaf files (etc/hostname, fstab, users-groups.json,
# the X keyboard config, …), and then everything above them is rebuilt too: /etc
# and its systemd unit trees, the system profile (buildEnv), the initrd and the
# toplevel. Rebuilding needs the outputs of every input of those derivations, and
# some are not in the runtime closure: the initrd is compressed (keeps no
# references), buildEnv drops shadowed packages, and build tools (xkbvalidate,
# xsltproc, …) are used at build time only.
#
# For each such derivation we keep a file listing its attributes. Its text
# names every input's store path, so those paths are kept with it.
# (`inputDerivation` would miss inputs passed through files or structured attrs.)
#
# system: a nixosSystem (e.g. one of tulsi.installer's reference installs).
system:
let
  c = system.config;
  inherit (system) pkgs;
  inherit (pkgs) lib;

  inputsOf =
    d: pkgs.writeText "inputs-of-${d.name}" (builtins.toJSON (removeAttrs d.drvAttrs [ "passthru" ]));

  derivations = lib.filter lib.isDerivation;
  sources = attrs: derivations (map (e: e.source or null) (lib.attrValues attrs));
  unitFiles = units: derivations (map (u: u.unit or null) (lib.attrValues units));
in
map inputsOf (
  [
    c.system.build.toplevel
    c.system.build.etc
    c.system.path
    c.system.build.initialRamdisk
  ]
  # The boot loader's install script names the disk (GRUB's device).
  ++ derivations [ c.system.build.installBootLoader ]
  ++ sources c.environment.etc
  ++ sources c.boot.initrd.systemd.contents
  ++ unitFiles c.systemd.units
  ++ unitFiles c.systemd.user.units
  ++ unitFiles c.boot.initrd.systemd.units
  # greetd.toml (and any other pkgs.formats.toml file rebuilt per machine) uses
  # nixpkgs' internal json2x at build time; keep its build inputs offline.
  ++ lib.optional c.services.greetd.enable (
    (pkgs.formats.toml { }).generate "offline-toml-probe" { }
  )
)
++ [
  pkgs.buildPackages.xkbvalidate
  # stdenv's builder shell (stdenv.shell). Every rebuilt derivation runs it, but a
  # system's runtime closure need not hold it (only bash-interactive), and building
  # it offline would mean bootstrapping the whole toolchain from source.
  pkgs.buildPackages.bashNonInteractive
]
# The nftables ruleset (the firewall, ADR 0048) is checked when built, by nft in a
# userspace kernel (nixos/modules/services/networking/nftables.nix).
++ lib.optionals (c.networking.nftables.enable && c.networking.nftables.checkRuleset) [
  pkgs.buildPackages.libredirect
  pkgs.buildPackages.lklWithFirewall.lib
  pkgs.buildPackages.nftables
]
# avahi-daemon.conf names the host; it is concatenated from a generated part and
# this one (nixos/modules/services/networking/avahi-daemon.nix), which no runtime
# closure keeps.
++ lib.optional c.services.avahi.enable (
  pkgs.writeText "avahi-daemon-extra.conf" c.services.avahi.extraConfig
)
