# tulsi.windowsBox: Windows Box, a Windows virtual machine whose programs open as
# ordinary windows (ADR 0060). For the Windows programs Bottles can't run.
#
# - The app (`tulsi.windowsBox.app`, on with every desktop) explains it, checks the
#   computer, and turns the rest on through `tulsi config` when the person asks.
# - `tulsi.windowsBox.enable` (off by default) adds rootless Podman, FreeRDP 3 (the
#   X11 client, whose RemoteApp support XLibre suits) and the pinned container image:
#   dockur/windows (MIT), QEMU/KVM in a container. TulsiOS never ships Windows itself:
#   dockur downloads it from Microsoft on the person's computer, or uses their own ISO.
# - Each person's Windows runs from the systemd user unit tulsi-windows-box.service
#   (started by the app on demand; RDP on 127.0.0.1 only), and a timer shuts it down
#   when nobody has used it for a while.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.windowsBox;
  anyDesktop = config.ocimum.desktop.enable || config.tulsi.hyprland.enable || config.tulsi.cosmic.enable || config.tulsi.kde.enable || config.sonic.desktop.enable || config.tulsi.dwm.enable;
  app = pkgs.callPackage ../packages/tulsi-windows-box.nix { };
  podman = config.virtualisation.podman.package;
in
{
  options.tulsi.windowsBox = {
    app = lib.mkOption {
      type = lib.types.bool;
      default = anyDesktop && !config.tulsi.installer.enable;
      defaultText = lib.literalMD "on with any TulsiOS desktop, except the live installer";
      description = "The Windows Box app in the menu (it offers to turn Windows Box on).";
    };
    enable = lib.mkEnableOption ''
      Windows Box: a Windows virtual machine (dockur/windows under rootless Podman)
      whose programs open as ordinary windows through FreeRDP'';
    image = lib.mkOption {
      type = lib.types.package;
      # dockur/windows 6.06 (2026-10-05), pinned by digest. scripts/upkeep.sh reports
      # newer releases (ADR 0059).
      default = pkgs.dockerTools.pullImage {
        imageName = "ghcr.io/dockur/windows";
        imageDigest = "sha256:16fd7c39a3e48bb946d29c59dc6015942e5b900a1fa5d7e5552053bfc48ee2ea";
        hash = "sha256-kAk79TnnupdsDIh1xKRTS6kPlYuROgDSU876DQ92qyg=";
        finalImageName = "ghcr.io/dockur/windows";
        finalImageTag = "6.06";
        os = "linux";
        arch = "amd64";
      };
      defaultText = lib.literalMD "dockur/windows 6.06, pinned by digest";
      description = "The container image (a docker-archive tarball) that runs Windows.";
    };
    imageName = lib.mkOption {
      type = lib.types.str;
      default = "ghcr.io/dockur/windows:6.06";
      description = "The name the image has once loaded into Podman.";
    };
  };

  config = lib.mkMerge [
    (lib.mkIf (cfg.app || cfg.enable) {
      environment.systemPackages = [ app ];
    })

    (lib.mkIf cfg.enable {
      assertions = [
        {
          assertion = pkgs.stdenv.hostPlatform.isx86_64;
          message = "Windows Box runs x86-64 Windows, so it needs an x86-64 computer.";
        }
      ];

      virtualisation.podman.enable = true;
      environment.systemPackages = [ pkgs.freerdp ];

      environment.etc."tulsi/windows-box.json".text = builtins.toJSON {
        image = {
          name = cfg.imageName;
          archive = "${cfg.image}";
        };
        freerdp = "${pkgs.freerdp}/bin/xfreerdp";
      };

      # Rootless QEMU needs /dev/kvm. systemd's own rule already makes it 0666; this
      # says so for TulsiOS, in case a module narrows it to the kvm group.
      services.udev.extraRules = ''
        KERNEL=="kvm", MODE="0666"
      '';

      systemd.user.services.tulsi-windows-box = {
        description = "Windows Box: this person's Windows virtual machine";
        # newuidmap/newgidmap (rootless Podman) and podman itself.
        path = [
          "/run/wrappers"
          podman
        ];
        serviceConfig = {
          ExecStart = "${app}/bin/tulsi-windows-box container-run";
          ExecStop = "${podman}/bin/podman stop --ignore -t 120 tulsi-windows-box";
          # Windows shuts down cleanly in up to two minutes (dockur's stop timeout).
          TimeoutStopSec = 150;
          # The first start loads the image and downloads Windows.
          TimeoutStartSec = "infinity";
          Restart = "no";
        };
      };

      systemd.user.services.tulsi-windows-box-idle = {
        description = "Windows Box: shut Windows down when it hasn't been used for a while";
        path = [
          "/run/wrappers"
          podman
          pkgs.procps
        ];
        serviceConfig = {
          Type = "oneshot";
          ExecStart = "${app}/bin/tulsi-windows-box idle-check";
        };
      };
      systemd.user.timers.tulsi-windows-box-idle = {
        description = "Windows Box: check every five minutes whether Windows is still used";
        wantedBy = [ "timers.target" ];
        timerConfig = {
          OnActiveSec = "5min";
          OnUnitActiveSec = "5min";
        };
      };
    })
  ];
}
