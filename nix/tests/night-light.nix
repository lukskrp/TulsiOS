# ADR 0043: Ocimum's Night Light builds each display's gamma ramp from the night
# light's warmth and the display's brightness and gamma, in one place (the patched
# settings daemon), and the ramp changes what the monitor gets, not screenshots.
# The applet runs on the default panel; its menu is in a screenshot.
{ self }:
{
  name = "night-light";

  nodes.machine =
    { pkgs, modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      ocimum.desktop.enable = true;
      ocimum.desktop.autoLoginUser = "alice";
      # Its first-login window would cover the screen.
      services.starah.session.enable = false;
      environment.systemPackages = [
        pkgs.xrandr
        pkgs.imagemagick
      ];
      virtualisation.memorySize = 2048;
    };

  testScript = ''
    import re
    import shlex
    import time

    bus = "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus DISPLAY=:0"
    schema = "org.cinnamon.settings-daemon.plugins.color"
    applet = 'imports.ui.appletManager.getRunningInstancesForUuid("nightlight@cinnamon.org")'

    def as_alice(command):
        return "su - alice -c " + shlex.quote(f"{bus} {command}")

    def su(command):
        return machine.succeed(as_alice(command))

    def x_alice(command):
        # With the session's X authority, read from Cinnamon's environment.
        pid = machine.succeed("pgrep -u alice -o -x cinnamon || pgrep -u alice -o -f bin/cinnamon").strip().split()[0]
        env = dict(
            line.split("=", 1)
            for line in machine.succeed(f"tr '\\0' '\\n' < /proc/{pid}/environ").splitlines()
            if "=" in line
        )
        xauth = env.get("XAUTHORITY", "")
        return as_alice(f"XAUTHORITY={xauth} {command}")

    def cinnamon(js):
        out = machine.succeed(as_alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval " + shlex.quote(js)))
        machine.log(f"Eval {js}: {out}")
        return out

    def ramp(output):
        # What X sends to the monitor for this output: (brightness, (r, g, b) gamma).
        verbose = machine.succeed(x_alice("xrandr --verbose"))
        found = re.search(r"^" + re.escape(output) + r" .*?(?=^\S|\Z)", verbose, re.S | re.M)
        block = found.group(0) if found else verbose
        gamma = re.search(r"Gamma:\s*([\d.]+):([\d.]+):([\d.]+)", block)
        brightness = re.search(r"Brightness:\s*([\d.]+)", block)
        assert gamma and brightness, block
        return float(brightness.group(1)), tuple(float(x) for x in gamma.groups())

    def wait_ramp(output, ok, what, timeout=60):
        deadline = time.time() + timeout
        while True:
            brightness, gamma = ramp(output)
            if ok(brightness, gamma):
                machine.log(f"{what}: brightness {brightness}, gamma {gamma}")
                return brightness, gamma
            assert time.time() < deadline, (what, brightness, gamma)
            time.sleep(2)

    def warm(gamma):
        # Blue clearly lower than red (6500 K rounds to within about 0.01).
        return gamma[2] - gamma[0] > 0.05

    def wallpaper_shot(name):
        # An X screenshot of a piece of the wallpaper (what screenshot tools see).
        machine.succeed(x_alice(f"import -window root -crop 200x200+600+300 /tmp/{name}.png"))

    machine.wait_for_unit("multi-user.target")

    with subtest("the session starts with the Night Light applet on the panel"):
        machine.wait_for_x()
        machine.wait_until_succeeds(
            as_alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval Main.runState")
            + " | grep -q 'true,..2'"
        )
        machine.wait_until_succeeds(
            as_alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval "
                     + shlex.quote(applet + ".length"))
            + " | grep -qF " + shlex.quote("(true, '1')"),
            timeout=60,
        )
        # It must not hold up the desktop (a synchronous display query once took 50 s).
        loaded = machine.succeed("journalctl -b --no-pager | grep -o 'Loaded applet nightlight@cinnamon.org in [0-9]* ms' | tail -1")
        assert int(loaded.split()[-2]) < 5000, loaded
        keys = su(f"gsettings list-keys {schema}").split()
        assert "display-adjustments" in keys and "night-light-paused-until" in keys, keys

    output = machine.succeed(x_alice("xrandr --query") + " | awk '/ connected/{print $1; exit}'").strip()
    machine.log(f"output: {output}")

    with subtest("brightness, gamma and warmth go into the display's ramp"):
        brightness, gamma = ramp(output)
        assert abs(brightness - 1.0) < 0.02 and not warm(gamma), (brightness, gamma)
        wallpaper_shot("before")
        su(f"gsettings set {schema} display-adjustments " + shlex.quote(f"{{'{output}': (0.7, 1.2)}}"))
        su(f"gsettings set {schema} night-light-schedule-mode always")
        su(f"gsettings set {schema} night-light-temperature 3000")
        su(f"gsettings set {schema} night-light-enabled true")
        wait_ramp(output, lambda b, g: abs(b - 0.7) < 0.03 and warm(g), "warm and dimmed")
        machine.screenshot("monitor-warm")

    with subtest("screenshots keep their true colours"):
        wallpaper_shot("after")
        diff = machine.succeed("compare -metric AE /tmp/before.png /tmp/after.png null: 2>&1 || true").strip()
        machine.log(f"pixels that differ: {diff}")
        assert diff.split()[0] == "0", diff

    with subtest("pausing turns the warmth off for a while, then it comes back"):
        until = int(machine.succeed("date +%s").strip()) + 25
        su(f"gsettings set {schema} night-light-paused-until {until}")
        # Paused: no warmth, the brightness stays.
        wait_ramp(output, lambda b, g: abs(b - 0.7) < 0.03 and not warm(g), "paused", timeout=20)
        wait_ramp(output, lambda b, g: warm(g), "pause over", timeout=60)

    with subtest("the applet's menu: switch, warmth, schedule, pause, this display's sliders"):
        assert "true" in cinnamon(f"{applet}[0].canAdjust && {applet}[0].canPause")
        # Opened from Cinnamon's main loop, not inside the D-Bus call (the menu grabs input).
        cinnamon(f"imports.gi.GLib.idle_add(0, () => {{ {applet}[0].menu.open(false); return false; }})")
        machine.sleep(3)
        rows = cinnamon(f"{applet}[0].displaySection._getMenuItems().length")
        assert not rows.endswith("'0')"), rows
        machine.screenshot("applet-menu")
        cinnamon(f"imports.gi.GLib.idle_add(0, () => {{ {applet}[0].menu.close(false); return false; }})")

    with subtest("off and reset: back to a plain ramp"):
        su(f"gsettings set {schema} night-light-enabled false")
        su(f"gsettings reset {schema} display-adjustments")
        wait_ramp(output, lambda b, g: abs(b - 1.0) < 0.02 and not warm(g), "plain")
  '';
}
