# ocimum.softwareCenter — GUI to install and remove software through tulsid.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.ocimum.softwareCenter;
in
{
  options.ocimum.softwareCenter = {
    enable = lib.mkEnableOption "the Ocimum Software Center";

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ../packages/ocimum-software-center.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ../packages/ocimum-software-center.nix { }";
      description = "The Ocimum Software Center package.";
    };

    # SonicDE's Qt Software Center (ADR 0066): the same commands (ocimum-software-center,
    # tulsi-adopt, tulsi-try, ocimum-approve, …), menu entries and D-Bus actions as the
    # GTK package, which it replaces. On when SonicDE is the only desktop; a machine
    # that also has Ocimum Desktop or dwm keeps the GTK one, which works on all three.
    qt = {
      enable = lib.mkOption {
        type = lib.types.bool;
        default =
          (config.sonic.desktop.enable || config.tulsi.kde.enable) && !config.ocimum.desktop.enable && !config.tulsi.hyprland.enable && !config.tulsi.cosmic.enable && !config.tulsi.dwm.enable;
        defaultText = lib.literalExpression "(config.sonic.desktop.enable || config.tulsi.kde.enable) && !config.ocimum.desktop.enable && !config.tulsi.hyprland.enable && !config.tulsi.cosmic.enable && !config.tulsi.dwm.enable";
        description = ''
          Whether the Software Center and its windows (the install wizard, Try, Approve)
          are the Qt and Kirigami ones, which look like the rest of SonicDE and bring no
          GTK. SonicDE only.
        '';
      };
      package = lib.mkOption {
        type = lib.types.package;
        default = pkgs.callPackage ../packages/sonic-software-center.nix { };
        defaultText = lib.literalExpression "pkgs.callPackage ../packages/sonic-software-center.nix { }";
        description = "The Qt Software Center package.";
      };
    };

    finalPackage = lib.mkOption {
      type = lib.types.package;
      readOnly = true;
      internal = true;
      description = "The Software Center installed: the Qt one with qt.enable, else the GTK one.";
    };

    upgradeCheck.enable = lib.mkOption {
      type = lib.types.bool;
      # The Update Manager (ADR 0038) has its own daily check when it is on.
      default = !config.tulsi.updater.enable;
      defaultText = lib.literalExpression "!config.tulsi.updater.enable";
      description = ''
        Look for a newer TulsiOS release once a day and announce it as a desktop
        notification with an Upgrade button (ADR 0017). Nothing is upgraded without
        the user. Off when the Update Manager (tulsi.updater) does the check.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = config.tulsi.daemon.enable;
        message = "ocimum.softwareCenter requires tulsi.daemon.enable = true.";
      }
      {
        # Ocimum Desktop and dwm keep the GTK one (ADR 0066).
        assertion = cfg.qt.enable -> (config.sonic.desktop.enable || config.tulsi.kde.enable);
        message = "ocimum.softwareCenter.qt is the Software Center for SonicDE; Ocimum Desktop and dwm use the GTK one.";
      }
    ];
    ocimum.softwareCenter.finalPackage = if cfg.qt.enable then cfg.qt.package else cfg.package;

    # tulsi-terminal: the AI Agents page and launcher open tulsi-ai-check in it.
    environment.systemPackages = [
      cfg.finalPackage
      (pkgs.callPackage ../packages/tulsi-terminal.nix { })
    ];

    # `tulsi upgrade --check --notify` announces each new release once; its button
    # opens the Software Center's Updates page.
    systemd.user.services.tulsi-upgrade-check = lib.mkIf cfg.upgradeCheck.enable {
      description = "Look for a newer TulsiOS release";
      after = [ "graphical-session.target" ];
      # The button runs `ocimum-software-center --upgrade`: the Qt one on SonicDE.
      path = [ cfg.finalPackage ];
      serviceConfig = {
        # Waits up to an hour for the notification's button.
        Type = "simple";
        ExecStart = "${config.tulsi.daemon.package}/bin/tulsi upgrade --check --notify";
      };
    };
    systemd.user.timers.tulsi-upgrade-check = lib.mkIf cfg.upgradeCheck.enable {
      description = "Look for a newer TulsiOS release daily";
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnStartupSec = "15min";
        OnUnitActiveSec = "1d";
        RandomizedDelaySec = "1h";
        Persistent = true;
      };
    };
  };
}
