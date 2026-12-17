# Upstream KDE Plasma 6 on native Wayland (ADR 0072): boots via Ocimum Greeter
# autologin into kwin_wayland + plasmashell with Qt Software Center, Starah, and
# zero XLibre X server or SDDM.
{ self }:
{
  name = "kde-desktop";

  nodes.machine =
    { modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.desktop = {
        session = "kde";
        autoLoginUser = "alice";
      };
      ocimum.softwareCenter.enable = true;
      ocimum.assistant.enable = true;
      tulsi.daemon.enable = true;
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

    with subtest("KDE Plasma 6 boots natively on Wayland via Ocimum Greeter with zero XLibre/SDDM"):
        machine.wait_until_succeeds("pgrep -u alice -f kwin_wayland", timeout=180)
        machine.wait_until_succeeds("ls /run/user/1000/wayland-* 2>/dev/null | grep -vq '\\.lock$'", timeout=180)
        machine.fail("pgrep -x X || pgrep -x Xorg || pgrep -x sddm")
        session_type = machine.succeed(
            r"tr '\0' '\n' < /proc/$(pgrep -u alice -o -f kwin_wayland)/environ "
            r"| sed -n 's/^XDG_SESSION_TYPE=//p'"
        ).strip()
        assert session_type == "wayland", f"Expected wayland, got {session_type!r}"

    with subtest("plasmashell, Starah, Qt Software Center, and KDE apps are available"):
        machine.wait_until_succeeds("pgrep -u alice -f plasmashell", timeout=180)
        machine.wait_for_unit("starahd.service", timeout=60)
        # Qt Software Center is selected automatically on KDE Plasma 6 (ADR 0066).
        sc_bin = machine.succeed("readlink -f $(command -v ocimum-software-center)").strip()
        machine.log(f"Software Center binary: {sc_bin}")
        assert "sonic-software-center" in sc_bin, sc_bin
        browser = machine.succeed("su - alice -c 'xdg-mime query default x-scheme-handler/https'").strip()
        assert browser == "brave-origin.desktop", browser
        machine.succeed("command -v skanlite || command -v skanlite-wrapped")
        # Wait for plasmashell D-Bus service and for ksplashqml to dismiss so the full desktop renders.
        machine.wait_until_succeeds(
            "su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus qdbus org.kde.plasmashell /PlasmaShell >/dev/null'",
            timeout=120,
        )
        machine.wait_until_succeeds("! pgrep -u alice -f ksplashqml", timeout=90)
        machine.sleep(5)
        machine.screenshot("kde_desktop")
  '';
}
