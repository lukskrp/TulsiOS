# Installing TulsiOS onto an empty disk, offline, the way Calamares does it:
# partition, then tulsi-install-system (system flake + nixos-install). Then the
# disk boots on its own (UEFI, systemd-boot), shows only the chosen desktop,
# logs in through the greeter, and its /etc/nixos flake evaluates to exactly the
# running system. Modelled on nixpkgs' nixos/tests/installer.nix.
#
# references: the reference installs whose closures the installer carries. By
# default one made for this test (same desktop, QEMU); the ISO's own
# (nix/hosts/iso/references.nix) in checks.install-iso-references.
#
# SonicDE is not on the ISO (ADR 0020): for desktop = "sonic" the installer carries
# only its build tools, and a `cache` node stands in for the TulsiOS cache, serving
# the reference install's closure and rebuild inputs with Harmonia (nix-serve needs
# Nix's Perl bindings, which tulsipkgs' Nix does not build).
{
  self,
  desktop,
  references ? null,
}:
let
  lib = self.inputs.nixpkgs.lib;
  version = lib.fileContents ../../VERSION;
  password = "tulsi";
  # openssl passwd -6 -salt tulsitest tulsi
  passwordHash = "$6$tulsitest$hSDNyVECxMk8PT61eFiFl4gsk0dgTfjOV1/9mBo0S6nVIJD.pFbfmir74OxoAP2ooaRlBdWZZ5V4birKT7nrR1";

  # A TulsiOS install like the one the test makes, so its closure (the desktop,
  # the kernel, …) is in the installer's store and nixos-install only builds what
  # differs per machine.
  reference = lib.nixosSystem {
    modules = [
      self.nixosModules.default
      ../hosts/desktop
      (
        { modulesPath, ... }:
        {
          imports = [
            (modulesPath + "/profiles/qemu-guest.nix")
            (modulesPath + "/testing/test-instrumentation.nix")
          ];
          networking.hostName = "reference";
          tulsi.desktop.session = desktop;
          # The installer's default (the "Media" page, ADR 0035), as in
          # nix/lib/reference-system.nix: without it, installing has to build the
          # codecs' packages (7-Zip needs an assembler toolchain) with no network.
          tulsi.codecs.enable = true;
          boot.loader.systemd-boot.enable = true;
          boot.loader.efi.canTouchEfiVariables = true;
          fileSystems."/" = {
            device = "/dev/disk/by-label/nixos";
            fsType = "ext4";
          };
          fileSystems."/boot" = {
            device = "/dev/disk/by-label/ESP";
            fsType = "vfat";
          };
          users.users.reference = {
            isNormalUser = true;
            extraGroups = [
              "networkmanager"
              "wheel"
              "lp"
              "scanner"
            ];
          };
          system.stateVersion = lib.trivial.release;
        }
      )
    ];
  };

  refs = if references == null then [ reference ] else references;
  online = builtins.elem desktop [ "sonic" "cosmic" "kde" "dwm" ];
  rebuildInputs = lib.concatMap (import ../lib/offline-rebuild-inputs.nix) refs;

  sessionChecks =
    {
      dwm = [ ''target.wait_until_succeeds("pgrep -u alice -x dwm", timeout=300)'' ];
      hyprland = [
        ''target.wait_until_succeeds("pgrep -u alice -f Hyprland", timeout=300)''
        ''target.wait_until_succeeds("pgrep -u alice -f quickshell", timeout=180)''
        ''target.wait_until_succeeds("su - alice -c 'XDG_RUNTIME_DIR=/run/user/$(id -u) HYPRLAND_INSTANCE_SIGNATURE=$(ls -1 /run/user/$(id -u)/hypr/ | head -n 1) hyprctl layers -j' | grep -q omarchy-bar", timeout=180)''
      ];
      ocimum = [
        ''target.wait_until_succeeds("pgrep -u alice -f cinnamon-session", timeout=300)''
        ''target.wait_until_succeeds("su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval Main.runState' | grep -q 'true,..2'", timeout=180)''
      ];
      cosmic = [ ''target.wait_until_succeeds("pgrep -u alice -f cosmic-comp", timeout=300)'' ];
      kde = [ ''target.wait_until_succeeds("pgrep -u alice -f kwin_wayland", timeout=300)'' ];
      sonic = [ ''target.wait_until_succeeds("pgrep -u alice -f bin/sonicshell", timeout=300)'' ];
    }
    .${desktop};
  sessionCheck = lib.concatStringsSep "\n    " sessionChecks;
  # A store path only the chosen desktop has, and the other desktops' ones.
  desktopPaths = {
    ocimum = "-cinnamon-[0-9]";
    hyprland = "-hyprland-[0-9]";
    cosmic = "-cosmic-comp-[0-9]";
    kde = "-plasma-workspace-6\\.8\\.3";
    dwm = "-dwm-[0-9]";
    sonic = "-silver-[0-9]";
  };
  ownDesktop = desktopPaths.${desktop};
  otherDesktops = lib.concatStringsSep "|" (lib.attrValues (removeAttrs desktopPaths [ desktop ]));
