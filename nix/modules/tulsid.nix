# tulsi.daemon — tulsid, the privileged TulsiOS system daemon.
#
# Owns <flakeDir>/tulsi/state.json, serves the D-Bus API org.tulsi.Manager1,
# authorizes changes with polkit (action org.tulsi.apply), runs the rebuild
# command and records every successful change as a git commit in <flakeDir>.
#
# With `bootstrap.enable`, a system flake is generated in <flakeDir> on first
# start so the machine can rebuild itself from state.json.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.daemon;

  daemonConfig = {
    flakeDir = cfg.flakeDir;
    rebuildCommand = cfg.rebuildCommand;
    bootRebuildCommand = cfg.bootRebuildCommand;
    trialTimeoutSecs = cfg.trialTimeout;
    # Upgrades at the next start, kept only if healthy (ADR 0056).
    safeUpgrades = cfg.safeUpgrades;
    healthWaitSecs = cfg.healthWait;
    # How a change on trial starts once only (ADR 0029).
    bootLoader =
      # Lanzaboote (Secure Boot, ADR 0063) is systemd-boot with signed entries.
      if config.boot.loader.systemd-boot.enable || config.boot.lanzaboote.enable then
        "systemd-boot"
      else if config.boot.loader.grub.enable then
        "grub"
      else
        "";
    initialState = if config.tulsi.state.enable then config.tulsi.state.file else null;
    polkit = true;
    packageIndex = cfg.packageIndex;
    programIndex = cfg.programIndex;
    allowUnfree = config.nixpkgs.config.allowUnfree or false;
    # Each allow-listed unfree agent and app (ADR 0054) with its licence, from the
    # package's own metadata. The key keeps its first name: tulsid treats both the same.
    unfreeAgents = lib.genAttrs (lib.filter (n: pkgs ? ${n}) (cfg.unfreeAgents ++ cfg.unfreeApps)) (
      n:
      let
        meta = pkgs.${n}.meta;
        licenses = lib.toList (meta.license or [ ]);
        l = if licenses == [ ] then { } else builtins.head licenses;
      in
      {
        name = l.fullName or l.shortName or "proprietary licence";
        url = l.url or meta.homepage or "";
      }
    );
  };

  # The same template the installer (tulsi-install-system) fills in. A bootstrapped
  # flake (development VMs) uses the source as a local path; installed machines
  # follow the release branch (ADR 0017).
  flakeTemplate = pkgs.replaceVars ../../data/system-flake.nix.in {
    tulsiUrl = "path:${toString cfg.bootstrap.source}";
    host = cfg.flakeHost;
    hostModule = cfg.bootstrap.hostModule;
  };

  configurationTemplate = pkgs.writeText "tulsi-configuration.nix" ''
    # Your own NixOS settings. Change them with `tulsi config`, so each edit is
    # recorded and can be undone: `tulsi config show > FILE`, edit FILE, then
    # `tulsi config apply FILE --summary "what changed"`.
    { config, lib, pkgs, ... }:
    {
    }
  '';

  bootstrapScript = ''
    if [ ! -e ${cfg.flakeDir}/flake.nix ]; then
      echo "tulsid: generating system flake in ${cfg.flakeDir}"
      mkdir -p ${cfg.flakeDir}
      install -m 0644 ${flakeTemplate} ${cfg.flakeDir}/flake.nix
      if [ ! -e ${cfg.flakeDir}/configuration.nix ]; then
        install -m 0644 ${configurationTemplate} ${cfg.flakeDir}/configuration.nix
      fi
    fi
  '';
