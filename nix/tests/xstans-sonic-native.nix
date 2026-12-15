# ADR-005 / ADR 0020 / Phase 8 Wave 8C: SonicDE running live on xstans
# `-compositor native` with sonic-win in WM policy-only mode (zero split-brain
# redirection, zero _NET_WM_CM_S0 contention, zero 30s retry loops).
{ self }:
{
  name = "xstans-sonic-native";

  # sonic.desktop overlays kdePackages with sonicPackages.
  node.pkgsReadOnly = false;

  nodes.machine =
    {
      config,
      pkgs,
      modulesPath,
      ...
    }:
    {
      assertions = [
        {
          assertion =
            pkgs.kdePackages.kcoreaddons.outPath == config.sonic.desktop.packages.kcoreaddons.outPath;
          message = "On SonicDE, kdePackages must be Sonic's package set.";
        }
      ];
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.desktop = {
        session = "sonic";
        autoLoginUser = "alice";
      };
      tulsi.display = {
        server = "xstans";
        xstans = {
          capMode = "enforce";
          compositorMode = "native";
        };
      };
      ocimum.softwareCenter.enable = false;
      ocimum.assistant.enable = true;
      tulsi.daemon.enable = true;
      # Starah's first-login window would cover the desktop; it has its own test.
      services.starah.session.enable = false;
      virtualisation = {
        memorySize = 4096;
        cores = 2;
      };
      environment.systemPackages = [
        pkgs.xdotool
        (pkgs.writers.writePython3Bin "xstans-probe-capture-denied" { } ''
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

          # X_GetImage (opcode 73, ZPixmap=2) on root -> BadAccess (10)
          req = struct.pack(
              "<BBHIhhHHI", 73, 2, 5, root, 0, 0, 1, 1, 0xFFFFFFFF
          )
          s.sendall(req)
          rep = read_all(s, 32)
          assert rep[0] == 0 and rep[1] == 10, (
              f"expected BadAccess (10), got {rep[:8]!r}"
          )
          print("GetImage denied: BadAccess (10)")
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

          # CompositeRedirectSubwindows(root, Manual=1) -> BadAccess (10)
          redir = struct.pack("<BBHIBBBB", comp_op, 2, 3, root, 1, 0, 0, 0)
          s.sendall(redir)
          err = read_all(s, 32)
          assert err[0] == 0 and err[1] == 10, (
              f"expected BadAccess (10), got {err[:8]!r}"
          )
          print("split-brain blocked: BadAccess (10)")
        '')
      ];
    };

  testScript =
    { nodes, ... }:
    let
      sonic = nodes.machine.sonic.desktop.packages;
    in
    ''
      from datetime import timedelta

      def su(command):
          env = (
              "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
              "DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority "
              "XDG_RUNTIME_DIR=/run/user/1000"
          )
          return machine.succeed(f"su - alice -c '{env} {command}'")

      def session_log():
          machine.execute("ps -u alice -o pid,args | cut -c1-200 >&2")
          machine.execute("journalctl -b --no-pager -o cat | grep -iE 'kwin|plasma|ksmserver|sonic|xstans|error' | tail -100 >&2")
          machine.execute("tail -n 80 /home/alice/.xsession-errors 2>/dev/null >&2 || true")
          machine.screenshot("xstans-sonic-native-failed")

      def wait_process(pattern):
          try:
              machine.wait_until_succeeds(f"pgrep -u alice -f '{pattern}'", timeout=timedelta(minutes=3))
          except BaseException:
              session_log()
              raise

      start_all()
      machine.wait_for_unit("greetd.service", timeout=120)

      with subtest("SonicDE logs in on xstans -compositor native (zero Xlibre/Xorg/picom)"):
          wait_process("bin/xstans")
          wait_process("bin/sonic-win")
          wait_process("bin/sonicshell")
          pid = machine.succeed("pgrep -o -u alice -x xstans").strip()
          exe = machine.succeed(f"readlink /proc/{pid}/exe").strip()
          cmdline = machine.succeed(f"tr '\\0' ' ' < /proc/{pid}/cmdline").strip()
          assert "-xstans-" in exe and exe.endswith("/bin/xstans"), exe
          assert "-compositor native" in cmdline, cmdline
          machine.fail("pgrep -x Xlibre || pgrep -x Xorg || pgrep -x picom")
          machine.succeed("readlink -f /proc/$(pgrep -u alice -of 'bin/sonic-win')/exe | grep -q '${sonic.kwin}'")

      with subtest("sonic-win runs in WM policy-only mode with zero split-brain retries"):
          cmode = su("xstans-ctl compositor-mode")
          assert "mode=native" in cmode and "active_cm_pid=0" in cmode, cmode

          # Wait for KWin D-Bus interface and verify compositor stayed inactive cleanly
          machine.wait_until_succeeds(
              "su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus qdbus org.kde.KWin /Compositor org.freedesktop.DBus.Properties.Get org.kde.kwin.Compositing active'",
              timeout=timedelta(seconds=60),
          )
          active = su("qdbus org.kde.KWin /Compositor org.freedesktop.DBus.Properties.Get org.kde.kwin.Compositing active").strip()
          possible = su("qdbus org.kde.KWin /Compositor org.freedesktop.DBus.Properties.Get org.kde.kwin.Compositing compositingPossible").strip()
          reason = su("qdbus org.kde.KWin /Compositor org.freedesktop.DBus.Properties.Get org.kde.kwin.Compositing compositingNotPossibleReason").strip()
          assert active == "false", f"expected sonic-win compositor active=false, got {active!r}"
          assert possible == "false", f"expected compositingPossible=false, got {possible!r}"
          assert "XSTANS-SURFACE native mode" in reason, f"expected XSTANS-SURFACE policy-only reason, got {reason!r}"

          # Confirm zero split-brain redirect retry warnings in journal/session logs
          logs = machine.succeed("journalctl -b --no-pager -o cat; cat /home/alice/.xsession-errors 2>/dev/null || true")
          assert "Another client is redirecting the windows" not in logs, "unexpected redirect retry spam!"

          # Direct external CompositeRedirectSubwindows(Manual) still fails with BadAccess
          probe = su("xstans-probe-split-brain")
          assert "split-brain blocked: BadAccess (10)" in probe, probe

      with subtest("XSTANS-CAP ABI v3 enforce, XSTANS-LOCK v1.0 & capture denial"):
          status = su("xstans-ctl cap-status")
          assert "version=1.0 abi=3 mode=enforce" in status and "peercred=1" in status, status

          lstatus = su("xstans-ctl lock-status")
          assert "xstans-lock version=1.0 state=unlocked owner_pid=0 window=0x0" in lstatus, lstatus

          # Confirm least-privilege kscreenlocker_greet policy is installed
          machine.succeed("grep -q 'exe_basename = .kscreenlocker_greet-wrapped' /etc/xstans/cap-policy.conf")
          machine.succeed("grep -q 'capability = session.lock' /etc/xstans/cap-policy.conf")

          cap_deny = su("xstans-probe-capture-denied")
          assert "BadAccess (10)" in cap_deny, cap_deny

      with subtest("TulsiOS SonicDE look-and-feel, panel readiness, Super+A Assistant & visual screenshot"):
          lnf = su("kreadconfig6 --file kdeglobals --group KDE --key LookAndFeelPackage").strip()
          assert lnf == "org.tulsios.sonic.desktop", lnf

          # Wait for sonicshell to finish loading its panel & desktop widgets
          machine.succeed(
              "cat > /tmp/panel-ready.sh <<'EOF'\n"
              "qdbus org.sonicde.sonicshell /SonicShell evaluateScript 'print(panels().length)'\n"
              "EOF\n"
              "chmod 755 /tmp/panel-ready.sh"
          )
          machine.wait_until_succeeds(
              "su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus /tmp/panel-ready.sh' | grep -qE '^[1-9]'",
              timeout=timedelta(minutes=2),
          )

          # Verify zero Qt6 QXcbScreen::updateColorSpaceAndEdid crashes from unprivileged daemons
          crash_logs = machine.succeed("journalctl -b --no-pager -o cat")
          assert "updateColorSpaceAndEdid" not in crash_logs, "unprivileged Qt6 daemon crashed in updateColorSpaceAndEdid!"

          # Launch an unprivileged Qt6 app (konsole) managed by sonic-win under native compositing
          machine.succeed("su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority XDG_RUNTIME_DIR=/run/user/1000 konsole >/tmp/konsole.log 2>&1 &'")
          machine.wait_until_succeeds("pgrep -u alice -f konsole", timeout=timedelta(seconds=60))

          machine.wait_until_succeeds(
              "su - alice -c 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus qdbus org.kde.kglobalaccel' | grep -q org_tulsi_Assistant",
              timeout=timedelta(seconds=60),
          )
          # Verify zero-rebuild xstans-qt6-scale QGenericPlugin is wired in the user session
          qenv = machine.succeed("su - alice -l -c 'echo $QT_QPA_GENERIC_PLUGINS,$QT_PLUGIN_PATH'")
          assert "xstansscale" in qenv and "xstans-qt6-scale" in qenv, f"missing xstans-qt6-scale env: {qenv!r}"
          machine.succeed("test -f /run/current-system/sw/share/xdg-desktop-portal/portals/xstans.portal")

          # Verify Konsole actually loaded libxstansscale.so in-process (zero Qt6 rebuild!)
          konsole_pid = machine.succeed("pgrep -o -u alice -f konsole").strip()
          kmaps = machine.succeed(f"grep -i xstansscale /proc/{konsole_pid}/maps")
          assert "libxstansscale.so" in kmaps, f"konsole did not load libxstansscale.so: {kmaps!r}"

          # Verify least-privilege xstans-screencast works live under SonicDE native mode
          probe_sc = su("xstans-screencast --probe-cap")
          assert "screencast-probe: ALLOWED" in probe_sc and "pipewire=yes" in probe_sc, probe_sc
          cap_once = su("xstans-screencast --capture-once")
          assert "capture-once:" in cap_once, cap_once

          machine.sleep(4)
          machine.succeed("pgrep -u alice -f konsole")
          machine.screenshot("xstans_sonic_native")

      with subtest("SonicDE kscreenlocker_greet drives fail-closed XSTANS-LOCK v1.0 & DEAD_LOCKED crash safety"):
          su("qdbus org.freedesktop.ScreenSaver /ScreenSaver Lock")
          machine.wait_until_succeeds(
              "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority "
              "xstans-ctl lock-status' | grep -q 'state=locked'",
              timeout=timedelta(seconds=45),
          )
          lstatus = su("xstans-ctl lock-status").strip()
          assert "state=locked" in lstatus and "window=0x0" not in lstatus, lstatus
          owner_pid = [tok.split("=", 1)[1] for tok in lstatus.split() if tok.startswith("owner_pid=")][0]
          owner_exe = machine.succeed(f"readlink /proc/{owner_pid}/exe").strip()
          assert "kscreenlocker_greet" in owner_exe, owner_exe

          # Even display.capture-authorized xstans-screencast MUST be hard-denied while locked
          machine.fail(
              "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
              "DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority xstans-screencast --capture-once'"
          )

          # SIGKILL kscreenlocker_greet -> xstans MUST NOT reveal desktop (enters dead-locked, then ksmserver respawns greeter -> locked!)
          machine.succeed(f"kill -9 {owner_pid}")
          machine.wait_until_succeeds(
              "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority "
              "xstans-ctl lock-status' | grep -qE 'state=(dead-locked|locked)'",
              timeout=timedelta(seconds=15),
          )
          post_crash = su("xstans-ctl lock-status").strip()
          assert "state=unlocked" not in post_crash, f"FAIL-OPEN REGRESSION! {post_crash}"
          machine.fail(
              "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
              "DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority xstans-screencast --capture-once'"
          )
    '';
}