in
{
  name = "install-${desktop}" + lib.optionalString (references != null) "-iso-references";

  nodes =
    lib.optionalAttrs online {
      # The TulsiOS cache: serves the SonicDE install's closure (unsigned, test only).
      cache =
        { ... }:
        {
          services.harmonia.cache.enable = true;
          networking.firewall.allowedTCPPorts = [ 5000 ];
          system.extraDependencies = map (r: r.config.system.build.toplevel) refs ++ rebuildInputs;
        };
    }
    // {
      # The live system that installs (stands in for the ISO).
      installer =
        { modulesPath, pkgs, ... }:
        {
          imports = [
            self.nixosModules.default
          ];
          # Not nixpkgs' installation-device/base profiles: they set nixpkgs.overlays
          # (test nodes share one read-only pkgs) and ZFS, which TulsiOS's 7.3 kernel lacks.
          environment.systemPackages = [
            pkgs.parted
            pkgs.dosfstools
            pkgs.e2fsprogs
            pkgs.curl
          ];
          tulsi.installer = {
            enable = true;
            # SonicDE: only the build tools; the system comes from the cache.
            offlineSystems = lib.optionals (!online) (map (r: r.config.system.build.toplevel) refs);
            buildDependencies = import ../lib/install-closure.nix pkgs ++ lib.optionals (!online) rebuildInputs;
          };
          nix.settings = {
            substituters = lib.mkForce (lib.optional online "http://cache:5000");
            require-sigs = !online;
            hashed-mirrors = null;
            connect-timeout = 1;
          };
          hardware.enableAllFirmware = lib.mkForce false;

          # Boots from a small /dev/vdb; /dev/vda is the target disk, shared with `target`.
          virtualisation.emptyDiskImages = [ 1024 ];
          virtualisation.rootDevice = "/dev/vdb";
          virtualisation.fileSystems."/".autoFormat = true;
          virtualisation.diskImage = "./target.qcow2";
          virtualisation.diskSize = 24 * 1024;
          virtualisation.memorySize = 4096;
          virtualisation.cores = 4;
          virtualisation.useEFIBoot = true;
          # OVMFFull needs SMM (q35,smm=on), which nested KVM under Hyper-V/WSL2
          # cannot enter ("KVM: entry failed"); plain OVMF has no secure boot and no SMM.
          virtualisation.efi.OVMF = pkgs.OVMF;
        };

      # The installed disk, booted through its own boot loader.
      target =
        { pkgs, ... }:
        {
          virtualisation.useBootLoader = true;
          virtualisation.useEFIBoot = true;
          virtualisation.efi.OVMF = pkgs.OVMF;
          virtualisation.useDefaultFilesystems = false;
          virtualisation.efi.keepVariables = false;
          virtualisation.fileSystems."/" = {
            device = "/dev/disk/by-label/this-is-not-real-and-will-never-be-used";
            fsType = "ext4";
          };
          virtualisation.diskImage = "./target.qcow2";
          virtualisation.diskSize = 24 * 1024;
          virtualisation.memorySize = 4096;
          virtualisation.cores = 4;
        };
    };

  testScript = ''
    import json

    args = ("--root /mnt --desktop ${desktop} --hostname tulsi-box --user alice --full-name 'Alice Tester' "
            "--hashed-password '${passwordHash}' --timezone Europe/Stockholm --locale en_US.UTF-8 "
            "--keyboard-layout se --boot uefi")

    ${lib.optionalString online ''
      cache.start()
      cache.wait_for_unit("harmonia.socket")
      cache.wait_for_open_port(5000)
    ''}
    installer.start()
    installer.wait_for_unit("multi-user.target")
    installer.succeed("udevadm settle")
    ${lib.optionalString online ''
      with subtest("SonicDE is not on the installer: it comes from the cache"):
          installer.fail("nix-store -qR /run/current-system | grep -E -- '${ownDesktop}'")
          installer.succeed("curl -sf --max-time 30 http://cache:5000/nix-cache-info")
    ''}

    with subtest("partition: EFI system partition and an ext4 root"):
        installer.succeed(
            "flock /dev/vda parted --script /dev/vda -- mklabel gpt"
            + " mkpart ESP fat32 1M 512MiB set 1 esp on"
            + " mkpart primary ext4 512MiB -1MiB",
            "udevadm settle",
            "mkfs.vfat -n ESP /dev/vda1",
            "mkfs.ext4 -L nixos /dev/vda2",
            "mkdir -p /mnt",
            "mount LABEL=nixos /mnt",
            "mkdir -p /mnt/boot",
            "mount LABEL=ESP /mnt/boot",
        )

    with subtest("tulsi-install-system writes the system flake"):
        installer.fail("tulsi-install-system --root /mnt --desktop gnome --user alice --write-only")
        installer.fail("tulsi-install-system --root /mnt --hostname 'bad host' --user alice --write-only")
        installer.succeed(f"tulsi-install-system {args} --write-only >&2")
        config = installer.succeed("cat /mnt/etc/nixos/configuration.nix")
        print(config)
        assert 'tulsi.desktop.session = "${desktop}";' in config, config
        assert 'networking.hostName = "tulsi-box";' in config, config
        flake = installer.succeed("cat /mnt/etc/nixos/flake.nix")
        # Follows the release branch (ADR 0017), pinned to the source the installer
        # carries, which is found in the store by its narHash: no network needed.
        assert 'inputs.tulsi.url = "github:lukskrp/TulsiOS/stable";' in flake, flake
        assert '"''${tulsi}/nix/hosts/desktop"' in flake, flake
        lock = json.loads(installer.succeed("cat /mnt/etc/nixos/flake.lock"))
        assert lock["nodes"]["tulsi"]["original"]["ref"] == "stable", lock
        assert lock["nodes"]["tulsi"]["locked"]["narHash"] == "${self.narHash}", lock
        installer.succeed("grep -q packages /mnt/etc/nixos/tulsi/state.json")
        installer.succeed("grep -q 'fileSystems.\"/\"' /mnt/etc/nixos/hardware-configuration.nix")
        # Let the test driver talk to the installed system, like nixpkgs' installer tests.
        installer.succeed(
            "sed -i 's|(modulesPath + \"/profiles/qemu-guest.nix\")|&"
            " (modulesPath + \"/testing/test-instrumentation.nix\")|' /mnt/etc/nixos/hardware-configuration.nix",
            "grep -q test-instrumentation /mnt/etc/nixos/hardware-configuration.nix",
        )

    with subtest("nixos-install, ${if online then "from the cache" else "offline"}"):
        installer.succeed(f"tulsi-install-system {args} --keep-hardware-config >&2", timeout=3600)
        installer.succeed("test -e /mnt/boot/loader/loader.conf")
        installer.succeed("umount -R /mnt")
        installer.succeed("sync")
        installer.shutdown()

    # The same disk, booting on its own.
    target.state_dir = installer.state_dir
    target.start()
    target.wait_for_unit("multi-user.target")

    with subtest("the installed machine is the one we asked for"):
        assert target.succeed("hostname").strip() == "tulsi-box"
        assert target.succeed("readlink /etc/localtime").strip().endswith("Europe/Stockholm")
        target.succeed("nix-store -qR /run/current-system | grep -E -- '${ownDesktop}'")
        target.fail("nix-store -qR /run/current-system | grep -E -- '${otherDesktops}'")

    with subtest("tulsid keeps /etc/nixos in git, and the flake rebuilds this very system"):
        target.wait_for_unit("tulsid.service")
        target.wait_until_succeeds("test -d /etc/nixos/.git")
        target.succeed("tulsi history >&2")
        built = target.succeed(
            "nix --extra-experimental-features 'nix-command flakes' eval --raw "
            "/etc/nixos#nixosConfigurations.tulsi-box.config.system.build.toplevel.outPath"
        ).strip()
        running = target.succeed("readlink -f /run/current-system").strip()
        assert built == running, f"{built} != {running}"

    with subtest("the machine knows its release and the branch it follows (offline: no crash)"):
        target.succeed("grep -qx 'TULSIOS_VERSION=\"${version}\"' /etc/os-release")
        out = target.succeed("tulsi upgrade --check")
        print(out)
        assert "TulsiOS ${version}" in out, out
        assert "follows github:lukskrp/TulsiOS/stable" in out, out
        assert "cannot check for a newer release" in out, out

    with subtest("logs in through the greeter into ${desktop}"):
        target.wait_for_unit("greetd.service")
        target.wait_until_succeeds("pgrep -u greeter -f 'ocimum-greeter --config'", timeout=180)
        target.wait_until_succeeds("journalctl -b -t ocimum-greeter | grep -q 'ocimum-greeter: ready'", timeout=120)
        target.sleep(2)
        target.send_chars("alice\n")
        target.sleep(1)
        target.send_chars("${password}\n")
        ${sessionCheck}
        target.sleep(5)
        target.screenshot("installed_${desktop}")

    target.shutdown()
  '';
}
