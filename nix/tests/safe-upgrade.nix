# ADR 0056: an upgrade takes effect at the next restart, on trial, and tulsid's
# health check decides. A healthy release is kept with no question asked; one
# that breaks a service is undone, so the restart after brings back the release
# before.
#
# A local git repo stands in for the release branch (as in checks.tulsid), and
# the boot rebuild is a stand-in that boots one of three prebuilt systems by the
# release flake.lock pins: the one this machine started with, a good new one,
# and a bad one with a service that fails at every start. The boot entries,
# systemd-boot and tulsid's trial and health check are real.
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
      variant =
        name: extra:
        (extendModules {
          modules = [
            {
              safeUpgradeTest.isNew = true;
              environment.etc."upgrade-test-variant".text = lib.mkForce name;
            }
            extra
          ];
        }).config.system.build.toplevel;
      good = variant "good" { };
      bad = variant "bad" {
        systemd.services.broken-on-purpose = {
          wantedBy = [ "multi-user.target" ];
          serviceConfig.Type = "oneshot";
          script = "echo 'this release is broken' >&2; exit 1";
        };
      };
      # The same in every variant: the prebuilt systems' paths are in files the
      # first start (the "old" system, which knows them) leaves behind.
      bootRebuild = pkgs.writeShellScript "boot-rebuild" ''
        set -eu
        lock=/etc/nixos/flake.lock
        t=/var/lib/upgrade-test
        if [ -e $t/bad ] && grep -q "$(cat $t/bad)" $lock; then
          sys=$(cat $t/bad-system)
        elif [ -e $t/good ] && grep -q "$(cat $t/good)" $lock; then
          sys=$(cat $t/good-system)
        else
          sys=$(cat /var/lib/upgrade-test/old)
        fi
        nix-env -p /nix/var/nix/profiles/system --set "$sys"
        "$sys/bin/switch-to-configuration" boot
      '';
    in
    {
      options.safeUpgradeTest.isNew = lib.mkOption {
        type = lib.types.bool;
        default = false;
      };

      imports = [ self.nixosModules.default ];

      config = {
        environment.etc."upgrade-test-variant".text = "old";
        system.extraDependencies = lib.mkIf (!config.safeUpgradeTest.isNew) [
          good
          bad
        ];
        environment.etc."upgrade-test/good-system" = lib.mkIf (!config.safeUpgradeTest.isNew) {
          text = "${good}";
        };
        environment.etc."upgrade-test/bad-system" = lib.mkIf (!config.safeUpgradeTest.isNew) {
          text = "${bad}";
        };
        virtualisation.useBootLoader = true;
        virtualisation.useEFIBoot = true;
        virtualisation.memorySize = 1536;
        boot.loader.systemd-boot.enable = true;
        boot.loader.efi.canTouchEfiVariables = true;
        tulsi.state = {
          enable = true;
          file = ./state-test.json;
        };
        tulsi.daemon = {
          enable = true;
          rebuildCommand = [ "${pkgs.coreutils}/bin/true" ];
          bootRebuildCommand = [ "${bootRebuild}" ];
          healthWait = 30;
        };
        environment.systemPackages = [ pkgs.git ];
      };
    };
in
{
  name = "safe-upgrade";

  nodes.machine = machine;

  testScript = ''
    import json

    nix = "nix --extra-experimental-features 'nix-command flakes'"
    commit = "git -c user.name=t -c user.email=t@t commit -q"

    def boot():
        machine.wait_for_unit("multi-user.target")
        machine.wait_for_unit("tulsid.service")

    def variant():
        return machine.succeed("cat /etc/upgrade-test-variant").strip()

    def trial():
        return json.loads(machine.succeed("tulsi trial status --json"))

    def restart():
        machine.shutdown()
        machine.start()
        boot()

    def wait_state(state):
        machine.wait_until_succeeds(
            f"tulsi trial status --json | grep -q '\"state\":\"{state}\"'", timeout=300)

    def release(version, mark):
        machine.succeed(
            f"echo {version} > /srv/tulsios/VERSION",
            f"cd /srv/tulsios && {commit} -am {version}",
            f"git -C /srv/tulsios rev-parse HEAD > /var/lib/upgrade-test/{mark}",
        )

    boot()
    assert variant() == "old"
    machine.succeed(
        "mkdir -p /var/lib/upgrade-test",
        "readlink -f /run/booted-system > /var/lib/upgrade-test/old",
        "cp /etc/upgrade-test/good-system /etc/upgrade-test/bad-system /var/lib/upgrade-test/",
        "test -e /nix/var/nix/profiles/system || nix-env -p /nix/var/nix/profiles/system --set $(cat /var/lib/upgrade-test/old)",
        # The system flake follows a local release branch.
        "mkdir -p /srv/tulsios",
        "git -C /srv/tulsios init -q -b stable",
        "echo 0.1.0 > /srv/tulsios/VERSION",
        "echo '{ outputs = _: { }; }' > /srv/tulsios/flake.nix",
        f"cd /srv/tulsios && git add -A && {commit} -m r1",
        "printf '%s\\n' '{' '  inputs.tulsi.url = \"git+file:///srv/tulsios?ref=stable\";' "
        "'  outputs = _: { };' '}' > /etc/nixos/flake.nix",
        f"cd /etc/nixos && {nix} flake lock path:/etc/nixos",
        f"cd /etc/nixos && git add flake.nix flake.lock && {commit} -m 'follow the release branch'",
    )

    with subtest("a healthy upgrade is kept after the restart, with no question asked"):
        release("0.2.0", "good")
        out = machine.succeed("tulsi upgrade 2>&1")
        print(out)
        assert "Restart the computer to finish" in out, out
        t = trial()
        assert t["state"] == "pending" and t["kind"] == "upgrade", t
        assert "failedUnits" in t["before"], t
        restart()
        assert variant() == "good"
        wait_state("kept")
        out = machine.succeed("tulsi trial status")
        print(out)
        assert "everything that worked before still works" in out, out
        machine.succeed("tulsi trial dismiss")
        # Kept: the next start is the new release, as the boot loader's default.
        restart()
        assert variant() == "good"
        assert trial()["state"] == "none"

    with subtest("an upgrade that breaks a service is undone; the restart after goes back"):
        release("0.3.0", "bad")
        machine.succeed("tulsi upgrade 2>&1")
        restart()
        assert variant() == "bad"
        wait_state("reverted")
        t = trial()
        print(t["notice"])
        assert "broken-on-purpose.service" in t["notice"], t
        commits = machine.succeed("git -C /etc/nixos log --format=%s -2")
        assert commits.splitlines()[0].startswith("tulsi: undo upgrade TulsiOS 0.2.0"), commits
        machine.succeed("grep -q $(cat /var/lib/upgrade-test/good) /etc/nixos/flake.lock")
        restart()
        assert variant() == "good"

    with subtest("upgrade --now switches at once, without a trial"):
        out = machine.succeed("tulsi trial dismiss && tulsi upgrade --now 2>&1")
        print(out)
        assert trial()["state"] == "none"
  '';
}
