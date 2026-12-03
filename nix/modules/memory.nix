# tulsi.memory.zram: compressed swap in RAM (ADR 0062). Off unless the person turns
# it on: the installer's "Memory" page, or this one line in configuration.nix. Most
# installs have no swap partition, so without it a machine that runs out of memory
# goes straight to the OOM killer; with it, rarely used pages are compressed (zstd,
# about 3:1) instead.
#
# A swap partition, if the installer made one, stays: NixOS gives it a lower priority
# than zram (5), so it only takes what zram can't, and hibernation still uses it.
{ config, lib, ... }:
{
  options.tulsi.memory.zram.enable = lib.mkEnableOption ''
    compressed swap in RAM (zram, zstd, up to half the memory), with the kernel's
    swapping tuned for it'';

  config = lib.mkIf config.tulsi.memory.zram.enable {
    zramSwap = {
      enable = lib.mkDefault true;
      algorithm = lib.mkDefault "zstd";
      memoryPercent = lib.mkDefault 50;
    };

    # Swapping to compressed RAM is cheap, so the kernel may do it more than to a
    # disk, one page at a time (no read-ahead), and keeps less memory free in reserve.
    # Fedora's and Pop!_OS's values for zram.
    boot.kernel.sysctl = {
      "vm.swappiness" = lib.mkDefault 180;
      "vm.page-cluster" = lib.mkDefault 0;
      "vm.watermark_boost_factor" = lib.mkDefault 0;
      "vm.watermark_scale_factor" = lib.mkDefault 125;
    };

    # zswap would compress pages a second time on their way to zram. The kernel
    # has it built in but off; this keeps it off whatever the kernel's default.
    boot.kernelParams = [ "zswap.enabled=0" ];
  };
}
