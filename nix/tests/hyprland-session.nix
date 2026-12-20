# Hyprland tiling Wayland session (ADR 0072): boots via Ocimum Greeter autologin
# into Hyprland 0.57.2 running the Omarchy shell (Quickshell bar, dock, menus,
# notifications, idle), Starah, and Velocitty (native OTK/GTK3-O on Wayland)
# with zero XLibre X server in the session.
{ self }:
{
  name = "hyprland-session";

  nodes.machine =
    { modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.desktop = {
        session = "hyprland";
        autoLoginUser = "alice";
      };
      # First-login Starah window would cover the tiled layout during screenshots.
      services.starah.session.enable = false;
      virtualisation.memorySize = 2048;
      virtualisation.cores = 4;
      virtualisation.resolution = {
        x = 1280;
        y = 800;
      };
    };

  testScript = ''
    import json
    import shlex

    def detect_wayland_socket():
        return machine.succeed(
            "ls -1 /run/user/1000/wayland-* 2>/dev/null | grep -v '\\.lock$' | head -n 1 | xargs -r basename"
        ).strip()

    def alice_cmd(cmd):
        sock = detect_wayland_socket()
        sig = machine.succeed("ls -1 /run/user/1000/hypr/ | head -n 1").strip()
        env = (
            f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
            f"XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY={shlex.quote(sock)} "
            f"HYPRLAND_INSTANCE_SIGNATURE={shlex.quote(sig)} "
            f"XDG_CURRENT_DESKTOP=Hyprland OMARCHY_PATH=/etc/omarchy "
            f"XDG_DATA_DIRS=/run/current-system/sw/share"
        )
        return "su - alice -c " + shlex.quote(f"{env} {cmd}")

    def as_alice(cmd):
        return machine.succeed(alice_cmd(cmd))

    machine.wait_for_unit("graphical.target", timeout=180)

    with subtest("Hyprland boots natively on Wayland with zero XLibre X server"):
        machine.wait_until_succeeds("pgrep -u alice -f Hyprland", timeout=120)
        machine.wait_until_succeeds("ls /run/user/1000/hypr/*/.socket.sock", timeout=120)
        machine.fail("pgrep -x X || pgrep -x Xorg")
        session_type = machine.succeed(
            r"tr '\0' '\n' < /proc/$(pgrep -u alice -o -x .Hyprland-wrapp || pgrep -u alice -o -f 'bin/\.?Hyprland')/environ "
            r"| sed -n 's/^XDG_SESSION_TYPE=//p'"
        ).strip()
        assert session_type == "wayland", f"Expected wayland, got {session_type!r}"
        machine.succeed("test -f /home/alice/.config/hypr/hyprland.lua")
        machine.succeed("test -f /home/alice/.local/state/omarchy/current/theme/colors.toml")

    with subtest("Omarchy shell: bar, dock, notifications, and Starah run"):
        machine.wait_until_succeeds("pgrep -u alice -f quickshell", timeout=120)
        machine.wait_until_succeeds(alice_cmd("hyprctl layers -j | grep -q omarchy-bar"), timeout=120)
        machine.wait_until_succeeds(alice_cmd("busctl --user list | grep -q org.freedesktop.Notifications"), timeout=120)
        layers = json.dumps(json.loads(as_alice("hyprctl layers -j")))
        for want in ("omarchy-bar", "omarchy-dock", "omarchy-background", "omarchy-notifications"):
            assert want in layers, f"{want} missing from layers: {layers[:3000]}"
        machine.wait_for_unit("starahd.service", timeout=60)
        monitors = json.loads(as_alice("hyprctl monitors -j"))
        assert len(monitors) >= 1, monitors
        machine.log(f"Hyprland monitors: {monitors}")
        machine.sleep(3)
        machine.screenshot("hyprland_desktop")

    with subtest("Omarchy menu and keybindings answer through the shell IPC"):
        assert as_alice("omarchy-shell shell ping").strip() == "ok"
        menu = machine.succeed("cat /etc/omarchy/default/omarchy/omarchy-menu.jsonc")
        assert "ocimum-software-center --upgrade" in menu, "Update is not the Software Center"
        assert "tulsi-windows-box" in menu, "Windows VM rows are not TulsiOS's Windows Box"
        for line in menu.splitlines():
            if '"install.package"' in line or '"remove.package"' in line:
                assert "ocimum-software-center" in line, line
        as_alice("omarchy-menu summon root")
        machine.sleep(2)
        machine.screenshot("hyprland_menu")
        machine.log(as_alice("hyprctl layers -j")[:4000])
        as_alice("omarchy-menu close")
        machine.sleep(1)

    with subtest("OTK Velocitty runs natively on Wayland and Omarchy theming applies"):
        as_alice("velocitty >/tmp/velocitty.log 2>&1 &")
        machine.wait_until_succeeds(
            "su - alice -c "
            + shlex.quote(
                "XDG_RUNTIME_DIR=/run/user/1000 "
                "HYPRLAND_INSTANCE_SIGNATURE=$(ls -1 /run/user/1000/hypr/ | head -n 1) "
                "hyprctl clients -j | grep -qi velocitty"
            ),
            timeout=60,
        )
        clients = json.loads(as_alice("hyprctl clients -j"))
        machine.log(f"Hyprland clients: {clients}")
        v = [c for c in clients if "velocitty" in (c.get("class", "") + c.get("initialClass", "")).lower()]
        assert v, clients
        assert v[0].get("xwayland") is False, f"Velocitty should run native Wayland, got: {v[0]}"
        machine.sleep(2)
        machine.screenshot("hyprland_velocitty")

        # Omarchy's theme switcher retints the session (shell palette, GTK,
        # Hyprland borders) from the same colors.toml themes TulsiOS ships.
        as_alice("omarchy-theme-set nord")
        machine.succeed("grep -q 'accent' /home/alice/.local/state/omarchy/current/theme/colors.toml")
        machine.sleep(3)
        machine.screenshot("hyprland_nord")
  '';
}
