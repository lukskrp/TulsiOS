# ADR 0063: Secure Boot with the computer's own keys, the way a person turns it on.
#
# The machine starts as installed (systemd-boot, Secure Boot off; its firmware is in
# Setup Mode, as after clearing the keys). Drivers turns Secure Boot on: the change
# waits for a restart, on trial, like a driver. Not kept, the system before comes
# back. Kept, the next start's boot menu enrolls this computer's keys, and from then
# on the firmware checks signatures. Turning it off is refused while it does.
#
# The rebuild is a stand-in that switches between two prebuilt systems, so no
# evaluation runs in the VM; the boot loaders, the keys, the firmware and tulsid's
# trial are real. The firmware is the test VMs' default, OVMFFull (Secure Boot,
# with SMM; it runs under WSL2's nested KVM too). OVMF with Secure Boot but without
# SMM hangs before showing anything.
{ self }:
let
  machine =
    {
      config,
      lib,
      pkgs,
      modulesPath,
      extendModules,
      ...
    }:
    let
      # The same machine with Secure Boot turned on: what the rebuild builds when
      # configuration.nix has it.
      secureSystem =
        (extendModules {
          modules = [
            {
              sbTest.isSecure = true;
              tulsi.secureBoot.enable = true;
              environment.etc."sb-test-variant".text = lib.mkForce "secure";
            }
          ];
        }).config.system.build.toplevel;
      bootRebuild = pkgs.writeShellScript "boot-rebuild" ''
        set -eu
        if grep -q 'tulsi.secureBoot.enable = true' /etc/nixos/configuration.nix; then
          sys=${if config.sbTest.isSecure then "/nonexistent" else secureSystem}
        else
          sys=$(cat /var/lib/sb-test/old)
        fi
        nix-env -p /nix/var/nix/profiles/system --set "$sys"
        "$sys/bin/switch-to-configuration" boot
      '';
    in
    {
      options.sbTest.isSecure = lib.mkOption {
        type = lib.types.bool;
        default = false;
      };

      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];

      config = {
        environment.etc."sb-test-variant".text = "plain";
        system.extraDependencies = lib.mkIf (!config.sbTest.isSecure) [ secureSystem ];
        virtualisation = {
          useBootLoader = true;
          useEFIBoot = true;
          memorySize = 1536;
          # (The default firmware, OVMFFull: Secure Boot, with SMM.)
        };
        boot.loader.systemd-boot.enable = true;
        boot.loader.efi.canTouchEfiVariables = true;
        boot.loader.timeout = lib.mkForce 0;
        tulsi.drivers.app.enable = true;
        tulsi.state = {
          enable = true;
          file = ./state-test.json;
        };
        tulsi.daemon = {
          enable = true;
          rebuildCommand = [ "${pkgs.coreutils}/bin/true" ];
          bootRebuildCommand = [ "${bootRebuild}" ];
          trialTimeout = 20;
        };
        environment.systemPackages = [
          pkgs.git
          pkgs.sbctl
        ];
      };
    };
