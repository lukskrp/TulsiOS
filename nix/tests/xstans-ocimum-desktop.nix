# Side-by-side evaluation test (ADR 0072): Ocimum Desktop (Cinnamon fork +
# GTK3-O with XSTANS-DISPLAY scaling patch) running live on xstans in enforce mode.
{ self }:
{
  name = "xstans-ocimum-desktop";

  nodes.machine =
    { modulesPath, pkgs, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.display = {
        server = "xstans";
        xstans = {
          capMode = "enforce";
          compositorMode = "external";
        };
      };
      ocimum.desktop = {
        enable = true;
        autoLoginUser = "alice";
      };
      services.starah.session.enable = false;
      environment.systemPackages = [
        pkgs.xprop
        (pkgs.python3.withPackages (ps: [ ps.pygobject3 ]))
        # Queries Gdk.Display.get_default().get_monitor(0) through grafted GTK3-O
        (pkgs.writeScriptBin "gtk3o-check-xstans-scale" ''
          #!${pkgs.python3.withPackages (ps: [ ps.pygobject3 ])}/bin/python3
          import os, sys
          os.environ["GI_TYPELIB_PATH"] = "${pkgs.gtk3}/lib/girepository-1.0:${pkgs.pango.out}/lib/girepository-1.0:${pkgs.harfbuzz}/lib/girepository-1.0:${pkgs.gdk-pixbuf}/lib/girepository-1.0:${pkgs.atk}/lib/girepository-1.0:${pkgs.gobject-introspection}/lib/girepository-1.0"
          import gi
          gi.require_version("Gdk", "3.0")
          from gi.repository import Gdk
          dpy = Gdk.Display.get_default()
          assert dpy is not None, "no GDK display"
          mon = dpy.get_monitor(0)
          assert mon is not None, "no monitor 0"
          scale = mon.get_scale_factor()
          geo = mon.get_geometry()
          print(f"gtk3o_scale={scale} geo={geo.width}x{geo.height}")
          want = int(sys.argv[1])
          assert scale == want, f"expected GDK scale {want}, got {scale}"
        '')
      ];
      virtualisation.memorySize = 2048;
    };

  testScript = ''
    def su(command):
        env = ("XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
               "DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority")
        return machine.succeed(f"su - alice -c '{env} {command}'")

    machine.wait_for_unit("greetd.service")
    machine.wait_for_unit("xstans-starah-bridge.service")

    with subtest("Ocimum Desktop (Cinnamon + Muffin) starts on xstans"):
        machine.wait_until_succeeds("pgrep -o -u alice -x xstans", timeout=180)
        machine.wait_until_succeeds(
            "su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
            "gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval Main.runState' "
            "| grep -q 'true,..2'",
            timeout=240,
        )
        machine.wait_until_succeeds("pgrep -u alice -f bin/.*nemo-desktop", timeout=120)
        pid = machine.succeed("pgrep -o -u alice -x xstans").strip()
        exe = machine.succeed(f"readlink /proc/{pid}/exe").strip()
        assert "-xstans-" in exe and exe.endswith("/bin/xstans"), exe
        status = su("xstans-ctl cap-status")
        assert "mode=enforce" in status and "peercred=1" in status, status

    with subtest("GTK3-O consumes XSTANS-DISPLAY 1.50x fractional scale live"):
        su("xstans-ctl set-scale 0 180")
        outs = su("xstans-ctl outputs")
        assert "scale=180/120(1.50x)" in outs, outs
        res = su("gtk3o-check-xstans-scale 2")
        assert "gtk3o_scale=2" in res, res
        su("xstans-ctl set-scale 0 120")

    with subtest("Ocimum Desktop renders on xstans (screenshot)"):
        machine.sleep(8)
        machine.screenshot("xstans_ocimum_desktop")
  '';
}
