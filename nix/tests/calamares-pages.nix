# Wave 5.4: the forked packagechooser pages in the real installer.
# The live session (checks.live-session) only drives the Welcome page, and
# reaching the Desktop page through the full sequence means filling the
# Users form. So this test starts Calamares, then trims the show sequence
# in its (VM-local) settings.conf copy down to Desktop -> Toolkit ->
# Extra software -> Media -> Memory and relaunches it: the relevant page
# order, and with it the GlobalStorage toolkit guard, is unchanged.
# It drives the pages by keyboard/pointer and screenshots each state:
# desktop icons, GTK-only greying out VLC/Lutris, checkboxes (all, one,
# none), and the VLC/Lunduke exclusive pair.
{ self }:
{
  name = "calamares-pages";

  nodes.machine =
    { lib, pkgs, ... }:
    {
      imports = [
        self.nixosModules.default
        ../hosts/iso/live.nix
      ];
      users.users.nixos = {
        isNormalUser = true;
        extraGroups = [
          "wheel"
          "networkmanager"
          "video"
        ];
        initialHashedPassword = "";
      };
      security.polkit.extraConfig = ''
        polkit.addRule(function(action, subject) {
          if (subject.isInGroup("wheel")) {
            return polkit.Result.YES;
          }
        });
      '';
      hardware.enableAllFirmware = lib.mkForce false;
      virtualisation.memorySize = 4096;
      virtualisation.cores = 4;
      virtualisation.emptyDiskImages = [ (24 * 1024) ];
      virtualisation.resolution = {
        x = 1280;
        y = 800;
      };
      boot.kernelModules = [ "uinput" ];
      environment.systemPackages = [ pkgs.dotool ];
    };

  testScript = ''
    import json
    import re
    import shlex
    import time

    def screendump_ppm():
        path = machine.shared_dir / "screen.ppm"
        machine.send_monitor_command(f"screendump {path}")
        return path.read_bytes()

    def ppm_pixels(data):
        header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+\d+\s", data)
        assert header is not None, "screendump is not a binary PPM"
        w, h = int(header.group(1)), int(header.group(2))
        return w, h, data[header.end():]

    def pixel(x, y):
        w, h, body = ppm_pixels(screendump_ppm())
        offset = (y * w + x) * 3
        return tuple(body[offset:offset + 3])

    def diff_frac(a, b):
        wa, ha, ba = ppm_pixels(a)
        wb, hb, bb = ppm_pixels(b)
        assert (wa, ha) == (wb, hb)
        diff = sum(1 for i in range(0, len(ba), 3 * 997) if ba[i:i+3] != bb[i:i+3])
        return diff / max(1, (len(ba) // 3) // 997)

    def saturated_in_region(x0, y0, x1, y1):
        w, h, body = ppm_pixels(screendump_ppm())
        count = 0
        for y in range(y0, y1, 2):
            base = y * w * 3
            for x in range(x0, x1, 2):
                o = base + x * 3
                r, g, b = body[o], body[o + 1], body[o + 2]
                if max(r, g, b) - min(r, g, b) > 80:
                    count += 1
        return count

    def cinnamon_eval(js):
        env = "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0"
        cmd = f"{env} gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval " + shlex.quote(js)
        out = machine.succeed("su - nixos -c " + shlex.quote(cmd)).strip()
        assert out.startswith("(true, "), f"Cinnamon.Eval failed: {out}"
        import ast
        val = ast.literal_eval(out[len("(true, "):-1])
        return val

    def calamares_window():
        js = (
            "global.get_window_actors().map(a => {"
            " const w = a.meta_window; const r = w.get_frame_rect();"
            " return {title: String(w.get_title() || String()), cls: String(w.get_wm_class() || String()),"
            " x: r.x, y: r.y, w: r.width, h: r.height};"
            "})"
        )
        wins = json.loads(cinnamon_eval(js))
        print("Open windows:", wins)
        for w in wins:
            if ("TulsiOS" in w["title"] or "alamares" in w["title"] or "calamares" in w["cls"].lower()) and w["w"] >= 700:
                return w["x"], w["y"], w["w"], w["h"]
        return None

    def start_dotool():
        machine.succeed("DOTOOL_PIPE=/run/dotool-pipe dotoold >/tmp/dotoold.log 2>&1 &")
        machine.wait_until_succeeds("test -p /run/dotool-pipe", timeout=30)

    def wayland_click(x, y):
        for tx, ty in [(x - 10, y - 10), (x, y)]:
            fx, fy = tx / 1280.0, ty / 800.0
            machine.succeed(
                f"printf 'mouseto {fx:.6f} {fy:.6f}\n' | DOTOOL_PIPE=/run/dotool-pipe dotoolc"
            )
            time.sleep(0.25)
        machine.succeed("printf 'buttondown left\n' | DOTOOL_PIPE=/run/dotool-pipe dotoolc")
        time.sleep(0.15)
        machine.succeed("printf 'buttonup left\n' | DOTOOL_PIPE=/run/dotool-pipe dotoolc")

    def shot(name):
        machine.screenshot(name)
        return screendump_ppm()

    machine.start()
    machine.wait_for_unit("graphical.target", timeout=300)
    start_dotool()
    machine.wait_until_succeeds("pgrep -u nixos -f cinnamon-session", timeout=300)
    machine.wait_until_succeeds("test -S /run/user/1000/wayland-0", timeout=180)
    machine.wait_until_succeeds("pgrep -u root -f '[c]alamares'", timeout=300)
    machine.sleep(10)

    with subtest("trim the sequence to the choice pages and relaunch"):
        machine.succeed("pkill -f '[c]alamares' || true")
        machine.wait_until_succeeds("! pgrep -f '[c]alamares'", timeout=30)
        # The store is read-only in the VM, so copy the config tree to
        # /tmp, trim the copy, and relaunch with -c (app-data dir wins
        # the settings.conf search) plus -X (XDG dirs for branding/modules).
        machine.succeed(
            "ext=$(echo /nix/store/*-calamares-tulsios-extensions-* | cut -d' ' -f1); "
            "echo extensions $ext; "
            "mkdir -p /tmp/caltest/calamares; cp -r $ext/etc/calamares/. /tmp/caltest/calamares/; "
            "ln -sfn $ext/share/calamares/branding /tmp/caltest/calamares/branding; "
            "calpkg=$(echo /nix/store/*-calamares-3.4.2 | cut -d' ' -f1); ln -sfn $calpkg/share/calamares/qml /tmp/caltest/calamares/qml; "
            "sed -i '/^  - welcome$/d; /^  - locale$/d; /^  - keyboard$/d; /^  - users$/d' /tmp/caltest/calamares/settings.conf; "
            "grep -A12 '^- show:' /tmp/caltest/calamares/settings.conf"
        )
        # The extras' availability probe needs a cache: serve every
        # manifest hash from a local fake narinfo cache (empty files
        # are enough -- the probe only asks existence) and point the
        # copied extras config at it. The VM has no other network.
        machine.succeed(
            "ext=$(echo /nix/store/*-calamares-tulsios-extensions-* | cut -d' ' -f1); "
            "ccd=$ext/share/tulsios/extra-closures; echo manifests $ccd; "
            "mkdir -p /tmp/narinfo-cache; "
            "for f in $ccd/*.txt; do while read -r p; do h=$(basename $p | cut -d- -f1); touch /tmp/narinfo-cache/$h.narinfo; done < $f; done; "
            "ls /tmp/narinfo-cache | wc -l; "
            "sed -i 's|https://cache.skarptech.org/tulsi|http://127.0.0.1:8377|g; s|https://cache.nixos.org|http://127.0.0.1:8377|g' "
            "/tmp/caltest/calamares/modules/packagechooser-extras.conf; "
            "nohup python3 -m http.server 8377 --bind 127.0.0.1 --directory /tmp/narinfo-cache >/tmp/narinfo-server.log 2>&1 & "
            "sleep 1; curl -s -o /dev/null -w 'fake-cache:%{http_code}\\n' http://127.0.0.1:8377/nonexistent.narinfo"
        )
        # Relaunch the wrapper directly as root (no pkexec/agent needed
        # under the test driver): -c wins the settings.conf search,
        # -X adds the wrapper's XDG dirs for branding/module configs.
        # First a foreground diagnostic run (killed by timeout if it
        # stays up, which is the success case) to surface startup errors.
        env = "WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 DISPLAY=:0 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus"
        status, out = machine.execute(
            f"echo CALAMARES_BIN=$(which calamares); ls /tmp/caltest/calamares/; "
            f"timeout 25 env {env} calamares -c /tmp/caltest/calamares -X 2>&1; echo RC:$?"
        )
        print("foreground calamares diagnostic (status", status, "):")
        print(out)
        machine.succeed(
            f"{env} nohup calamares -c /tmp/caltest/calamares -X >/tmp/calamares.log 2>&1 &"
        )
        machine.sleep(5)
        status, out = machine.execute("cat /tmp/calamares.log; echo ---PS---; ps aux | grep -i '[c]alamares' || true")
        print("background launch log/ps:")
        print(out)
        machine.wait_until_succeeds("pgrep -u root -f '[c]alamares'", timeout=120)
        machine.sleep(15)

    with subtest("Desktop page shows an icon per desktop"):
        window: tuple[int, int, int, int] | None = None
        for _ in range(20):
            window = calamares_window()
            if window is not None:
                break
            time.sleep(3)
        print("Calamares window:", window)
        assert window is not None
        x, y, w, h = window
        before = shot("desktop_page")
        # List area (right of the sidebar): the six desktop icons are
        # colorful; a text-only list has almost no saturated pixels.
        sat = saturated_in_region(x + int(w * 0.17), y + int(h * 0.10), x + int(w * 0.48), y + int(h * 0.85))
        print("saturated pixels in desktop list region:", sat)
        assert sat > 200, sat
        # Geometry helpers (fractions calibrated from the screenshots).
        # Row actions go through the keyboard (arrows + Space) after a
        # focus click, so row positions only need to land on the list.
        list_cx = x + int(w * 0.33)
        def row_y(i):
            return y + int(h * 0.131) + i * int(h * 0.075)
        def wait_change(prev):
            for _ in range(25):
                time.sleep(1)
                cur = screendump_ppm()
                if diff_frac(prev, cur) > 0.002:
                    return cur
            return screendump_ppm()
        def click_next():
            # &Next mnemonic (CalamaresWindow) -- no pixel hunting.
            prev = screendump_ppm()
            machine.send_key("alt-n")
            return wait_change(prev)
        def click_back():
            prev = screendump_ppm()
            machine.send_key("alt-b")
            return wait_change(prev)
        def keys(*names):
            for name in names:
                machine.send_key(name)
                time.sleep(0.4)
        def focus_list(row=0):
            wayland_click(list_cx, row_y(row))
            machine.sleep(1)
        # Arrow through the desktops: focus the list, Down x5, Up x5.
        wayland_click(list_cx, row_y(0))
        machine.sleep(1)
        for _ in range(5):
            machine.send_key("down")
            time.sleep(0.3)
        shot("desktop_last")
        for _ in range(5):
            machine.send_key("up")
            time.sleep(0.3)
        after = shot("desktop_ocimum")
        assert diff_frac(before, after) < 0.2, "returning to Ocimum should look like the start"

    with subtest("Toolkit GTK-only greys out VLC and Lutris on Extra software"):
        prev = screendump_ppm()
        cur = click_next()
        shot("toolkit_page")
        assert diff_frac(prev, cur) > 0.01, "Toolkit page should differ from Desktop"
        # Toolkit rows are compact text rows: focus the list, Down to
        # "GTK only" (second row; "Any software" is the default focus).
        wayland_click(list_cx, y + int(h * 0.09))
        machine.sleep(1)
        keys("down")
        shot("toolkit_gtkonly")
        prev = cur
        cur = click_next()
        shot("extras_gtkonly")
        assert diff_frac(prev, cur) > 0.01, "Extra software page should differ from Toolkit"
        # VLC's cone (row 3 icon zone) is desaturated while disabled.
        vlc_sat_gtk = saturated_in_region(
            x + int(w * 0.21), row_y(3) - int(h * 0.03), x + int(w * 0.29), row_y(3) + int(h * 0.03)
        )
        print("VLC saturated pixels under GTK-only:", vlc_sat_gtk)
        # Tick LibreOffice (row 0) and Bottles (row 1) by keyboard.
        focus_list(0)
        keys("spc", "down", "spc")
        shot("extras_gtkonly_checked")

    with subtest("Any software: VLC and Lunduke Video are exclusive"):
        prev = screendump_ppm()
        cur = click_back()
        shot("toolkit_back")
        assert diff_frac(prev, cur) > 0.01, "Back should return to the Toolkit page"
        # Focus the list and go Up to "Any software" (first row).
        wayland_click(list_cx, y + int(h * 0.09))
        machine.sleep(1)
        keys("up")
        prev = cur
        cur = click_next()
        shot("extras_any")
        assert diff_frac(prev, cur) > 0.01, "Extra software page should differ from Toolkit"
        # VLC enabled again: its cone is saturated now (was greyed out).
        vlc_sat_any = saturated_in_region(
            x + int(w * 0.21), row_y(3) - int(h * 0.03), x + int(w * 0.29), row_y(3) + int(h * 0.03)
        )
        print("VLC saturated pixels under Any software:", vlc_sat_any)
        assert vlc_sat_gtk < vlc_sat_any * 0.6, (vlc_sat_gtk, vlc_sat_any)
        # Tick VLC (row 3), then Lunduke Video (row 4): VLC unchecks.
        focus_list(0)
        keys("down", "down", "down", "spc")
        shot("extras_vlc")
        keys("down", "spc")
        shot("extras_exclusive")

    with subtest("extras missing from the caches grey out instead of failing later"):
        # Take lutris's and vlc's unshared hashes off the fake cache,
        # then revisit Extra software: the probe re-runs on show and
        # greys those two out (desaturated icons) with a tooltip.
        machine.succeed(
            "ext=$(echo /nix/store/*-calamares-tulsios-extensions-* | cut -d' ' -f1); "
            "ccd=$ext/share/tulsios/extra-closures; "
            "for id in libreoffice bottles lunduke-video msfonts xournal gimp solitaire; do cat $ccd/$id.txt; done "
            "| while read -r p; do basename $p | cut -d- -f1; done | sort -u > /tmp/other-hashes.txt; "
            "for id in lutris vlc; do while read -r p; do h=$(basename $p | cut -d- -f1); "
            "grep -qx $h /tmp/other-hashes.txt || rm -f /tmp/narinfo-cache/$h.narinfo; done < $ccd/$id.txt; done; "
            "ls /tmp/narinfo-cache | wc -l"
        )
        prev = screendump_ppm()
        cur = click_back()
        assert diff_frac(prev, cur) > 0.01, "Back should return to the Toolkit page"
        cur = click_next()
        shot("extras_revisit")
        # Poll until the probe has greyed VLC's cone (row 3 icon zone).
        sat = -1
        for _ in range(30):
            sat = saturated_in_region(
                x + int(w * 0.21), row_y(3) - int(h * 0.03), x + int(w * 0.29), row_y(3) + int(h * 0.03)
            )
            if sat == 0:
                break
            time.sleep(1)
        print("VLC saturated pixels after cache removal:", sat)
        assert sat == 0, sat
        # Hover the VLC row: the tooltip explains (screenshot for review).
        wayland_click(list_cx, row_y(3))
        machine.sleep(2)
        shot("extras_unavailable")

    with subtest("Nothing ticked still continues to Media"):
        # Untick Lunduke (row 4), LibreOffice (row 0) and Bottles
        # (row 1), ticked earlier and still ticked.
        focus_list(0)
        keys("down", "down", "down", "down", "spc", "home", "spc", "down", "spc")
        shot("extras_none")
        prev = screendump_ppm()
        cur = click_next()
        shot("media_page")
        assert diff_frac(prev, cur) > 0.01, "Media page should differ from Extra software"
  '';
}