in
{
  name = "secure-boot";

  nodes.machine = machine;

  testScript = ''
    import json

    def boot():
        machine.wait_for_unit("multi-user.target")
        machine.wait_for_unit("tulsid.service")

    def restart():
        machine.shutdown()
        # The boot menu restarts the machine itself after enrolling the keys.
        machine.start(allow_reboot=True)
        boot()

    def variant():
        return machine.succeed("cat /etc/sb-test-variant").strip()

    def trial():
        return json.loads(machine.succeed("tulsi trial status --json"))

    def wait_state(state):
        machine.wait_until_succeeds(
            f"tulsi trial status --json | grep -q '\"state\":\"{state}\"'", timeout=180)

    def secure_boot_row():
        rows = json.loads(machine.succeed("tulsi-drivers list --json"))["rows"]
        return next(r for r in rows if r["kind"] == "secureboot")

    def choose():
        status, out = machine.execute("tulsi-drivers set secure-boot 2>&1")
        assert status == 3 and "BitLocker" in out, out  # the person's choice, said first
        out = machine.succeed("tulsi-drivers set secure-boot --accept-firmware-keys 2>&1")
        print(out)
        assert "takes effect when you restart" in out, out
        t = trial()
        assert t["state"] == "pending", t
        return t

    machine.start(allow_reboot=True)

    with subtest("installed: systemd-boot, Secure Boot off, the firmware in Setup Mode"):
        boot()
        assert variant() == "plain"
        status = machine.succeed("bootctl status 2>&1")
        print(status)
        assert "Secure Boot: disabled (setup)" in status, status
        row = secure_boot_row()
        assert row["status"] == "Off." and not row["extras"][0]["on"], row
        machine.succeed("mkdir -p /var/lib/sb-test && readlink -f /run/booted-system > /var/lib/sb-test/old")
        machine.succeed("test -e /nix/var/nix/profiles/system || nix-env -p /nix/var/nix/profiles/system --set $(cat /var/lib/sb-test/old)")

    with subtest("turned on: the signed system starts once; not kept, the one before comes back"):
        t = choose()
        entries = json.loads(machine.succeed("bootctl list --json=short 2>/dev/null"))
        print(entries)

        def entry_of(generation):
            system = machine.succeed(f"readlink -f /nix/var/nix/profiles/system-{generation}-link").strip()
            return next(e["id"] for e in entries if f"init={system}/init" in e.get("options", ""))

        efivar = "/sys/firmware/efi/efivars/LoaderEntry{}-4a67b082-0a4c-41cf-b6c7-440b29bb8c4f"
        new_entry, old_entry = entry_of(t["newGeneration"]), entry_of(t["oldGeneration"])
        # Lanzaboote's signed entries (EFI/Linux/*.efi) are found by their system too.
        assert new_entry.endswith(".efi"), new_entry
        machine.succeed(f"tr -d '\\0' < {efivar.format('OneShot')} | grep -qF '{new_entry}'")
        machine.succeed(f"tr -d '\\0' < {efivar.format('Default')} | grep -qF '{old_entry}'")
        restart()
        assert variant() == "secure"
        wait_state("testing")
        machine.wait_for_unit("tulsi-secure-boot-status.service")
        # Keys made, but not put out for enrolling while the change is on trial.
        assert json.loads(machine.succeed("cat /run/tulsi/secure-boot.json")) == {"keys": True, "enrollReady": False}
        machine.fail("test -e /boot/loader/keys/auto/db.auth")
        # Restarting without keeping it: back to the system before, and undone.
        restart()
        assert variant() == "plain"
        wait_state("reverted")
        assert "secureBoot" not in machine.succeed("cat /etc/nixos/configuration.nix 2>/dev/null || true")
        assert "Secure Boot: disabled (setup)" in machine.succeed("bootctl status 2>&1")
        machine.succeed("tulsi trial dismiss")

    with subtest("kept: the next start enrolls the keys, and the firmware checks signatures"):
        choose()
        restart()
        assert variant() == "secure"
        wait_state("testing")
        print(machine.succeed("tulsi-drivers keep"))
        assert trial()["state"] == "none"
        # Kept: the keys go out for enrolling, and everything is signed with them.
        machine.wait_until_succeeds("grep -q '\"enrollReady\": true' /run/tulsi/secure-boot.json", timeout=120)
        verify = machine.succeed("sbctl verify 2>&1")
        print(verify)
        # The boot loader and every entry are signed. (Kernels aren't: each signed
        # entry checks its kernel by a hash it carries.)
        signed = [l for l in verify.splitlines() if "/EFI/Linux/" in l or "systemd-boot" in l or "BOOTX64" in l]
        assert len(signed) >= 3 and all("is signed" in l for l in signed), verify
        row = secure_boot_row()
        assert "boot menu adds" in row["status"], row
        # The boot menu enrolls the keys (with Microsoft's), restarts, and starts TulsiOS.
        restart()
        assert variant() == "secure"
        status = machine.succeed("bootctl status 2>&1")
        print(status)
        assert "Secure Boot: enabled (user)" in status, status
        keys = machine.succeed("sbctl status 2>&1")
        print(keys)
        assert "microsoft" in keys.lower(), keys
        row = secure_boot_row()
        assert row["status"] == "On, with this computer's own keys.", row

    with subtest("turning it off waits for the firmware: the usual boot loader isn't signed"):
        status, out = machine.execute("tulsi-drivers set --off secure-boot 2>&1")
        print(out)
        assert status == 1 and "firmware" in out, out
        assert "tulsi.secureBoot.enable = true" in machine.succeed("cat /etc/nixos/configuration.nix")
  '';
}