in
{
  options.tulsi.daemon = {
    enable = lib.mkEnableOption "tulsid, the TulsiOS system daemon";

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ../packages/tulsi-tools.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ../packages/tulsi-tools.nix { }";
      description = "Package providing tulsid, tulsi and tulsi-mcp.";
    };

    flakeDir = lib.mkOption {
      type = lib.types.str;
      default = "/etc/nixos";
      description = "Directory of the system flake; tulsid keeps it under git.";
    };

    flakeHost = lib.mkOption {
      type = lib.types.str;
      default = config.networking.hostName;
      defaultText = lib.literalExpression "config.networking.hostName";
      description = "Name of the nixosConfigurations entry to rebuild.";
    };

    bootRebuildCommand = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = map (a: if a == "switch" then "boot" else a) cfg.rebuildCommand;
      defaultText = lib.literalMD "`rebuildCommand` with `switch` replaced by `boot`";
      description = ''
        Command that builds a change for the next start only: changes on trial,
        such as drivers (ADR 0029), which take effect when the computer restarts.
      '';
    };

    trialTimeout = lib.mkOption {
      type = lib.types.ints.positive;
      default = 600;
      description = ''
        With GRUB (which can't start a system once only), seconds after starting
        with a change on trial before it is undone unless the person keeps it.
      '';
    };

    safeUpgrades = lib.mkOption {
      type = lib.types.bool;
      default = true;
      description = ''
        Upgrades (`tulsi upgrade`, the Update Manager) take effect at the next
        restart, on trial (ADR 0056). After that restart tulsid checks that nothing
        got worse: no service failed that hadn't before, the login screen and the
        network service run, the computer is online if it was, and no sound or
        graphics device is missing. It keeps the upgrade, or undoes it so the
        system before comes back at the next restart, and leaves a notice either
        way. Off: upgrades switch at once (`tulsi upgrade --now` always does).
      '';
    };

    healthWait = lib.mkOption {
      type = lib.types.ints.positive;
      default = 180;
      description = ''
        Seconds after starting with an upgrade on trial that the health check waits
        for the system and its network before deciding.
      '';
    };

    rebuildCommand = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [
        "nixos-rebuild"
        "switch"
        "--flake"
        "${cfg.flakeDir}#${cfg.flakeHost}"
      ];
      defaultText = lib.literalExpression ''[ "nixos-rebuild" "switch" "--flake" "''${flakeDir}#''${flakeHost}" ]'';
      description = "Command tulsid runs (in flakeDir) after changing state.json.";
    };

    packageIndex = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = ''
        Package search index (JSON, see nix/packages/package-index.nix). Enables
        `Search` and instant rejection of unknown package names. The TulsiOS
        flake sets it to an index of the pinned nixpkgs.
      '';
    };

    programIndex = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = ''
        Which program comes from which package (`program<TAB>attr` lines, see
        nix/packages/program-index.nix). Lets `Match` find the package for a
        command someone typed or the programs inside a download (ADR 0018). The
        TulsiOS flake sets it.
      '';
    };

    unfreeAgents = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [
        "claude-code"
        "amp-cli"
        "cursor-cli"
        "github-copilot-cli"
        "crush"
        # Google Antigravity, on the Software Center's AI Agents page (ADR 0023).
        "antigravity-cli"
        "antigravity-ide"
        "antigravity-hub"
        # Apache 2.0 with the Commons Clause (ADR 0053).
        "iron-jarvis"
      ];
      description = ''
        Unfree AI agent CLIs that can be installed (Software Center, `tulsi`) once a
        person accepts their licence. Accepting is recorded in state.json
        (`acceptedLicenses`) and allows exactly that package through
        `nixpkgs.config.allowUnfreePredicate`. Agents cannot accept licences.
      '';
    };

    unfreeApps = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      # The Software Center's Unfree section (ADR 0054); categories.json lists the same.
      default = [
        "google-chrome"
        "microsoft-edge"
        "spotify"
        "discord"
        "slack"
        "zoom-us"
        "obsidian"
        "vscode"
        "postman"
        "anydesk"
        "dropbox"
        "lmstudio"
        "open-webui"
        # Turned on through programs.steam by tulsi-state.nix (ADR 0054 addendum).
        "steam"
      ];
      description = ''
        Unfree desktop apps that can be installed (the Software Center's Unfree
        section, `tulsi`) once a person accepts their licence, exactly as
        `unfreeAgents`. Accepting a licence is a person's act, never an agent's:
        tulsid refuses it from an agent.
      '';
    };

    wheelNoPassword = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Let members of `wheel` apply changes without entering a password.";
    };

    bootstrap = {
      enable = lib.mkEnableOption "generating a TulsiOS system flake in flakeDir on first start";

      source = lib.mkOption {
        type = lib.types.nullOr lib.types.path;
        default = null;
        description = "TulsiOS source tree the generated flake uses as its `tulsi` input. Set by the TulsiOS flake.";
      };

      hostModule = lib.mkOption {
        type = lib.types.str;
        example = "nix/hosts/vm";
        description = "Host module inside the TulsiOS source that the generated flake imports.";
      };
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = !cfg.bootstrap.enable || cfg.bootstrap.source != null;
        message = "tulsi.daemon.bootstrap.source must be set (use the TulsiOS flake's nixosModules.default).";
      }
    ];

    environment.systemPackages = [ cfg.package ];
    environment.etc."tulsi/tulsid.json".text = builtins.toJSON daemonConfig;

    services.dbus.packages = [ cfg.package ];
    security.polkit.enable = true;
    security.polkit.extraConfig = ''
      polkit.addRule(function (action, subject) {
        if (action.id.indexOf("org.tulsi.") !== 0) return polkit.Result.NOT_HANDLED;
        if (subject.user === "root") return polkit.Result.YES;
        ${lib.optionalString cfg.wheelNoPassword ''if (subject.isInGroup("wheel")) return polkit.Result.YES;''}
        return polkit.Result.NOT_HANDLED;
      });
    '';

    nix.settings.experimental-features = [
      "nix-command"
      "flakes"
    ];

    systemd.services.tulsid = {
      description = "TulsiOS system daemon";
      wantedBy = [ "multi-user.target" ];
      after = [
        "dbus.service"
        "polkit.service"
      ];
      path = [
        pkgs.git
        pkgs.coreutils
        pkgs.diffutils
        config.nix.package
        config.system.build.nixos-rebuild
        # bootctl, for changes on trial (ADR 0029).
        config.systemd.package
      ];
      environment.HOME = "/root";
      preStart = lib.optionalString cfg.bootstrap.enable bootstrapScript;
      # A rebuild started by tulsid must not restart tulsid halfway through.
      # Daemon updates take effect after the next reboot or manual restart.
      restartIfChanged = false;
      serviceConfig = {
        Type = "dbus";
        BusName = "org.tulsi.Manager1";
        ExecStart = "${cfg.package}/bin/tulsid --config /etc/tulsi/tulsid.json";
        Restart = "on-failure";
      };
    };
  };
}
