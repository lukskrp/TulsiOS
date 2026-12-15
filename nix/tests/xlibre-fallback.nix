# Phase 11 Wave 11C / ADR 0072: verify tulsi.display.server = "xlibre" remains
# a clean, zero-collision opt-out fallback after TulsiOS 1.0 flips its default
# display server to xstans -compositor native.
{ self }:
{
  name = "xlibre-fallback";

  nodes.machine =
    { modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.display.server = "xlibre";
      tulsi.desktop = {
        session = "dwm";
        autoLoginUser = "alice";
      };
      services.starah.session.enable = false;
      virtualisation.memorySize = 1536;
    };

  testScript = ''
    import re

    machine.wait_for_unit("greetd.service", timeout=120)

    with subtest("explicit tulsi.display.server = xlibre boots dwm cleanly on XLibre"):
        machine.wait_until_succeeds("pgrep -u alice -x dwm", timeout=180)
        version = machine.succeed("X -version 2>&1")
        assert "XLibre X Server" in version, version
        pid = machine.succeed("pgrep -o -u alice -x X || pgrep -o -u alice -x Xorg").strip()
        exe = machine.succeed(f"readlink /proc/{pid}/exe").strip()
        assert "-xlibre-xserver-" in exe, exe
        machine.fail("pgrep -x xstans")

        maps = machine.succeed(f"cat /proc/{pid}/maps")
        drivers = sorted(set(re.findall(r"/nix/store/[a-z0-9]{32}-([^/]+)/lib/xorg/modules/(\S+_drv\.so)", maps)))
        machine.log(f"XLibre fallback drivers: {drivers}")
        assert any(p.startswith("xlibre-xserver-") and m.endswith("/modesetting_drv.so") for p, m in drivers), drivers
        assert any(p.startswith("xf86-input-libinput-") and m == "xlibre-25/input/libinput_drv.so" for p, m in drivers), drivers
  '';
}
