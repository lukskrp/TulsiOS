# tulsi.homeSystem: the home system (ADR 0064), a Linux file hierarchy in the home.
#
# TulsiOS's own system is declarative; the person's home is theirs (ADR 0049, 0061).
# `tulsi home` makes ~/.local/system an Arch Linux userland (usr, etc, opt, var) that
# pacman manages and AUR PKGBUILDs build into, for software installed just for one
# person. It runs in rootless bubblewrap namespaces (no setuid, no daemon); programs
# from it get launchers in ~/.local/share/applications and commands in ~/.local/bin,
# which comes on PATH once it exists. Before each change the root is snapshotted
# (btrfs, or reflink copies), so `tulsi home rollback` undoes it.
#
# Agents may use it (`tulsi home run`), not change it: tulsi-home refuses their
# changes, as tulsi-express does (ADR 0061).
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.homeSystem;
  anyDesktop = config.ocimum.desktop.enable || config.tulsi.hyprland.enable || config.tulsi.cosmic.enable || config.tulsi.kde.enable || config.sonic.desktop.enable || config.tulsi.dwm.enable;
in
{
  options.tulsi.homeSystem = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = anyDesktop && !config.tulsi.installer.enable && pkgs.stdenv.hostPlatform.isx86_64;
      defaultText = lib.literalMD "on with any TulsiOS desktop on x86-64, except the live installer";
      description = ''
        The home system: `tulsi home`, an Arch Linux userland in ~/.local/system for
        software installed just for one person, from Arch's repositories and the AUR.
      '';
    };
    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ../packages/tulsi-home.nix { };
      defaultText = lib.literalExpression "pkgs.tulsi-home";
      description = "The tulsi-home package.";
    };
    checkInterval = lib.mkOption {
      type = lib.types.str;
      default = "weekly";
      example = "daily";
      description = ''
        How often to look for updates to a person's home system and say so in a
        notification (a systemd calendar expression). Nothing is installed by it.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ cfg.package ];

    # ~/.local/bin on PATH once it exists, as on most Linux distributions: the home
    # system's commands land there (never ones TulsiOS already has: tulsi-home
    # doesn't export a command that would hide a system one). Before Express's hook,
    # so ~/Express/bin still comes first (ADR 0061).
    environment.extraInit = lib.mkBefore ''
      if [ -n "''${HOME:-}" ] && [ -d "$HOME/.local/bin" ]; then
        case ":$PATH:" in
          *":$HOME/.local/bin:"*) ;;
          *) PATH="$HOME/.local/bin:$PATH" ;;
        esac
      fi
    '';
    # Agents: tulsi-home refuses changes under Starah. (Starah's readOnlyHomePaths
    # takes no hidden folders, so ~/.local/system isn't on it: an agent the person
    # gave their whole home folder could still write there directly; ADR 0064.)

    # Weekly, once someone has a home system: are there updates? It says so in a
    # notification and installs nothing (Arch's updates are all or nothing, and AUR
    # PKGBUILDs are looked at before they are built).
    systemd.user.services.tulsi-home-check = {
      description = "Home system: look for updates (installs nothing)";
      unitConfig = {
        ConditionUser = "!@system";
        ConditionPathExists = "%h/.local/system/usr/bin/pacman";
      };
      path = [ pkgs.libnotify ];
      serviceConfig = {
        Type = "oneshot";
        ExecStart = "${lib.getExe cfg.package} check --notify";
        Nice = 10;
      };
    };
    systemd.user.timers.tulsi-home-check = {
      description = "Home system: look for updates weekly";
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnCalendar = cfg.checkInterval;
        Persistent = true;
        RandomizedDelaySec = "1h";
      };
    };
  };
}
