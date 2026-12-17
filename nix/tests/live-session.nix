# The ISO's live session (nix/hosts/iso/live.nix) in an ordinary VM, without
# building an ISO: Ocimum Desktop (Wayland) logs in as `nixos` and Calamares
# starts, as root through pkexec, showing TulsiOS's pages. Screenshots of each page.
{ self }:
{
  name = "live-session";

  nodes.machine =
    { lib, pkgs, ... }:
    {
      imports = [
        self.nixosModules.default
        ../hosts/iso/live.nix
      ];
      # What the ISO gets from nixpkgs' installation-device and graphical-base
      # profiles (not imported here: they set nixpkgs.overlays and ISO-only options).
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
      # A disk to install onto, for the welcome page's storage check (20 GB).
      virtualisation.emptyDiskImages = [ (24 * 1024) ];
      virtualisation.resolution = {
        x = 1280;
        y = 800;
      };
      # Simulate real pointer clicks via kernel uinput (works natively on Wayland).
      boot.kernelModules = [ "uinput" ];
      environment.systemPackages = [ pkgs.dotool ];
    };

  testScript = ''
    import json
    import re
    import shlex
    import time

    def pixel(x, y):
        # QEMU's screendump writes a binary PPM (P6) on the host.
        path = machine.shared_dir / "screen.ppm"
        machine.send_monitor_command(f"screendump {path}")
        data = path.read_bytes()
        header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+\d+\s", data)
        assert header is not None, "screendump is not a binary PPM"
        width = int(header.group(1))
        offset = header.end() + (y * width + x) * 3
        return tuple(data[offset:offset + 3])

    def cinnamon_eval(js):
        env = "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0"
        cmd = f"{env} gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval " + shlex.quote(js)
        out = machine.succeed("su - nixos -c " + shlex.quote(cmd)).strip()
        assert out.startswith("(true, "), f"Cinnamon.Eval failed: {out}"
        # Strip outer GVariant tuple `(true, '...')` and unescape GVariant string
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
        # Approach from slightly offset so pointer enter/motion events reach Qt cleanly.
        for tx, ty in [(x - 10, y - 10), (x, y)]:
            fx, fy = tx / 1280.0, ty / 800.0
            machine.succeed(
                f"printf 'mouseto {fx:.6f} {fy:.6f}\n' | DOTOOL_PIPE=/run/dotool-pipe dotoolc"
            )
            time.sleep(0.25)
        machine.succeed("printf 'buttondown left\n' | DOTOOL_PIPE=/run/dotool-pipe dotoolc")
        time.sleep(0.15)
        machine.succeed("printf 'buttonup left\n' | DOTOOL_PIPE=/run/dotool-pipe dotoolc")
    machine.start()
    machine.wait_for_unit("graphical.target", timeout=300)
    start_dotool()

    with subtest("Ocimum Desktop (Wayland) logs in as nixos"):
        machine.wait_until_succeeds("pgrep -u nixos -f cinnamon-session", timeout=300)
        machine.wait_until_succeeds("test -S /run/user/1000/wayland-0", timeout=180)
        machine.fail("pgrep -x X || pgrep -x Xorg")
        machine.succeed("grep -qx 'ID=tulsios' /etc/os-release")
        session_path = machine.succeed(
            "tr '\\0' '\\n' < /proc/$(pgrep -u nixos -o -f cinnamon-session)/environ | grep '^PATH='"
        )
        print(session_path)
        assert "/run/wrappers/bin" in session_path, session_path

    with subtest("Calamares starts at login, as root through pkexec"):
        print(machine.succeed("ls /run/current-system/sw/etc/xdg/autostart/"))
        print(machine.succeed("grep -h '^Exec' /run/current-system/sw/etc/xdg/autostart/calamares.desktop"))
        machine.wait_until_succeeds(
            "ps -u root -o args= | grep -v -e pkexec -e grep | grep -q calamares", timeout=300
        )
        print(machine.succeed("ps -eo user,pid,args | grep -i [c]alamares"))
        machine.sleep(45)
        machine.screenshot("calamares_welcome")
        machine.succeed("ps -u root -o args= | grep -v -e pkexec -e grep | grep -q calamares")

    with subtest("the installer starts dark, and its sidebar switch makes it light (ADR 0069)"):
        window = calamares_window()
        print(f"Calamares window: {window}")
        assert window is not None
        x, y, w, h = window
        # The page, right of the sidebar, halfway down: dark.
        page = (x + w * 3 // 4, y + h // 2)
        dark = pixel(*page)
        print(f"page pixel, dark: {dark}")
        machine.screenshot("calamares_dark")
        assert sum(dark) < 3 * 90, dark
        # "Light mode", at the bottom of the sidebar, right of About (in frame coords).
        def click_switch(expect_light):
            for _ in range(3):
                wayland_click(x + 125, y + h - 16)
                machine.sleep(2)
                c = pixel(*page)
                if (min(c) > 200) if expect_light else (sum(c) < 3 * 90):
                    return c
            return pixel(*page)
        light = click_switch(True)
        print(f"page pixel, light: {light}")
        machine.screenshot("calamares_light")
        assert min(light) > 200, light
        # And back.
        again = click_switch(False)
        print(f"page pixel, dark again: {again}")
        assert sum(again) < 3 * 90, again

    with subtest("the installer's logo is sharp: a 512 px PNG and the vector"):
        branding = machine.succeed(
            "ls -d /nix/store/*-calamares-tulsios-extensions-*/share/calamares/branding/tulsios | head -1"
        ).strip()
        machine.succeed(f"grep -q 'productLogo: *\"logo.png\"' {branding}/branding.desc")
        size = machine.succeed(f"od -An -tu1 -j16 -N8 {branding}/logo.png").split()
        width = int.from_bytes(bytes(map(int, size[0:4])), "big")
        assert width == 512, size
        machine.fail(f"grep -q 'data:image' {branding}/logo.svg")

    with subtest("the online check ships a closure manifest per installer extra"):
        closures = machine.succeed(
            "ls -d /nix/store/*-calamares-tulsios-extensions-*/share/tulsios/extra-closures | head -1"
        ).strip()
        for extra in ["libreoffice", "bottles", "lutris", "msfonts", "gimp"]:
            machine.succeed(f"test -s {closures}/{extra}.txt")
            machine.succeed(f"head -1 {closures}/{extra}.txt | grep -q '^/nix/store/'")
  '';
}
