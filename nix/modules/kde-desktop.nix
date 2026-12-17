# tulsi.kde — Upstream KDE Plasma 6 on native Wayland (ADR 0072).
#
# Uses upstream NixOS `services.desktopManager.plasma6` (`plasma-workspace 6.8.3`,
# `kwin_wayland`, XWayland, zero XLibre X server in the closure) and launches via
# the dual-mode Ocimum Greeter (cage on VT1) instead of SDDM. Uses TulsiOS's Qt
# Software Center (ADR 0066), Assistant (Super+A via X-KDE-Shortcuts), Starah,
# and upstream KDE apps.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.kde;
  kde = pkgs.kdePackages;
  dark = config.tulsi.appearance != "light";
in
{
  options.tulsi.kde = {
    enable = lib.mkEnableOption "KDE Plasma 6 desktop environment on Wayland";

    autoLoginUser = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "User to log in automatically, or null for the greeter.";
    };

    wallpaper = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = ../../data/wallpapers/tulsios-leaf.png;
      defaultText = lib.literalExpression "../../data/wallpapers/tulsios-leaf.png";
      description = "Wallpaper for the login screen, or null for a plain background.";
    };

    browser = lib.mkOption {
      type = lib.types.nullOr lib.types.package;
      default = config.ocimum.desktop.browser.package;
      defaultText = lib.literalExpression "config.ocimum.desktop.browser.package";
      description = "The web browser that comes with the desktop (Brave Origin, as on Ocimum).";
    };
  };

  config = lib.mkIf cfg.enable {
    hardware.graphics.enable = lib.mkDefault true;

    services.desktopManager.plasma6.enable = true;

    # Login: Ocimum Greeter (cage Wayland on VT1), not SDDM.
    services.displayManager.sddm.enable = lib.mkForce false;
    ocimum.greeter = {
      enable = true;
      wallpaper = lib.mkDefault cfg.wallpaper;
    };
    services.displayManager = {
      defaultSession = lib.mkDefault "plasma";
      autoLogin = lib.mkIf (cfg.autoLoginUser != null) {
        enable = true;
        user = cfg.autoLoginUser;
      };
    };

    # TulsiOS services and defaults.
    services.starah.enable = lib.mkDefault true;
    tulsi.adopt.enable = lib.mkDefault config.ocimum.softwareCenter.enable;
    ocimum.nixEditor.enable = lib.mkDefault true;
    programs.partition-manager.enable = lib.mkDefault true;

    environment.systemPackages =
      with kde;
      [
        dolphin
        konsole
        plasma-systemmonitor
        spectacle
        kcalc
        kconfig
        (lib.getBin qttools)
        pkgs.wl-clipboard
      ]
      ++ lib.optional (cfg.browser != null) cfg.browser
      ++ lib.optionals config.hardware.bluetooth.enable [
        bluedevil
        bluez-qt
      ]
      ++ lib.optional config.services.printing.enable print-manager;

    # Default KDE Plasma look-and-feel aligned with tulsi.appearance (ADR 0069).
    environment.etc."xdg/kdeglobals".text = lib.mkDefault ''
      [General]
      ColorScheme=${if dark then "BreezeDark" else "BreezeLight"}

      [KDE]
      LookAndFeelPackage=${if dark then "org.kde.breezedark.desktop" else "org.kde.breeze.desktop"}
    '';

    # The browser opens web links, as on Ocimum.
    xdg.mime.enable = true;
    xdg.mime.defaultApplications = lib.mkIf (cfg.browser != null) (
      lib.genAttrs [
        "text/html"
        "application/xhtml+xml"
        "x-scheme-handler/http"
        "x-scheme-handler/https"
      ] (_: lib.mkDefault config.ocimum.desktop.browser.desktopFile)
    );
  };
}
