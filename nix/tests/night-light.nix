# ADR 0043: Ocimum's Night Light builds each display's gamma ramp from the night
# light's warmth and the display's brightness and gamma, in one place (the patched
# settings daemon), and the ramp changes what the monitor gets, not screenshots.
# On Wayland, csd-color pushes the ramp to Muffin via org.cinnamon.Muffin.DisplayConfig.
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
        pkgs.imagemagick
      ];
      virtualisation.memorySize = 2048;
      # QEMU's default bochs-drm has no KMS GAMMA_LUT; Linux vkms exposes a real
      # 256-entry KMS GAMMA_LUT CRTC alongside the VM's primary display.
      boot.kernelModules = [ "vkms" ];
    };

  testScript = ''
    import re
    import shlex
    import time

    bus = "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0"
    schema = "org.cinnamon.settings-daemon.plugins.color"
    applet = 'imports.ui.appletManager.getRunningInstancesForUuid("nightlight@cinnamon.org")'

    def as_alice(command):
        return "su - alice -c " + shlex.quote(f"{bus} {command}")

    def su(command):
        return machine.succeed(as_alice(command))

    def cinnamon(js):
        out = machine.succeed(as_alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval " + shlex.quote(js)))
        machine.log(f"Eval {js}: {out}")
        return out

    def slide(value):
        # What dragging the warmth slider does: set it, then emit its signal.
        cinnamon(
            f"{applet}[0].warmthSlider.setValue({value}); "
            f"{applet}[0].warmthSlider.emit('value-changed', {value});"
        )

    def display_info():
        # Query Muffin's DisplayConfig directly over D-Bus and pick the output whose
        # KMS CRTC exposes a hardware GAMMA_LUT (the vkms output in QEMU).
        raw = su(
            "gdbus call --session -d org.cinnamon.Muffin.DisplayConfig "
            "-o /org/cinnamon/Muffin/DisplayConfig "
            "-m org.cinnamon.Muffin.DisplayConfig.GetResources"
        )
        machine.log(f"GetResources: {raw}")
        serial_m = re.match(r"\(uint32 (\d+),", raw)
        assert serial_m, raw
        serial = int(serial_m.group(1))
        # Each output entry starts with: (uint32 out_id, int64 winsys_id, int32 crtc_id, [...], 'NAME', ...)
        matches = re.findall(r"\((?:uint32 )?\d+, (?:int64 )?\d+, (?:int32 )?(-?\d+), \[[^\]]*\], '([^']+)'", raw)
        assert matches, raw
        for crtc_s, name in matches:
            crtc = int(crtc_s)
            if crtc < 0:
                continue
            lut_raw = su(
                f"gdbus call --session -d org.cinnamon.Muffin.DisplayConfig "
                f"-o /org/cinnamon/Muffin/DisplayConfig "
                f"-m org.cinnamon.Muffin.DisplayConfig.GetCrtcGamma {serial} {crtc}"
            )
            if len(re.findall(r"\[(?:uint16 )?([0-9, ]+)\]", lut_raw)) >= 3:
                return serial, crtc, name
        raise AssertionError(f"No output with non-empty KMS GAMMA_LUT in {matches}")

    def gamma_lut(serial, crtc):
        raw = su(
            f"gdbus call --session -d org.cinnamon.Muffin.DisplayConfig "
            f"-o /org/cinnamon/Muffin/DisplayConfig "
            f"-m org.cinnamon.Muffin.DisplayConfig.GetCrtcGamma {serial} {crtc}"
        )
        # Parse the three uint16 arrays (red, green, blue)
        arrays = re.findall(r"\[(?:uint16 )?([0-9, ]+)\]", raw)
        assert len(arrays) >= 3, raw
        r, g, b = [[int(x.strip()) for x in arr.split(",") if x.strip()] for arr in arrays[:3]]
        assert len(r) == len(g) == len(b) and len(r) >= 2
        # Brightness is max red endpoint relative to 65535; warmth is red/blue ratio at endpoint
        max_r = r[-1] / 65535.0
        max_b = b[-1] / 65535.0
        return max_r, max_b

    def wait_ramp(serial, crtc, ok, what, timeout=60):
        deadline = time.time() + timeout
        while True:
            mr, mb = gamma_lut(serial, crtc)
            if ok(mr, mb):
                machine.log(f"{what}: max_r={mr:.3f}, max_b={mb:.3f}")
                return mr, mb
            assert time.time() < deadline, (what, mr, mb)
            time.sleep(2)

    def warm(mr, mb):
        # At 3000 K, blue is noticeably lower than red.
        return (mr - mb) > 0.08

    def wallpaper_shot(name):
        # Capture composed output through Cinnamon's Wayland screenshot D-Bus interface.
        su(
            f"gdbus call --session -d org.cinnamon.Screenshot "
            f"-o /org/cinnamon/Screenshot "
            f"-m org.cinnamon.Screenshot.ScreenshotArea 600 300 200 200 false /tmp/{name}.png false"
        )

    machine.wait_for_unit("multi-user.target")

    with subtest("the session starts with the Night Light applet on the panel"):
        machine.wait_until_succeeds("test -S /run/user/1000/wayland-0", timeout=180)
        machine.wait_until_succeeds(
            as_alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval Main.runState")
            + " | grep -q 'true,..2'"
        )
        machine.wait_until_succeeds(
            as_alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval "
                     + shlex.quote(f"{applet}.length"))
            + " | grep -q 'true,..1'"
        )
        machine.wait_until_succeeds("pgrep -u alice -f csd-color", timeout=60)

    serial, crtc, output = display_info()
    machine.log(f"output: {output} (serial={serial}, crtc={crtc})")

    with subtest("brightness, gamma and warmth go into the display's KMS ramp"):
        mr, mb = gamma_lut(serial, crtc)
        assert abs(mr - 1.0) < 0.02 and not warm(mr, mb), (mr, mb)
        # Let bg-wayland finish its initial fade-in and suppress screenshot flashspot.
        su("gsettings set org.cinnamon.screenshot use-flash false || true")
        machine.sleep(4)
        wallpaper_shot("before")
        su(f"gsettings set {schema} display-adjustments " + shlex.quote(f"{{'{output}': (0.7, 1.2)}}"))
        su(f"gsettings set {schema} night-light-schedule-mode always")
        su(f"gsettings set {schema} night-light-temperature 3000")
        su(f"gsettings set {schema} night-light-enabled true")
        wait_ramp(serial, crtc, lambda r, b: abs(r - 0.7) < 0.04 and warm(r, b), "warm and dimmed")
        machine.screenshot("monitor-warm")

    with subtest("screenshots keep their true colours"):
        wallpaper_shot("after")
        diff = machine.succeed("compare -metric AE /tmp/before.png /tmp/after.png null: 2>&1 || true").strip()
        machine.log(f"pixels that differ: {diff}")
        assert diff.split()[0] == "0", diff

    with subtest("pausing turns the warmth off for a while, then it comes back"):
        until = int(machine.succeed("date +%s").strip()) + 25
        su(f"gsettings set {schema} night-light-paused-until {until}")
        wait_ramp(serial, crtc, lambda r, b: abs(r - 0.7) < 0.04 and not warm(r, b), "paused", timeout=20)
        wait_ramp(serial, crtc, lambda r, b: warm(r, b), "pause over", timeout=60)

    with subtest("the applet's menu: switch, warmth, schedule, pause, this display's sliders"):
        assert "true" in cinnamon(f"{applet}[0].canAdjust && {applet}[0].canPause")
        cinnamon(f"imports.gi.GLib.idle_add(0, () => {{ {applet}[0].menu.open(false); return false; }})")
        machine.sleep(3)
        rows = cinnamon(f"{applet}[0].displaySection._getMenuItems().length")
        assert not rows.endswith("'0')"), rows
        machine.screenshot("applet-menu")
        cinnamon(f"imports.gi.GLib.idle_add(0, () => {{ {applet}[0].menu.close(false); return false; }})")

    with subtest("the warmth slider moves the KMS ramp"):
        # Cool end: no warmth left, brightness still applied.
        slide(0)
        wait_ramp(serial, crtc, lambda r, b: abs(r - 0.7) < 0.04 and not warm(r, b), "slider cool", timeout=40)
        # Warm end: blue drops again.
        slide(1)
        wait_ramp(serial, crtc, warm, "slider warm", timeout=40)

    with subtest("the warmth slider previews outside the night-light hours"):
        hour = time.localtime().tm_hour
        su(f"gsettings set {schema} night-light-schedule-mode manual")
        su(f"gsettings set {schema} night-light-schedule-from {float((hour + 2) % 24)}")
        su(f"gsettings set {schema} night-light-schedule-to {float((hour + 3) % 24)}")
        wait_ramp(serial, crtc, lambda r, b: not warm(r, b), "outside hours", timeout=40)
        slide(1)
        wait_ramp(serial, crtc, warm, "preview warm", timeout=15)
        wait_ramp(serial, crtc, lambda r, b: not warm(r, b), "preview over", timeout=30)

    with subtest("a temperature change previews too (the settings panel's slider)"):
        # The panel writes the key directly, with no applet to preview it.
        su(f"gsettings set {schema} night-light-temperature 6500")
        wait_ramp(serial, crtc, lambda r, b: not warm(r, b), "panel reset", timeout=40)
        su(f"gsettings set {schema} night-light-temperature 2500")
        wait_ramp(serial, crtc, warm, "panel warm", timeout=15)

    with subtest("off and reset: back to a plain ramp"):
        su(f"gsettings set {schema} night-light-enabled false")
        su(f"gsettings reset {schema} display-adjustments")
        wait_ramp(serial, crtc, lambda r, b: abs(r - 1.0) < 0.02 and not warm(r, b), "plain")
  '';
}
