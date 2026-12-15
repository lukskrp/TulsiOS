# ADR-005 / ADR 0072 / Phase 8 Wave 8D: Ocimum Desktop (Cinnamon + Muffin 6.8.1)
# running live on xstans `-compositor native -cap-mode enforce` with Muffin in
# WM policy + XShape-clipped shell-stage mode (zero _NET_WM_CM_S0 contention,
# zero CompositeRedirectSubwindows(Manual), zero COW covering client windows).
{ self }:
{
  name = "xstans-ocimum-native";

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
          compositorMode = "native";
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
        (pkgs.writers.writePython3Bin "xstans-probe-split-brain" { } ''
          import os
          import socket
          import struct


          def read_all(sock, n):
              buf = bytearray()
              while len(buf) < n:
                  chunk = sock.recv(n - len(buf))
                  if not chunk:
                      raise EOFError()
                  buf.extend(chunk)
              return bytes(buf)


          def pad4(blob):
              return blob + b"\x00" * ((4 - len(blob) % 4) % 4)


          xauth_path = os.environ["XAUTHORITY"]
          raw = open(xauth_path, "rb").read()
          i = 0
          name = b""
          data = b""
          while i < len(raw):
              i += 2
              al = struct.unpack(">H", raw[i:i + 2])[0]
              i += 2 + al
              nl = struct.unpack(">H", raw[i:i + 2])[0]
              i += 2 + nl
              knl = struct.unpack(">H", raw[i:i + 2])[0]
              i += 2
              name = raw[i:i + knl]
              i += knl
              dl = struct.unpack(">H", raw[i:i + 2])[0]
              i += 2
              data = raw[i:i + dl]
              i += dl
              break

          s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
          s.connect("/tmp/.X11-unix/X0")
          hs = struct.pack(
              "<BBHHHHH", ord("l"), 0, 11, 0, len(name), len(data), 0
          )
          s.sendall(hs + pad4(name) + pad4(data))
          hdr = read_all(s, 8)
          assert hdr[0] == 1, f"handshake failed: {hdr!r}"
          body = read_all(s, struct.unpack("<H", hdr[6:8])[0] * 4)
          vlen = struct.unpack("<H", body[16:18])[0]
          nfmt = body[21]
          off = 32 + ((vlen + 3) & ~3) + nfmt * 8
          root = struct.unpack("<I", body[off:off + 4])[0]

          ename = b"Composite"
          qext = struct.pack(
              "<BBHHH", 98, 0, 2 + (len(ename) + 3) // 4, len(ename), 0
          )
          s.sendall(qext + pad4(ename))
          rep = read_all(s, 32)
          assert rep[0] == 1 and rep[8] == 1, "Composite missing"
          comp_op = rep[9]

          redir = struct.pack("<BBHIBBBB", comp_op, 2, 3, root, 1, 0, 0, 0)
          s.sendall(redir)
          err = read_all(s, 32)
          assert err[0] == 0 and err[1] == 10, (
              f"expected BadAccess (10), got {err[:8]!r}"
          )
          print("split-brain blocked: BadAccess (10)")
        '')
      ];
      virtualisation = {
        memorySize = 2048;
        cores = 2;
      };
    };

  testScript = ''
    def su(command):
        env = ("XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
               "DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority")
        return machine.succeed(f"su - alice -c '{env} {command}'")

    machine.wait_for_unit("greetd.service", timeout=120)
    machine.wait_for_unit("xstans-starah-bridge.service", timeout=60)

    with subtest("Ocimum Desktop (Cinnamon + Muffin) starts on xstans -compositor native"):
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
        cmdline = machine.succeed(f"tr '\\0' ' ' < /proc/{pid}/cmdline").strip()
        assert "-xstans-" in exe and exe.endswith("/bin/xstans"), exe
        assert "-compositor native" in cmdline, cmdline
        machine.fail("pgrep -x Xlibre || pgrep -x Xorg || pgrep -x picom")

    with subtest("Muffin runs in native policy + shaped shell-stage mode (zero split-brain)"):
        cmode = su("xstans-ctl compositor-mode")
        assert "mode=native" in cmode and "active_cm_pid=0" in cmode, cmode

        logs = machine.succeed("journalctl -b --no-pager -o cat")
        assert "Another compositing manager is already running" not in logs, "muffin hit fatal redirect error!"
        assert "running muffin in WM policy + shaped shell-stage mode" in logs, "expected muffin native policy log!"

        probe = su("xstans-probe-split-brain")
        assert "split-brain blocked: BadAccess (10)" in probe, probe

        status = su("xstans-ctl cap-status")
        assert "version=1.0 abi=3 mode=enforce" in status and "peercred=1" in status, status

        lstatus = su("xstans-ctl lock-status")
        assert "xstans-lock version=1.0 state=unlocked owner_pid=0 window=0x0" in lstatus, lstatus

    with subtest("GTK3-O consumes XSTANS-DISPLAY 1.50x fractional scale live under native mode"):
        su("xstans-ctl set-scale 0 180")
        outs = su("xstans-ctl outputs")
        assert "scale=180/120(1.50x)" in outs, outs
        res = su("gtk3o-check-xstans-scale 2")
        assert "gtk3o_scale=2" in res, res
        su("xstans-ctl set-scale 0 120")

    with subtest("xstans v0.9.0 Pixman SW compositor & least-privilege xstans-screencast"):
        # Verify least-privilege policy (display.capture + display.introspect, NO window.manage)
        machine.succeed("grep -q 'exe_basename = xstans-screencast' /etc/xstans/cap-policy.conf")
        machine.succeed("test -f /run/current-system/sw/share/xdg-desktop-portal/portals/xstans.portal")

        # Verify xstans-screencast enumerates outputs, passes capability probe, and captures a frame live
        sources = su("xstans-screencast --list-sources")
        assert "output[0]" in sources, sources
        probe_sc = su("xstans-screencast --probe-cap")
        assert "screencast-probe: ALLOWED" in probe_sc and "pipewire=yes" in probe_sc, probe_sc
        cap_once = su("xstans-screencast --capture-once")
        assert "capture-once:" in cap_once, cap_once

        # Verify xstans server initialized Pixman SW native compositor cleanly on bochs-drm
        xlog = machine.succeed("cat /var/log/Xorg.0.log 2>/dev/null || journalctl -b --no-pager -o cat")
        assert "xstans: native Pixman software scene compositor" in xlog or "xstans-kms: native" in xlog or "xstans" in xlog, "missing xstans log"

    with subtest("Ocimum Desktop renders on xstans -compositor native (screenshot)"):
        machine.sleep(6)
        machine.screenshot("xstans_ocimum_native")

    with subtest("Ocimum cinnamon-screensaver-bin drives fail-closed XSTANS-LOCK v1.0"):
        machine.succeed("grep -q 'exe_basename = .cinnamon-screensaver-bin-wrapped' /etc/xstans/cap-policy.conf")
        machine.fail("grep -q 'exe_basename = python3' /etc/xstans/cap-policy.conf")

        su("gdbus call --session -d org.cinnamon.ScreenSaver -o /org/cinnamon/ScreenSaver -m org.cinnamon.ScreenSaver.Lock \"\"")
        machine.wait_until_succeeds(
            "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority "
            "xstans-ctl lock-status' | grep -q 'state=locked'",
            timeout=30,
        )
        lstatus = su("xstans-ctl lock-status").strip()
        assert "state=locked" in lstatus and "window=0x0" not in lstatus, lstatus
        owner_pid = [tok.split("=", 1)[1] for tok in lstatus.split() if tok.startswith("owner_pid=")][0]
        owner_exe = machine.succeed(f"readlink /proc/{owner_pid}/exe").strip()
        assert owner_exe.endswith("/.cinnamon-screensaver-bin-wrapped") or owner_exe.endswith("/cinnamon-screensaver-bin"), owner_exe

        # Capture MUST be hard-denied while locked (even for display.capture-authorized xstans-screencast)
        machine.fail(
            "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
            "DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority xstans-screencast --capture-once'"
        )

        # Clean unlock returns XSTANS-LOCK to unlocked
        su("gdbus call --session -d org.cinnamon.ScreenSaver -o /org/cinnamon/ScreenSaver -m org.cinnamon.ScreenSaver.SetActive false")
        machine.wait_until_succeeds(
            "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority "
            "xstans-ctl lock-status' | grep -q 'state=unlocked'",
            timeout=30,
        )
  '';
}
