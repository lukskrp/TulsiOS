# tulsi.cosmic — COSMIC DE (Rust / Smithay / Iced) on native Wayland (ADR 0072).
#
# Uses upstream NixOS `services.desktopManager.cosmic` (unpatched cosmic-comp,
# cosmic-panel, cosmic-files, cosmic-term, cosmic-settings) with XWayland support
# and zero XLibre X server in the closure. Logs in through the dual-mode Ocimum
# Greeter (cage on VT1) instead of cosmic-greeter.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.cosmic;
  light = config.tulsi.appearance == "light";
in
{
  options.tulsi.cosmic = {
    enable = lib.mkEnableOption "COSMIC desktop environment (Rust / Smithay) on Wayland";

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

    services.desktopManager.cosmic = {
      enable = true;
      xwayland.enable = true;
    };

    # Login: Ocimum Greeter (cage Wayland on VT1), not cosmic-greeter.
    services.displayManager.cosmic-greeter.enable = lib.mkForce false;
    ocimum.greeter = {
      enable = true;
      wallpaper = lib.mkDefault cfg.wallpaper;
    };
    services.displayManager = {
      defaultSession = lib.mkDefault "cosmic";
      autoLogin = lib.mkIf (cfg.autoLoginUser != null) {
        enable = true;
        user = cfg.autoLoginUser;
      };
    };

    # TulsiOS services and defaults.
    services.starah.enable = lib.mkDefault true;
    tulsi.adopt.enable = lib.mkDefault config.ocimum.softwareCenter.enable;
    ocimum.nixEditor.enable = lib.mkDefault true;
    programs.gnome-disks.enable = lib.mkDefault true;

    environment.systemPackages = [
      pkgs.gparted
      pkgs.gnome-calculator
      pkgs.mint-themes
      pkgs.mint-y-icons
      pkgs.wl-clipboard
    ]
    ++ lib.optional (cfg.browser != null) cfg.browser;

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

    # GTK3/OTK apps (Software Center, Assistant, Themes, Drivers) follow light/dark.
    environment.etc."xdg/gtk-3.0/settings.ini".text = lib.mkDefault ''
      [Settings]
      gtk-theme-name=${if light then "Mint-Y" else "Mint-Y-Dark"}
      gtk-icon-theme-name=Mint-Y
      gtk-cursor-theme-name=Cosmic
      gtk-application-prefer-dark-theme=${if light then "0" else "1"}
    '';
  };
}
