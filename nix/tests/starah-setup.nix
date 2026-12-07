# Starah on the Ocimum Desktop: the first-login setup window, the admin password,
# an agent's request answered in the Agent Request window, and the login summary.
{ self }:
{
  name = "starah-setup";

  nodes.machine =
    { modulesPath, pkgs, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      ocimum.desktop.enable = true;
      ocimum.desktop.autoLoginUser = "alice";
      ocimum.assistant.enable = true;
      tulsi.daemon.enable = true;
      users.users.alice.extraGroups = [ "wheel" ];
      environment.systemPackages = [
        pkgs.xwininfo
        pkgs.xdotool
      ];
      # Clicks the bottom-right button of the window titled $1 (Save / Approve).
      # A click needs no keyboard focus, which Muffin may refuse to tools like xdotool.
      environment.etc."starah-test/click".source = pkgs.writeShellScript "click" ''
        id=$(${pkgs.xdotool}/bin/xdotool search --sync --name "^$1$" | head -1)
        eval "$(${pkgs.xdotool}/bin/xdotool getwindowgeometry --shell "$id")"
        ${pkgs.xdotool}/bin/xdotool mousemove --window "$id" $((WIDTH - 70)) $((HEIGHT - 36)) click 1
      '';
      # Its "Do you trust this network?" prompt would cover the windows.
      tulsi.firewall.enable = false;
      # The level sliders say where their knobs are, for the drag below.
      systemd.user.services.starah-session.environment.STARAH_SLIDER_GEOMETRY = "1";
      virtualisation.memorySize = 2048;
    };

  testScript = ''
      X = "DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority"

      def window(title, timeout=180):
          machine.wait_until_succeeds(
              f"su - alice -c '{X} xwininfo -root -tree' | grep -qF '\"{title}\"'", timeout=timeout
          )

      def focus(title):
          machine.succeed(f"su - alice -c '{X} xdotool search --sync --name \"^{title}$\" windowactivate --sync'")

      def cinnamon_running():
          machine.wait_until_succeeds(
              "su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
              "gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval Main.runState' "
              "| grep -q 'true,..2'",
              timeout=300,
          )

      def no_window(title):
          machine.wait_until_fails(f"su - alice -c '{X} xwininfo -root -tree' | grep -qF '\"{title}\"'")

      machine.wait_for_unit("starahd.service")

      with subtest("first login opens Starah Setup"):
          window("Starah Setup")
          cinnamon_running()
          status = machine.succeed("starah status")
          assert "Configured: no" in status and "assistant" in status, status
          machine.sleep(3)
          machine.screenshot("starah_setup")

      with subtest("an agent's level is dragged on its slider"):
          import re
          import time
          level_match = re.search(r"assistant\s+level (\d)", status)
          assert level_match, status
          before = int(level_match.group(1))
          knob_line = machine.succeed("journalctl -b --no-pager | grep 'slider assistant knob at' | tail -1")
          knob = re.search(r"knob at (-?\d+) (-?\d+) step (\d+)", knob_line)
          assert knob, knob_line
          x, y, step = map(int, knob.groups())
          # One level down (to Propose): higher, it would act without asking, and the
          # next subtest needs a request.
          target = max(before - 1, 0)
          dy = (target - before) * step
          xd = f"su - alice -c '{X} xdotool"
          wid = machine.succeed(f"{xd} search --sync --name \"^Starah Setup$\"' | head -1").strip()
          machine.succeed(f"{xd} mousemove --window {wid} {x} {y} mousedown 1'")
          for i in range(1, 7):
              machine.succeed(f"{xd} mousemove --window {wid} {x} {y - dy * i // 6}'")
              time.sleep(0.1)
          time.sleep(0.5)
          machine.screenshot("starah_slider_held")  # the knob, grown, warmer
          machine.succeed(f"{xd} mouseup 1'")
          machine.sleep(2)
          machine.screenshot("starah_slider_set")  # settled on the level, its size again
          expected = target

      with subtest("saving the levels asks for the admin password"):
          # Cinnamon's polkit dialog is up once polkit's helper unit waits for the password.
          helper = "systemctl list-units --no-legend 'polkit-agent-helper@*' | grep -q polkit-agent-helper"
          for attempt in range(3):
              machine.succeed(f"su - alice -c '{X} /etc/starah-test/click \"Starah Setup\"'")
              if machine.execute(f"timeout 20 sh -c 'until {helper}; do sleep 1; done'")[0] == 0:
                  break
          machine.succeed(helper)
          machine.sleep(3)
          machine.screenshot("starah_setup_password")
          # On a slow machine (GitHub's runners) the keys can arrive before Cinnamon's
          # dialog has the keyboard: then no password is tried, so type it again.
          configured = "starah status | grep -q 'Configured: yes'"
          for attempt in range(3):
              machine.send_chars("foobar\n")
              if machine.execute(f"timeout 20 sh -c \"until {configured}; do sleep 1; done\"")[0] == 0:
                  break
              machine.log(f"no password tried yet (attempt {attempt + 1}), typing it again")
          try:
              machine.wait_until_succeeds(configured, timeout=30)
          except Exception:
              machine.log(machine.execute(
                  "journalctl -b --no-pager | grep -iE 'polkit|starah|authenticat|pam_unix' | tail -40"
              )[1])
              raise
          no_window("Starah Setup")
          machine.succeed("journalctl -b -u starahd | grep '\"event\":\"set-policy\"' | grep -q '\"by\":\"alice\"'")
          # The dragged level is the one saved.
          status = machine.succeed("starah status")
          assert re.search(rf"assistant\s+level {expected}\b", status), status
      with subtest("an agent's request appears and the human approves it"):
          machine.succeed(
              "(starah run --agent assistant -- starah ask org.tulsi.configure 'add user bob' '+ users.users.bob';"
              " echo $? > /tmp/ask.rc) > /tmp/ask.log 2>&1 &"
          )
          window("Agent Request", timeout=60)
          focus("Agent Request")
          machine.sleep(2)
          machine.screenshot("starah_request")
          machine.fail("test -e /tmp/ask.rc")
          machine.succeed(f"su - alice -c '{X} /etc/starah-test/click \"Agent Request\"'")
          machine.wait_until_succeeds("grep -qx 0 /tmp/ask.rc", timeout=60)
          no_window("Agent Request")

      with subtest("later logins show the summary"):
          machine.succeed("su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 systemctl --user restart starah-session'")
          window("Agent Privileges", timeout=60)
          machine.sleep(2)
          machine.screenshot("starah_summary")

      with subtest("the levels compared side by side"):
          machine.succeed(f"su - alice -c '{X} starah-session --compare >/tmp/compare.log 2>&1 &'")
          window("Compare Levels", timeout=60)
          focus("Compare Levels")
          machine.sleep(2)
          machine.fail("grep -q Traceback /tmp/compare.log")
          machine.screenshot("starah_compare")

      with subtest("learned rules (optional, ADR 0070): Allow Always, then no more asking"):
          # Off until turned on (here as root; in the window it asks for the password).
          assert "learning: off" in machine.succeed("starah learned")
          machine.succeed("starah learned on")
          machine.succeed(
              "(starah run --agent assistant -- starah ask org.tulsi.configure 'add user carol' '+ users.users.carol';"
              " echo $? > /tmp/ask2.rc) > /tmp/ask2.log 2>&1 &"
          )
          window("Agent Request", timeout=60)
          focus("Agent Request")
          machine.sleep(2)
          machine.screenshot("starah_request_always")
          # The bottom-right button is now Allow Always.
          machine.succeed(f"su - alice -c '{X} /etc/starah-test/click \"Agent Request\"'")
          machine.wait_until_succeeds("grep -qx 0 /tmp/ask2.rc", timeout=60)
          no_window("Agent Request")
          learned = machine.succeed("starah learned")
          assert "assistant" in learned and "allow" in learned and "org.tulsi.configure" in learned, learned
          # The same permission again: approved at once, no window.
          machine.succeed("timeout 30 starah run --agent assistant -- "
                          "starah ask org.tulsi.configure 'add user dave' '+ users.users.dave'")
          no_window("Agent Request")
          machine.succeed(f"su - alice -c '{X} starah-session --learned >/tmp/learned.log 2>&1 &'")
          window("Learned Rules", timeout=60)
          focus("Learned Rules")
          machine.sleep(2)
          machine.fail("grep -q Traceback /tmp/learned.log")
          machine.screenshot("starah_learned")
  '';
}
