# Phase 7 Wave 7D (ADR-005 / ADR-006): TulsiOS dwm session running live on
# xstans v0.7.0 `-compositor native -cap-mode enforce` with ZERO picom / ZERO
# external compositor.
#
# Verifies:
#   - bin/xstans running with -compositor native (no Xlibre/Xorg/picom)
#   - xstans-ctl compositor-mode reports mode=native, active_cm_pid=0
#   - ADR-005 split-brain guard: external CompositeRedirectSubwindows(root, Manual)
#     rejected with BadAccess (10)
#   - XSTANS-SURFACE v2.0 SetViewport(1.50x) + Commit(REQUEST_FEEDBACK) delivers
#     live XstansSurfacePresentationFeedbackEvent (GPU_COMPOSED, presented_ns > 0)
#   - XSTANS-DISPLAY v1.0 live scaling & HDR control
#   - XSTANS-CAP v1.0 ABI v3 enforce mode blocks unprivileged root GetImage
#   - Rendered dwm + slstatus + dunst desktop screenshot (xstans_dwm_native.png)
{ self }:
{
  name = "xstans-dwm-native";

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
      tulsi.desktop = {
        session = "dwm";
        autoLoginUser = "alice";
      };
      networking.networkmanager.enable = true;
      tulsi.state = {
        enable = true;
        file = ./state-test.json;
      };
      tulsi.daemon = {
        enable = true;
        packageIndex = ./index-test.json;
        rebuildCommand = [ "${pkgs.coreutils}/bin/true" ];
      };
      environment.systemPackages = [
        pkgs.xprop
        pkgs.libnotify
        pkgs.python3
        # Unprivileged X11 probe verifying xstans-cap blocks root GetImage (BadAccess = 10)
        (pkgs.writeScriptBin "xstans-probe-capture-denied" ''
          #!${pkgs.python3}/bin/python3
          import os, socket, struct, sys

          def read_all(s, n):
              b = b""
              while len(b) < n:
                  c = s.recv(n - len(b))
                  assert c, "eof"
                  b += c
              return b

          def load_xauth():
              p = os.environ.get("XAUTHORITY", "")
              if not p or not os.path.exists(p):
                  return b"", b""
              raw = open(p, "rb").read()
              off = 0
              while off + 2 <= len(raw):
                  off += 2
                  al = struct.unpack(">H", raw[off:off+2])[0]; off += 2 + al
                  nl = struct.unpack(">H", raw[off:off+2])[0]; off += 2 + nl
                  pl = struct.unpack(">H", raw[off:off+2])[0]; off += 2
                  proto = raw[off:off+pl]; off += pl
                  dl = struct.unpack(">H", raw[off:off+2])[0]; off += 2
                  data = raw[off:off+dl]; off += dl
                  return proto, data
              return b"", b""

          def pad4(b):
              return b + b"\x00" * ((4 - len(b) % 4) % 4)

          s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
          s.connect("/tmp/.X11-unix/X0")
          proto, data = load_xauth()
          s.sendall(struct.pack("<BBHHHHH", ord("l"), 0, 11, 0, len(proto), len(data), 0) + pad4(proto) + pad4(data))
          hdr = read_all(s, 8)
          assert hdr[0] == 1, f"handshake failed: {hdr!r}"
          extra = struct.unpack("<H", hdr[6:8])[0] * 4
          body = read_all(s, extra)
          vlen = struct.unpack("<H", body[16:18])[0]
          nfmt = body[21]
          root = struct.unpack("<I", body[32 + ((vlen + 3) & ~3) + nfmt * 8 :][:4])[0]
          s.sendall(struct.pack("<BBHIhhHHI", 73, 2, 5, root, 0, 0, 1, 1, 0xffffffff))
          rep = read_all(s, 32)
          assert rep[0] == 0 and rep[1] == 10, f"expected BadAccess(10), got {rep[:4]!r}"
          print("GetImage blocked with BadAccess (10)")
        '')
        # Live X11 probe verifying ADR-005 split-brain rejection AND live
        # XSTANS-SURFACE v2.0 PresentationFeedbackEvent delivery under native mode.
        (pkgs.writeScriptBin "xstans-probe-native-mode" ''
          #!${pkgs.python3}/bin/python3
          import os, select, socket, struct, sys

          def read_all(s, n):
              b = b""
              while len(b) < n:
                  c = s.recv(n - len(b))
                  assert c, "eof"
                  b += c
              return b

          def load_xauth():
              p = os.environ.get("XAUTHORITY", "")
              if not p or not os.path.exists(p):
                  return b"", b""
              raw = open(p, "rb").read()
              off = 0
              while off + 2 <= len(raw):
                  off += 2
                  al = struct.unpack(">H", raw[off:off+2])[0]; off += 2 + al
                  nl = struct.unpack(">H", raw[off:off+2])[0]; off += 2 + nl
                  pl = struct.unpack(">H", raw[off:off+2])[0]; off += 2
                  proto = raw[off:off+pl]; off += pl
                  dl = struct.unpack(">H", raw[off:off+2])[0]; off += 2
                  data = raw[off:off+dl]; off += dl
                  return proto, data
              return b"", b""

          def pad4(b):
              return b + b"\x00" * ((4 - len(b) % 4) % 4)

          def query_ext(s, name):
              nb = name.encode("ascii")
              pb = pad4(nb)
              words = 2 + len(pb) // 4
              s.sendall(struct.pack("<BBHHH", 98, 0, words, len(nb), 0) + pb)
              rep = read_all(s, 32)
              assert rep[0] == 1 and rep[8] == 1, f"missing ext {name}: {rep[:12]!r}"
              return rep[9], rep[10]

          s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
          s.connect("/tmp/.X11-unix/X0")
          proto, data = load_xauth()
          s.sendall(struct.pack("<BBHHHHH", ord("l"), 0, 11, 0, len(proto), len(data), 0) + pad4(proto) + pad4(data))
          hdr = read_all(s, 8)
          assert hdr[0] == 1, f"handshake failed: {hdr!r}"
          extra = struct.unpack("<H", hdr[6:8])[0] * 4
          body = read_all(s, extra)
          rid_base = struct.unpack("<I", body[4:8])[0]
          vlen = struct.unpack("<H", body[16:18])[0]
          nfmt = body[21]
          root = struct.unpack("<I", body[32 + ((vlen + 3) & ~3) + nfmt * 8 :][:4])[0]

          # 1. Verify ADR-005 split-brain guard: CompositeRedirectSubwindows(root, Manual) -> BadAccess(10)
          comp_op, _ = query_ext(s, "Composite")
          s.sendall(struct.pack("<BBHII", comp_op, 0, 3, 0, 4))
          read_all(s, 32)
          s.sendall(struct.pack("<BBHIBBBB", comp_op, 2, 3, root, 1, 0, 0, 0))
          s.sendall(struct.pack("<BBH", 43, 0, 1)) # GetInputFocus sync
          err_pkt = read_all(s, 32)
          assert err_pkt[0] == 0 and err_pkt[1] == 10, f"expected BadAccess(10) on manual root redirect, got {err_pkt[:4]!r}"
          sync_rep = read_all(s, 32)
          assert sync_rep[0] == 1

          # 2. Verify XSTANS-SURFACE v2.0 live PresentationFeedbackEvent delivery
          surf_op, surf_ev = query_ext(s, "XSTANS-SURFACE")
          s.sendall(struct.pack("<BBHHH", surf_op, 0, 2, 2, 0))
          qvr = read_all(s, 32)
          assert qvr[0] == 1

          s.sendall(struct.pack("<BBH", surf_op, 1, 1))
          qmr = read_all(s, 32)
          assert qmr[0] == 1 and qmr[1] == 1 and qmr[8] == 0x1f, f"expected native mode (1) + caps(0x1f), got {qmr[:16]!r}"

          win = rid_base + 1
          s.sendall(struct.pack("<BBHIIhhHHHHII", 1, 0, 8, win, root, 20, 40, 320, 240, 0, 1, 0, 0))
          s.sendall(struct.pack("<BBHI", 8, 0, 2, win)) # MapWindow
          # SetViewport(scale_120=180 [1.50x])
          s.sendall(struct.pack("<BBHIIIIIIIIBBH", surf_op, 2, 10, win, 0, 0, 0, 0, 320, 240, 180, 0, 0, 0))
          # SetPresentation(feedback_enable=1)
          s.sendall(struct.pack("<BBHIBBBB", surf_op, 3, 3, win, 0, 0, 0, 1))
          # Commit(REQUEST_FEEDBACK | RESIZE_ACK, serial=7)
          s.sendall(struct.pack("<BBHIIIQ", surf_op, 5, 6, win, 0x3, 0, 7))

          fb_type = surf_ev + 0
          got_fb = False
          for _ in range(40):
              r, _, _ = select.select([s], [], [], 0.25)
              if not r:
                  continue
              ep = read_all(s, 32)
              if (ep[0] & 0x7f) == fb_type:
                  _, _, _, ev_win, p_ns, ref_ns, seq_lo, flags, out_id = struct.unpack("<BBHIQIIII", ep)
                  assert ev_win == win, f"wrong window {ev_win} != {win}"
                  assert p_ns > 0 and ref_ns > 0, f"bad timing p_ns={p_ns} ref_ns={ref_ns}"
                  assert (flags & 0x10) != 0, f"expected GPU_COMPOSED flag, got {flags:#x}"
                  print(f"native-probe PASS: split_brain=BadAccess(10) feedback_win={ev_win} out={out_id} seq={seq_lo} flags={flags:#x} refresh_ns={ref_ns}")
                  got_fb = True
                  break
          assert got_fb, "timed out waiting for XstansSurfacePresentationFeedbackEvent"
        '')
      ];
      virtualisation = {
        memorySize = 2048;
        cores = 2;
      };
    };

  testScript = ''
    def su(cmd):
        return machine.succeed(
            "su - alice -c 'DISPLAY=:0 XAUTHORITY=/run/user/1000/ocimum-xauthority "
            f"XDG_RUNTIME_DIR=/run/user/1000 {cmd}'"
        )

    start_all()
    machine.wait_for_unit("greetd.service", timeout=120)
    machine.wait_for_unit("xstans-starah-bridge.service", timeout=60)

    with subtest("dwm session starts on xstans -compositor native with zero picom"):
        machine.wait_until_succeeds("pgrep -u alice -x dwm", timeout=120)
        machine.wait_until_succeeds("pgrep -u alice -x xstans", timeout=60)
        pid = machine.succeed("pgrep -o -u alice -x xstans").strip()
        exe = machine.succeed(f"readlink /proc/{pid}/exe").strip()
        cmdline = machine.succeed(f"tr '\\0' ' ' < /proc/{pid}/cmdline").strip()
        assert "-xstans-" in exe and exe.endswith("/bin/xstans"), exe
        assert "-compositor native" in cmdline, cmdline
        machine.fail("pgrep -x Xlibre || pgrep -x Xorg || pgrep -x picom")

    with subtest("ADR-005 native mode, split-brain rejection & live XSTANS-SURFACE v2 feedback"):
        cmode = su("xstans-ctl compositor-mode")
        assert "mode=native" in cmode and "active_cm_pid=0" in cmode, cmode
        probe = su("xstans-probe-native-mode")
        assert "native-probe PASS" in probe, probe

    with subtest("XSTANS-DISPLAY v1.0 live fractional scaling and HDR control"):
        outs = su("xstans-ctl outputs")
        assert "scale=120/120(1.00x)" in outs, outs
        su("xstans-ctl set-scale 0 150")
        outs_scaled = su("xstans-ctl outputs")
        assert "scale=150/120(1.25x)" in outs_scaled, outs_scaled
        su("xstans-ctl set-hdr 0 on 1000")
        outs_hdr = su("xstans-ctl outputs")
        assert "color=BT.2020/PQ hdr=on" in outs_hdr, outs_hdr
        su("xstans-ctl set-hdr 0 off 80")
        su("xstans-ctl set-scale 0 120")

    with subtest("XSTANS-CAP v1.0 ABI v3 enforce mode blocks unprivileged root capture"):
        status = su("xstans-ctl cap-status")
        assert "version=1.0 abi=3 mode=enforce" in status and "peercred=1" in status, status
        out = su("xstans-probe-capture-denied")
        assert "BadAccess (10)" in out, out

    with subtest("graphical-session.target, Starah, slstatus, dunst and native desktop screenshot"):
        for unit in ["graphical-session.target", "starah-session.service"]:
            machine.wait_until_succeeds(
                f"su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 systemctl --user is-active {unit}'",
                timeout=120,
            )
        machine.wait_until_succeeds("pgrep -u alice -x slstatus", timeout=60)
        su('notify-send TulsiOS "Running on xstans -compositor native, zero picom"')
        machine.wait_until_succeeds("pgrep -u alice -f bin/dunst", timeout=60)
        machine.sleep(2)
        machine.screenshot("xstans_dwm_native")
  '';
}
