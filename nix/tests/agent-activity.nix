# ADR 0055: Agent Activity. An agent's system change is recorded in Starah's audit
# with its commit and who approved it; an agent's session on a person's folder is
# bracketed by snapshots of /home, so what it changed is listed and can be put
# back; the app shows both, and an undone change as undone.
{ self }:
{
  name = "agent-activity";

  nodes.machine =
    { modulesPath, pkgs, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/x11.nix")
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      users.users.alice.extraGroups = [ "wheel" ];
      test-support.displayManager.auto.user = "alice";
      virtualisation.memorySize = 2048;
      virtualisation.emptyDiskImages = [ 2048 ];
      virtualisation.fileSystems."/home" = {
        device = "/dev/vdb";
        fsType = "btrfs";
        autoFormat = true;
      };
      boot.supportedFilesystems = [ "btrfs" ];

      tulsi.homeSnapshots.enable = true;
      tulsi.welcome.enable = true;
      tulsi.state = {
        enable = true;
        file = ./state-test.json;
      };
      tulsi.daemon = {
        enable = true;
        # alice's own undo, from a `su` shell (not an active local session).
        wheelNoPassword = true;
        rebuildCommand = [
          "${pkgs.writeShellScript "fake-rebuild" ''
            echo "rebuilding from $PWD"
          ''}"
        ];
      };
      services.starah = {
        enable = true;
        session.enable = false;
      };
      tulsi.agentGating.extraAgents = [ "claude" ];
      # A stand-in for Claude Code: it adds, changes and removes files in the project.
      tulsi.agentGating.packages.claude = pkgs.writeShellScriptBin "claude" ''
        echo "agent's work" > made-by-claude
        echo v2 > main.py
        rm -f old.txt
      '';
      security.polkit.extraConfig = ''
        polkit.addRule(function(action, subject) {
          if (action.id.indexOf("org.starah.") == 0 && subject.isInGroup("wheel")) {
            return polkit.Result.YES;
          }
        });
      '';
      environment.systemPackages = [
        pkgs.git
        pkgs.jq
      ];
      environment.etc."agent-test/claude.sh".source = pkgs.writeShellScript "claude-session" ''
        cd /home/alice/proj && exec script -qec claude /dev/null
      '';
    };

  testScript = ''
    state = "/etc/nixos/tulsi/state.json"
    env = ""

    def alice(cmd):
        return f"su - alice -c '{env} {cmd}'"

    def audit(event):
        out = machine.succeed(alice("starah audit 200"))
        return [line for line in out.splitlines() if f'"event":"{event}"' in line]

    machine.wait_for_unit("multi-user.target")
    machine.wait_for_unit("tulsi-home-snapshots-setup.service")
    machine.wait_for_unit("tulsid.service")
    machine.wait_for_unit("starahd.service")
    # The btrfs /home disk is mounted after the accounts were made, and after
    # alice's automatic login: give her a home, then log her in again.
    machine.succeed("install -d -m700 -o alice -g users /home/alice")
    machine.succeed("systemctl restart display-manager")
    machine.succeed(alice("mkdir -p ~/proj && echo v1 > ~/proj/main.py && echo old > ~/proj/old.txt"))

    with subtest("an agent's install is recorded with its commit and who approved it"):
        machine.succeed(alice("CLAUDECODE=1 tulsi install cowsay >/tmp/install.out 2>&1 &"))
        machine.wait_until_succeeds(alice("starah requests") + " | grep -q cowsay", timeout=60)
        rid = machine.succeed(alice("starah requests")).strip().splitlines()[-1].split("\t")[0]
        machine.succeed(alice(f"starah approve {rid}"))
        machine.wait_until_succeeds(f"grep -q cowsay {state}", timeout=60)
        commit = machine.succeed("git -C /etc/nixos rev-parse --short HEAD").strip()
        machine.wait_until_succeeds(alice("starah audit 200") + f" | grep '\"event\":\"change\"' | grep -q {commit}", timeout=30)
        change = audit("change")[-1]
        machine.log(change)
        assert '"approved_by":"alice"' in change, change
        assert '"summary":"tulsi: install cowsay"' in change, change

    with subtest("a session on alice's folder is bracketed by snapshots"):
        machine.succeed(alice("/etc/agent-test/claude.sh"))
        machine.succeed(alice("test -e ~/proj/made-by-claude && ! test -e ~/proj/old.txt"))
        machine.wait_until_succeeds(alice("starah audit 200") + " | grep -q '\"event\":\"snapshots\"'", timeout=120)
        snaps = audit("snapshots")[-1]
        machine.log(snaps)
        assert '"post":null' not in snaps, snaps

    with subtest("tulsi-agent-activity lists the change, the session and its files"):
        out = machine.succeed(alice("tulsi-agent-activity --list --files"))
        machine.log(out)
        assert "Install cowsay" in out and "approved by alice" in out, out
        assert "Worked in /home/alice/proj" in out, out
        assert "added    /home/alice/proj/made-by-claude" in out, out
        assert "changed  /home/alice/proj/main.py" in out, out
        assert "removed  /home/alice/proj/old.txt" in out, out

    with subtest("Agent Activity's window"):
        machine.wait_for_x()
        machine.wait_until_succeeds("pgrep -u alice -o icewm", timeout=300)
        wm = machine.succeed("pgrep -u alice -o icewm").strip()
        session = dict(
            line.split("=", 1)
            for line in machine.succeed(f"tr '\\0' '\\n' < /proc/{wm}/environ").splitlines()
            if "=" in line
        )
        env = " ".join(f"{k}={session[k]}" for k in ["DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS"] if k in session)
        machine.succeed(alice("tulsi-agent-activity >/tmp/activity.log 2>&1 &"))
        machine.wait_until_succeeds(alice("xwininfo -root -tree 2>/dev/null") + " | grep -qF 'Agent Activity'", timeout=60)
        machine.sleep(3)
        machine.fail("grep -q Traceback /tmp/activity.log")
        machine.screenshot("agent-activity")

    with subtest("an undone change shows as undone"):
        machine.succeed(alice(f"tulsi undo {commit}"))
        machine.wait_until_succeeds(f"! grep -q cowsay {state}", timeout=60)
        out = machine.succeed(alice("tulsi-agent-activity --list"))
        assert "Install cowsay (undone)" in out, out
  '';
}
