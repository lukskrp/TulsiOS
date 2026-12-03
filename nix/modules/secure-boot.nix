# tulsi.secureBoot: Secure Boot with this computer's own keys (ADR 0063), through
# Lanzaboote. Off unless the person turns it on in Drivers.
#
# What happens once it's on:
#   1. The next start (on trial, like a driver change) boots Lanzaboote's
#      systemd-boot entries. Secure Boot is still off in the firmware, so they start
#      before any key exists; that start makes the keys (/var/lib/sbctl).
#   2. Once the person keeps the change, the keys are put on the EFI partition for
#      enrolling, with Microsoft's (so Windows and graphics cards' firmware keep
#      starting), and everything there is signed with them. Not before: if the change
#      isn't kept, the system before (unsigned) must still start.
#   3. The person puts the firmware in Setup Mode (clears its Secure Boot keys) and
#      turns Secure Boot on; at the next start the boot menu enrolls the keys.
#
# TulsiOS's ISO is not signed (Microsoft signs only a distribution's own shim, whose
# key would then have to sign every kernel a machine builds; ADR 0063).
{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.tulsi.secureBoot;
  esp = config.boot.loader.efi.efiSysMountPoint;
  pki = config.boot.lanzaboote.pkiBundle;
  trialFile = "/var/lib/tulsi/trial.json";

  # What the Drivers app reads to show the next step; the keys themselves are root's.
  status = pkgs.writeShellScript "tulsi-secure-boot-status" ''
    set -u
    keys=false; ready=false
    [ -e ${pki}/keys/db/db.pem ] && keys=true
    [ -e ${esp}/loader/keys/auto/db.auth ] && ready=true
    mkdir -p /run/tulsi
    printf '{"keys": %s, "enrollReady": %s}\n' "$keys" "$ready" > /run/tulsi/secure-boot.json.tmp
    chmod 644 /run/tulsi/secure-boot.json.tmp
    mv /run/tulsi/secure-boot.json.tmp /run/tulsi/secure-boot.json
  '';

  # Lanzaboote's own auto-enrolling would put the keys on the EFI partition at the
  # first start, while the change is still on trial: going back then would enroll
  # them anyway and leave the system before unable to start. This waits for "kept".
  prepare = pkgs.writeShellScript "tulsi-secure-boot-prepare" ''
    set -eu
    PATH=${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.jq
        pkgs.sbctl
      ]
    }
    finish() { ${status}; }
    trap finish EXIT
    [ -e ${pki}/keys/db/db.pem ] || exit 0
    [ -e ${esp}/loader/keys/auto/db.auth ] && exit 0
    if [ -e ${trialFile} ]; then
      case "$(jq -r .state ${trialFile})" in
        pending|testing) echo "on trial: the keys wait until it is kept"; exit 0 ;;
      esac
    fi
    booted=$(readlink -f /run/booted-system)
    if [ "$booted" != "$(readlink -f /nix/var/nix/profiles/system)" ]; then
      echo "not the newest system: the keys wait"; exit 0
    fi
    work=$(mktemp -d); trap 'rm -rf "$work"; finish' EXIT
    cd "$work"
    # PK, KEK and db as signed EFI variables, with Microsoft's keys in KEK and db.
    sbctl enroll-keys --export auth --microsoft
    mkdir -p ${esp}/loader/keys/auto
    install -m 600 PK.auth KEK.auth db.auth ${esp}/loader/keys/auto/
    # Sign the boot loader and every entry with the keys.
    ${config.system.build.installBootLoader} "$booted"
    echo "ready: the next start in Setup Mode enrolls this computer's keys"
  '';
in
{
  options.tulsi.secureBoot.enable = lib.mkEnableOption ''
    Secure Boot with this computer's own keys (Lanzaboote): signed boot entries, and
    the keys made and enrolled for you once the firmware is in Setup Mode'';

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = !config.boot.loader.grub.enable;
        message = ''
          Secure Boot (tulsi.secureBoot) needs a computer that starts in UEFI mode with
          TulsiOS's UEFI boot loader (systemd-boot). This one uses GRUB.
        '';
      }
    ];

    # Lanzaboote installs its own (signed) systemd-boot.
    boot.loader.systemd-boot.enable = lib.mkForce false;
    boot.lanzaboote = {
      enable = true;
      pkiBundle = "/var/lib/sbctl";
      # (Its number of boot entries follows systemd-boot's, which tulsi.cleanup sets.)
      # Keys made at the first start; signing waits for them (allowUnsigned follows).
      autoGenerateKeys.enable = true;
      # The boot menu enrolls the keys by itself once they're on the EFI partition
      # and the firmware is in Setup Mode (not only in virtual machines).
      settings.secure-boot-enroll = "force";
    };

    environment.systemPackages = [ pkgs.sbctl ];

    systemd.services.tulsi-secure-boot-prepare = {
      description = "Prepare this computer's Secure Boot keys for enrolling, once kept";
      wantedBy = [ "multi-user.target" ];
      after = [
        "generate-sb-keys.service"
        "tulsid.service"
      ];
      unitConfig.RequiresMountsFor = esp;
      serviceConfig = {
        Type = "oneshot";
        ExecStart = prepare;
      };
    };
    # Keeping the change (tulsid removes or rewrites its trial file) prepares them at once.
    systemd.paths.tulsi-secure-boot-prepare = {
      wantedBy = [ "multi-user.target" ];
      pathConfig.PathChanged = dirOf trialFile;
    };

    systemd.services.tulsi-secure-boot-status = {
      description = "Secure Boot status for the Drivers app";
      wantedBy = [ "multi-user.target" ];
      after = [
        "generate-sb-keys.service"
        "tulsi-secure-boot-prepare.service"
      ];
      unitConfig.RequiresMountsFor = esp;
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        ExecStart = status;
      };
    };
  };
}
