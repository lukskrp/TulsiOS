# tulsi.fastBoot — faster boot for installed TulsiOS machines (ADR 0071).
#
# Applies declarative, reversible boot optimizations without replacing systemd
# or systemd-boot: shorter boot menu wait (Space still opens the menu), no
# NetworkManager-wait-online stall, and quieter early boot. (Systemd Stage-1
# initrd, zstd initrd compression, and socket-activated CUPS are already the
# defaults in tulsipkgs.) Off on the live installer ISO; on by default on
# installed systems and reference installs.
{
  config,
  lib,
  ...
}:

let
  cfg = config.tulsi.fastBoot;
  isGrubDualBoot = config.boot.loader.grub.enable && config.boot.loader.grub.useOSProber;
in
{
  options.tulsi.fastBoot.enable = lib.mkOption {
    type = lib.types.bool;
    default = !config.tulsi.installer.enable;
    defaultText = lib.literalMD "on on installed systems, off on the live installer ISO";
    description = "Enable declarative fast-boot defaults (short boot menu wait, no wait-online stall, quiet boot).";
  };

  config = lib.mkIf cfg.enable {
    # Cut NixOS's 5s default wait to 1s on UEFI (Space opens the generation menu),
    # keeping 3s when BIOS GRUB OS-prober is enabled for dual-boot visibility.
    boot.loader.timeout = lib.mkDefault (if isGrubDualBoot then 3 else 1);

    # Don't stall boot waiting for Wi-Fi or an unplugged Ethernet cable.
    systemd.services.NetworkManager-wait-online.enable = lib.mkDefault false;

    # Suppress verbose early-boot framebuffer console scroll.
    boot.consoleLogLevel = lib.mkDefault 3;
    boot.kernelParams = [
      "quiet"
      "rd.udev.log_level=3"
    ];
  };
}