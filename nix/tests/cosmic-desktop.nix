# COSMIC DE (Rust / Smithay) on native Wayland (ADR 0072): boots via Ocimum Greeter
# autologin into cosmic-comp + cosmic-panel with Starah and zero XLibre X server.
{ self }:
{
  name = "cosmic-desktop";

  nodes.machine =
    { modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.desktop = {
        session = "cosmic";
        autoLoginUser = "alice";
      };
      services.starah.session.enable = false;
      virtualisation.memorySize = 4096;
      virtualisation.cores = 4;
      virtualisation.resolution = {
        x = 1280;
        y = 800;
      };
    };

  testScript = ''
    machine.wait_for_unit("graphical.target", timeout=180)

    with subtest("COSMIC DE boots natively on Wayland via Ocimum Greeter with zero XLibre"):
        machine.wait_until_succeeds("pgrep -u alice -f cosmic-comp", timeout=180)
        machine.wait_until_succeeds("ls /run/user/1000/wayland-* 2>/dev/null | grep -vq '\\.lock$'", timeout=180)
        machine.fail("pgrep -x X || pgrep -x Xorg")
        session_type = machine.succeed(
            r"tr '\0' '\n' < /proc/$(pgrep -u alice -o -f cosmic-comp)/environ "
            r"| sed -n 's/^XDG_SESSION_TYPE=//p'"
        ).strip()
        assert session_type == "wayland", f"Expected wayland, got {session_type!r}"

    with subtest("cosmic-panel, cosmic-bg, Starah, and default browser are configured"):
        machine.wait_until_succeeds("pgrep -u alice -f cosmic-panel", timeout=120)
        machine.wait_until_succeeds("pgrep -u alice -f cosmic-bg", timeout=120)
        machine.wait_for_unit("starahd.service", timeout=60)
        browser = machine.succeed("su - alice -c 'xdg-mime query default x-scheme-handler/https'").strip()
        assert browser == "brave-origin.desktop", browser
        machine.sleep(6)
        machine.screenshot("cosmic_desktop")
  '';
}
