# tulsi.desktop — which desktop a TulsiOS machine runs (ADR 0016).
#
# The installer asks for one and installs only that one:
#   "ocimum"  Ocimum Desktop (the Cinnamon fork, ocimum.desktop)
#   "sonic"   SonicDE, a KDE Plasma fork that keeps X11 (sonic.desktop, ADR 0020)
#   "dwm"     dwm with a system tray (tulsi.dwm), for people who like tiling
# All log in through the Ocimum Greeter on XLibre and get Starah and the
# TulsiOS way of installing software. Switching later is one line in
# configuration.nix: tulsi.desktop.session = "dwm";
{
  config,
  lib,
  ...
}:

let
  cfg = config.tulsi.desktop;
in
{
  options.tulsi.desktop = {
    session = lib.mkOption {
      type = lib.types.nullOr (
        lib.types.enum [
          "ocimum"
          "hyprland"
          "cosmic"
          "kde"
          "sonic"
          "dwm"
        ]
      );
      default = null;
      example = "dwm";
      description = "The desktop of this machine: Ocimum Desktop, Hyprland, COSMIC DE, KDE Plasma 6, SonicDE or dwm (null: set up none here).";
    };

    autoLoginUser = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "User to log in automatically, or null for the greeter.";
    };
  };

  config = lib.mkMerge [
    (lib.mkIf (cfg.session == "ocimum") {
      ocimum.desktop = {
        enable = true;
        autoLoginUser = lib.mkDefault cfg.autoLoginUser;
      };
    })

    (lib.mkIf (cfg.session == "cosmic") {
      tulsi.cosmic = {
        enable = true;
        autoLoginUser = lib.mkDefault cfg.autoLoginUser;
      };
    })

    (lib.mkIf (cfg.session == "kde") {
      tulsi.kde = {
        enable = true;
        autoLoginUser = lib.mkDefault cfg.autoLoginUser;
      };
    })

    (lib.mkIf (cfg.session == "sonic") {
      sonic.desktop = {
        enable = true;
        autoLoginUser = lib.mkDefault cfg.autoLoginUser;
      };
    })

    # What ocimum.desktop turns on besides Cinnamon, for Hyprland (native Wayland).
    (lib.mkIf (cfg.session == "hyprland") {
      tulsi.hyprland.enable = true;
      ocimum.greeter.enable = true;
      # TulsiOS's own editor, for Super+Shift+N and /etc/nixos files.
      ocimum.nixEditor.enable = lib.mkDefault true;
      services.displayManager.defaultSession = "hyprland";
      services.starah.enable = lib.mkDefault true;
      tulsi.adopt.enable = lib.mkDefault config.ocimum.softwareCenter.enable;
      services.displayManager.autoLogin = lib.mkIf (cfg.autoLoginUser != null) {
        enable = true;
        user = cfg.autoLoginUser;
      };
    })

    # What ocimum.desktop turns on besides Cinnamon, for dwm (X11 / XLibre).
    (lib.mkIf (cfg.session == "dwm") {
      tulsi.dwm.enable = true;
      ocimum.greeter.enable = true;
      services.displayManager.defaultSession = "none+dwm";
      services.starah.enable = lib.mkDefault true;
      tulsi.adopt.enable = lib.mkDefault config.ocimum.softwareCenter.enable;
      services.displayManager.autoLogin = lib.mkIf (cfg.autoLoginUser != null) {
        enable = true;
        user = cfg.autoLoginUser;
      };
    })
  ];
}
