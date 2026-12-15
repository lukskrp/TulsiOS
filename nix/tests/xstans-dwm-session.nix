# Side-by-side evaluation test (ADR 0072): TulsiOS dwm session running on
# xstans (instead of XLibre) with default-deny xstans-cap enforcement,
# xstans-starah-bridge, and live XSTANS-DISPLAY fractional scaling & HDR.
{ self }:
{
  name = "xstans-dwm-session";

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

          proto, data = load_xauth()
          s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
          s.connect("/tmp/.X11-unix/X0")
          def pad4(b): return b + b"\x00" * ((4 - (len(b) & 3)) & 3)
          s.sendall(struct.pack("<BBHHHHH", ord("l"), 0, 11, 0, len(proto), len(data), 0) + pad4(proto) + pad4(data))
          hdr = read_all(s, 8)
          assert hdr[0] == 1, f"handshake rejected: {hdr[0]}"
          extra = struct.unpack("<H", hdr[6:8])[0] * 4
          body = read_all(s, extra)
          vlen = struct.unpack("<H", body[16:18])[0]
          nfmt = body[21]
          roff = 32 + ((vlen + 3) & ~3) + nfmt * 8
          root = struct.unpack("<I", body[roff:roff+4])[0]
          # Attempt unprivileged GetImage on root -> MUST fail closed with BadAccess (10)
          s.sendall(struct.pack("<BBHIhhHHI", 73, 2, 5, root, 0, 0, 8, 8, 0xffffffff))
          rep = read_all(s, 32)
          assert rep[0] == 0 and rep[1] == 10, f"expected X_Error BadAccess(10), got type={rep[0]} code={rep[1]}"
          print("OK: unprivileged root GetImage blocked with BadAccess (10)")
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
    machine.wait_until_succeeds("test -S /run/xstans/delegate.sock", timeout=60)

    with subtest("autologin starts dwm on xstans (not XLibre)"):
        machine.wait_until_succeeds("pgrep -u alice -x dwm", timeout=180)
        pid = machine.succeed("pgrep -o -u alice -x xstans").strip()
        exe = machine.succeed(f"readlink /proc/{pid}/exe").strip()
        assert "-xstans-" in exe and exe.endswith("/bin/xstans"), exe
        machine.fail("pgrep -x Xlibre || pgrep -x Xorg")

    with subtest("XSTANS-DISPLAY v1.0 live fractional scaling and HDR control"):
        outs = su("xstans-ctl outputs")
        assert "scale=120/120(1.00x)" in outs, outs
        su("xstans-ctl set-scale 0 150")
        outs_scaled = su("xstans-ctl outputs")
        assert "scale=150/120(1.25x)" in outs_scaled, outs_scaled
        su("xstans-ctl set-hdr 0 on 1000")
        outs_hdr = su("xstans-ctl outputs")
        assert "color=BT.2020/PQ hdr=on" in outs_hdr, outs_hdr
        # Reset cleanly
        su("xstans-ctl set-hdr 0 off 80")
        su("xstans-ctl set-scale 0 120")

    with subtest("XSTANS-CAP v1.0 enforce mode blocks unprivileged root capture"):
        status = su("xstans-ctl cap-status")
        assert "version=1.0 abi=3 mode=enforce" in status and "peercred=1" in status, status
        cmode = su("xstans-ctl compositor-mode")
        assert "mode=external" in cmode, cmode
        out = su("xstans-probe-capture-denied")
        assert "BadAccess (10)" in out, out

    with subtest("graphical-session.target, Starah, slstatus and desktop screenshot"):
        for unit in ["graphical-session.target", "starah-session.service"]:
            machine.wait_until_succeeds(
                f"su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 systemctl --user is-active {unit}'",
                timeout=120,
            )
        machine.wait_until_succeeds("pgrep -u alice -x slstatus", timeout=60)
        su("notify-send TulsiOS 'Running on xstans'")
        machine.wait_until_succeeds("pgrep -u alice -f bin/dunst", timeout=60)
        machine.sleep(2)
        machine.screenshot("xstans_dwm_session")
  '';
}
