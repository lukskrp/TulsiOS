# The ISO's live session (nix/hosts/iso/live.nix) in an ordinary VM, without
# building an ISO: Ocimum Desktop logs in as `nixos` and Calamares starts, as
# root through pkexec, showing TulsiOS's pages. Screenshots of each page.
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
      # The test finds Calamares' window and clicks its sidebar switch.
      environment.systemPackages = [
        pkgs.xwininfo
        pkgs.xdotool
      ];
      # Test-only xstans-cap rules so xdotool can click Calamares' sidebar switch
      # while keeping production sessions default-deny for input.inject.
      tulsi.display.xstans.extraPolicyRules = ''
        [[rule]]
        exe_basename = xdotool
        capability = input.inject
        verdict = allow

        [[rule]]
        exe_basename = xdotool
        capability = input.hotkey
        verdict = allow

        [[rule]]
        exe_basename = xdotool
        capability = display.introspect
        verdict = allow

        [[rule]]
        exe_basename = xdotool
        capability = window.manage
        verdict = allow
      '';
    };

  testScript = ''
    import re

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

    def as_session(command):
        # As the live user, in the session's X display (its XAUTHORITY).
        xauth = machine.succeed(
            "tr '\\0' '\\n' < /proc/$(pgrep -u nixos -o -f bin/.*nemo-desktop)/environ "
            "| sed -n 's/^XAUTHORITY=//p'"
        ).strip()
        return machine.succeed(f"su - nixos -c 'DISPLAY=:0 XAUTHORITY={xauth} {command}'")

    def calamares_window():
        # (x, y, width, height) of Calamares' main window, from the X server.
        tree = as_session("xwininfo -root -tree 2>/dev/null")
        for line in tree.splitlines():
            if "alamares" not in line and "TulsiOS" not in line:
                continue
            print(line)
            found = re.search(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)\s+\+(-?\d+)\+(-?\d+)", line)
            if found and int(found.group(1)) >= 700:
                w, h, _, _, x, y = map(int, found.groups())
                return x, y, w, h
        return None

    machine.start()
    machine.wait_for_unit("graphical.target", timeout=300)

    with subtest("Ocimum Desktop logs in as nixos"):
        machine.wait_until_succeeds("pgrep -u nixos -f cinnamon-session", timeout=300)
        machine.succeed("grep -qx 'ID=tulsios' /etc/os-release")
        # The greeter's launcher once replaced the session's PATH, which hid the
        # setuid wrappers ("pkexec must be setuid root").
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
        # The welcome page's checks (the internet one waits for its timeout, offline).
        # Clicking through the pages is the manual Hyper-V run's job (ADR 0016).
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
        # "Light mode", at the bottom of the sidebar, right of About.
        def click_switch():
            as_session(f"xdotool mousemove {x + 126} {y + h - 13} click 1")
            machine.sleep(2)
        click_switch()
        light = pixel(*page)
        print(f"page pixel, light: {light}")
        machine.screenshot("calamares_light")
        assert min(light) > 200, light
        # And back.
        click_switch()
        again = pixel(*page)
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
