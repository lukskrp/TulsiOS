# TulsiOS's name where NixOS would show its own: /etc/os-release, /etc/issue,
# boot menu entries (and GRUB's theme) and the live ISO (ADR 0016). os-release keeps ID_LIKE=nixos;
# VERSION_ID stays NixOS's release, TULSIOS_VERSION is TulsiOS's (VERSION, ADR 0017).
{ lib, pkgs, ... }:
{
  # Systems that boot with GRUB (BIOS installs) show TulsiOS's boot menu, as the
  # live ISO does: the Tulsi Leaf wallpaper, cropped to the screen.
  boot.loader.grub.theme = lib.mkDefault (pkgs.callPackage ../packages/tulsios-grub-theme.nix { });

  system.nixos = {
    distroName = lib.mkDefault "TulsiOS";
    distroId = lib.mkDefault "tulsios";
    vendorName = lib.mkDefault "TulsiOS";
    vendorId = lib.mkDefault "tulsios";
    extraOSReleaseArgs = {
      HOME_URL = lib.mkDefault "https://github.com/lukskrp/TulsiOS";
      SUPPORT_URL = lib.mkDefault "https://github.com/lukskrp/TulsiOS";
      TULSIOS_VERSION = lib.fileContents ../../VERSION;
    };
  };

  # fastfetch shows TulsiOS's logo (tulsi-start.svg as ASCII), not NixOS's snowflake:
  # this system-wide config names the logo file, whichever fastfetch is installed. A
  # person's own ~/.config/fastfetch/config.jsonc still wins; tulsipkgs' fastfetch also
  # has the logo built in (`--logo tulsios`, and picked by os-release's ID).
  environment.systemPackages = [ pkgs.fastfetch ];
  environment.etc."xdg/fastfetch/config.jsonc".text = builtins.toJSON {
    "$schema" = "https://github.com/fastfetch-cli/fastfetch/raw/dev/doc/json_schema.json";
    logo = {
      type = "file";
      source = "${../../data/fastfetch/tulsios.txt}";
      # The logo's ring (a lighter blue than the SVG's navy, readable on dark
      # terminals) and its teal leaves.
      color = {
        "1" = "38;2;91;127;176";
        "2" = "38;2;20;163;154";
      };
    };
    display.color = {
      keys = "38;2;20;163;154";
      title = "38;2;91;127;176";
    };
  };
}
