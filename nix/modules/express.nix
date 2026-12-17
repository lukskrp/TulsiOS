# tulsi.express: Express, the newest agents and tools right away (ADR 0061).
#
# Agent CLIs release several times a week; tulsipkgs' fast track (ADR 0012) takes
# hours to days. Express is the person's own fast lane:
# - ~/Express, next to Documents and Downloads (made at login, bookmarked in the
#   file managers), where `tulsi-express` has mise install any mise tool;
# - the runtimes come from the Nix store (Node, Python, uv, Bun: tulsi-express-env);
#   prebuilt programs run in Run Anyway's compatibility environment;
# - every change is a commit in ~/Express, so Express has its own History and Undo;
# - ~/Express/bin comes first on PATH (only once it exists);
# - agents from Express still start under Starah (the shims wrap them as
#   agent-gating.nix wraps packaged ones), and see ~/Express read-only there
#   (services.starah.readOnlyHomePaths), so an agent can't change its own install.
#   An agent's own Starah account is declared when the person adds it (a recorded
#   `tulsi config` change); until then it runs as terminal-agent;
# - a user timer brings tools that follow their newest release up to date and says so.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.express;
  anyDesktop = config.ocimum.desktop.enable || config.tulsi.hyprland.enable || config.tulsi.cosmic.enable || config.tulsi.kde.enable || config.sonic.desktop.enable || config.tulsi.dwm.enable;
  express = pkgs.callPackage ../packages/tulsi-express.nix { };
in
{
  options.tulsi.express = {
    enable = lib.mkOption {
      type = lib.types.bool;
      default = anyDesktop && !config.tulsi.installer.enable && pkgs.stdenv.hostPlatform.isx86_64;
      defaultText = lib.literalMD "on with any TulsiOS desktop on x86-64, except the live installer";
      description = ''
        Express: ~/Express and `tulsi-express`, for the newest agents and developer
        tools (installed by mise, for the person alone) without waiting for TulsiOS
        to package them.
      '';
    };
    updateInterval = lib.mkOption {
      type = lib.types.str;
      default = "hourly";
      example = "daily";
      description = ''
        How often tools that follow their newest release are brought up to date
        (a systemd calendar expression). Each update is one change in Express's
        history, so it can be undone on its own.
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ express ];

    # ~/Express/bin first, once Express exists: a tool put there is the one used.
    environment.extraInit = ''
      if [ -n "''${HOME:-}" ] && [ -d "$HOME/Express/bin" ]; then
        case ":$PATH:" in
          *":$HOME/Express/bin:"*) ;;
          *) PATH="$HOME/Express/bin:$PATH" ;;
        esac
      fi
    '';

    systemd.user.services.tulsi-express-folder = {
      description = "Express: ~/Express, its README and bookmarks";
      wantedBy = [ "default.target" ];
      unitConfig.ConditionUser = "!@system";
      serviceConfig = {
        Type = "oneshot";
        ExecStart = "${lib.getExe express} setup-folder";
      };
    };

    systemd.user.services.tulsi-express-upgrade = {
      description = "Express: bring tools that follow their newest release up to date";
      unitConfig = {
        ConditionUser = "!@system";
        ConditionPathExists = "%h/Express/mise.toml";
      };
      serviceConfig = {
        Type = "oneshot";
        ExecStart = "${lib.getExe express} upgrade --notify";
        Nice = 10;
      };
    };
    systemd.user.timers.tulsi-express-upgrade = {
      description = "Express: check for new releases";
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnCalendar = cfg.updateInterval;
        Persistent = true;
        RandomizedDelaySec = "10min";
      };
    };

    # Agents from Express start under Starah and see ~/Express read-only. Their own
    # Starah accounts are declared when the person adds them (tulsi-express asks,
    # through `tulsi config`: tulsi.agentGating.extraAgents); until then they run as
    # terminal-agent, the account for agents Starah doesn't know.
    services.starah.readOnlyHomePaths = lib.mkIf config.services.starah.enable [ "Express" ];
  };
}
