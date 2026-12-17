# The login screen: greetd + the Ocimum Greeter (OTK) natively on Wayland inside `cage`.
# No autologin: the test types the user name and password like a person would.
{ self }:
{
  name = "ocimum-greeter";

  nodes.machine =
    { modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      ocimum.desktop.enable = true;
      virtualisation.memorySize = 2048;
    };

  testScript = ''
      def cinnamon_running():
          machine.wait_until_succeeds(
              "su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
              "gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval Main.runState' "
              "| grep -q 'true,..2'",
              timeout=300,
          )

      machine.wait_for_unit("greetd.service")

      with subtest("no other display manager"):
          machine.fail("systemctl cat lightdm.service")
          machine.fail("systemctl cat sddm.service")
          machine.fail("systemctl cat gdm.service")

      with subtest("the greeter runs natively on Wayland inside cage as the unprivileged greeter user"):
          machine.wait_until_succeeds("pgrep -u greeter -f cage", timeout=120)
          machine.wait_until_succeeds("pgrep -u greeter -f 'ocimum-greeter --config'", timeout=120)
          machine.wait_until_succeeds("journalctl -b -t ocimum-greeter | grep -q 'ocimum-greeter: ready'", timeout=120)
          machine.fail("pgrep -x X || pgrep -x Xorg")
          machine.sleep(1)
          machine.screenshot("greeter")

      with subtest("a wrong password keeps the greeter and opens no session"):
          machine.send_chars("alice\n")
          machine.sleep(1)
          machine.send_chars("wrong-password\n")
          machine.wait_until_succeeds("journalctl -b | grep 'authentication failure.*user=alice' >/dev/null", timeout=60)
          machine.sleep(4)  # PAM's failure delay, then the greeter is ready again
          machine.succeed("pgrep -u greeter -f 'ocimum-greeter --config'")
          machine.fail("loginctl list-sessions --no-legend | grep -w alice")
          machine.screenshot("greeter_wrong_password")

      with subtest("the right password starts Ocimum Desktop on Wayland, as the user"):
          machine.send_chars("foobar\n")
          cinnamon_running()
          machine.fail("pgrep -u greeter -f 'ocimum-greeter --config'")
          machine.fail("pgrep -x X || pgrep -x Xorg")
          session_type = machine.succeed(
              "loginctl show-session $(loginctl list-sessions --no-legend | awk '$3 == \"alice\" {print $1}' | head -1) -p Type --value"
          ).strip()
          machine.log(f"alice's session type: {session_type}")
          assert session_type == "wayland", session_type
          machine.wait_until_succeeds("test -S /run/user/1000/wayland-0", timeout=60)
          machine.sleep(6)
          machine.screenshot("desktop_after_login")

      with subtest("logging out brings the greeter back, which remembers the user"):
          machine.succeed(
              "su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
              "XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 "
              "cinnamon-session-quit --logout --no-prompt'"
          )
          machine.wait_until_succeeds("pgrep -u greeter -f 'ocimum-greeter --config'", timeout=120)
          machine.wait_until_succeeds("test $(journalctl -b -t ocimum-greeter | grep -c 'ocimum-greeter: ready') -ge 2", timeout=120)
          machine.succeed("grep -x alice /var/cache/ocimum-greeter/last-user")
          machine.sleep(1)
          machine.screenshot("greeter_after_logout")
    '';
}
