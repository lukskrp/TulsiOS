# ADR 0052: Open With Starah on the Ocimum Desktop. The file manager's entry
# (starah-session --launch FOLDER) opens a window in the running starah-session;
# Open starts the chosen agent in a terminal, under Starah, in that folder. The
# home folder itself is refused before anything starts.
{ self }:
{
  name = "starah-open";

  nodes.machine =
    { modulesPath, pkgs, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      ocimum.desktop.enable = true;
      ocimum.desktop.autoLoginUser = "alice";
      tulsi.daemon.enable = true;
      users.users.alice.extraGroups = [ "wheel" ];
      # Its "Do you trust this network?" prompt would take the test's clicks.
      tulsi.firewall.enable = false;
      tulsi.agentGating.extraAgents = [ "claude" ];
      # A stand-in for Claude Code (the real one is unfree and large): who and where?
      tulsi.agentGating.packages.claude = pkgs.writeShellScriptBin "claude" ''
        { id -un; pwd; } > opened-by-claude
      '';
      environment.systemPackages = [
        pkgs.xwininfo
        pkgs.xdotool
        pkgs.dosfstools
      ];
      # A USB stick (formatted FAT in the test).
      virtualisation.emptyDiskImages = [ 64 ];
      # Clicks the bottom-right button of the window titled $1 (Open).
      environment.etc."starah-test/click".source = pkgs.writeShellScript "click" ''
        id=$(${pkgs.xdotool}/bin/xdotool search --sync --name "^$1$" | head -1)
        eval "$(${pkgs.xdotool}/bin/xdotool getwindowgeometry --shell "$id")"
        ${pkgs.xdotool}/bin/xdotool mousemove --window "$id" $((WIDTH - 50)) $((HEIGHT - 36)) click 1
      '';
      # The test's `su` shell is not the active session: let wheel change Starah's
      # settings (`starah drives`) without the password dialog.
      security.polkit.extraConfig = ''
        polkit.addRule(function(action, subject) {
          if (action.id == "org.starah.configure" && subject.isInGroup("wheel")) {
            return polkit.Result.YES;
          }
        });
      '';
      virtualisation.memorySize = 2048;
    };

  testScript = ''
    X = ("DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority "
         "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus")

    def alice(cmd):
        return f"su - alice -c '{X} {cmd}'"

    def window(title, timeout=180):
        machine.wait_until_succeeds(
            alice("xwininfo -root -tree") + f" | grep -qF '\"{title}\"'", timeout=timeout
        )

    def launch_window(title, timeout=60):
        # xdotool, not xwininfo: the title has an em dash.
        machine.wait_until_succeeds(alice(f"xdotool search --name \"^{title}$\""), timeout=timeout)

    def no_window(title):
        machine.wait_until_fails(alice("xwininfo -root -tree") + f" | grep -qF '\"{title}\"'")

    machine.wait_for_unit("starahd.service")

    with subtest("the file managers' entries are installed"):
        for f in ["nemo/actions/starah-open-folder.nemo_action",
                  "nemo/actions/starah-open-here.nemo_action",
                  "kio/servicemenus/starah-open.desktop"]:
            machine.succeed(f"test -e /run/current-system/sw/share/{f}")
        policy = machine.succeed("starah status")
        assert "claude" in policy, policy

    # The running starah-session (first login: Starah Setup) takes the launch, once
    # Cinnamon is up (it places the windows).
    window("Starah Setup")
    machine.wait_until_succeeds(
        alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval Main.runState")
        + " | grep -q 'true,..2'",
        timeout=300,
    )
    machine.sleep(5)
    machine.succeed(alice("mkdir -p ~/proj"))

    # Each window's title names its folder.
    home_title = "Open With Starah — alice"
    proj_title = "Open With Starah — proj"

    with subtest("the home folder itself is refused before anything starts"):
        machine.succeed(alice("starah-session --launch /home/alice"))
        launch_window(home_title)
        machine.sleep(3)
        machine.screenshot("starah_open_home")
        machine.succeed(alice(f"/etc/starah-test/click \"{home_title}\""))
        machine.sleep(3)
        machine.fail("test -e /home/alice/opened-by-claude")
        launch_window(home_title)  # Open is disabled: still there
        # The window says what would let it start here: the whole-home setting.
        machine.succeed("journalctl -b --no-pager | grep 'cannot open here' | grep -q 'May use my whole home folder'")

    with subtest("Open starts the agent under Starah, in the project folder"):
        machine.succeed(alice("starah-session --launch /home/alice/proj"))
        launch_window(proj_title)
        machine.sleep(3)
        machine.screenshot("starah_open")
        # Open closes the window; a click Cinnamon was still placing it for is retried.
        still_open = alice(f"xdotool search --name \"^{proj_title}$\"")
        for attempt in range(5):
            machine.succeed(alice(f"/etc/starah-test/click \"{proj_title}\""))
            for _ in range(15):
                if machine.execute(still_open)[0] != 0:
                    break
                machine.sleep(1)
            else:
                machine.log(f"the window is still open (attempt {attempt + 1}), clicking again")
                continue
            break
        try:
            machine.wait_until_succeeds("test -s /home/alice/proj/opened-by-claude", timeout=90)
        finally:
            machine.screenshot("starah_open_after")
            machine.log(machine.execute(
                "journalctl -b --no-pager | grep -iE 'starah' | tail -30")[1])
        out = machine.succeed("cat /home/alice/proj/opened-by-claude")
        assert out.split() == ["starah-claude", "/home/alice/proj"], out
        assert machine.succeed("stat -c %U /home/alice/proj/opened-by-claude").strip() == "alice"
        machine.wait_until_fails(alice(f"xdotool search --name \"^{proj_title}$\""))

    def open_and_click(title):
        launch_window(title)
        machine.sleep(3)
        gone = alice(f"xdotool search --name \"^{title}$\"")
        for attempt in range(5):
            machine.succeed(alice(f"/etc/starah-test/click \"{title}\""))
            for _ in range(15):
                if machine.execute(gone)[0] != 0:
                    return
                machine.sleep(1)
        raise Exception(f"{title} did not open")

    with subtest("a USB stick needs its own permission"):
        # Mounted as udisks2 does it.
        machine.succeed("mkfs.vfat -n STICK /dev/vdb")
        machine.succeed("mkdir -p /run/media/alice/STICK && chown alice /run/media/alice && chmod 0700 /run/media/alice")
        machine.succeed("mount -o uid=$(id -u alice),gid=$(id -g alice) /dev/vdb /run/media/alice/STICK")
        stick_title = "Open With Starah — STICK"
        machine.succeed(alice("starah-session --launch /run/media/alice/STICK"))
        launch_window(stick_title)
        machine.sleep(3)
        machine.screenshot("starah_open_stick_denied")
        machine.succeed(alice(f"/etc/starah-test/click \"{stick_title}\""))
        machine.sleep(3)
        machine.fail("test -e /run/media/alice/STICK/opened-by-claude")
        launch_window(stick_title)  # Open is disabled
        machine.succeed("journalctl -b --no-pager | grep 'cannot open here' | grep -q 'May use USB sticks and external drives'")
        # Allowed (as Agent Privileges' switch does); opening the folder again brings
        # the same window up to date.
        machine.succeed(alice("starah drives claude on"))
        machine.succeed(alice("starah-session --launch /run/media/alice/STICK"))
        machine.sleep(2)
        visible = machine.succeed(alice(f"xdotool search --onlyvisible --name \"^{stick_title}$\""))
        assert len(visible.split()) == 1, visible
        open_and_click(stick_title)
        machine.wait_until_succeeds("test -s /run/media/alice/STICK/opened-by-claude", timeout=90)
        out = machine.succeed("cat /run/media/alice/STICK/opened-by-claude")
        assert out.split() == ["starah-claude", "/run/media/alice/STICK"], out
        assert machine.succeed("stat -c %U /run/media/alice/STICK/opened-by-claude").strip() == "alice"
  '';
}
