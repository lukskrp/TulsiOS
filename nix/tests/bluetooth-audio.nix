# ADR 0050: Bluetooth and sound out of the box, with the installed machines' own
# defaults (tulsi.bluetoothSound, which nix/hosts/desktop turns on). Test VMs have no Bluetooth controller or sound
# card, so this checks the plumbing: bluetoothd runs with TulsiOS's settings,
# PipeWire (with WirePlumber and its PulseAudio server) runs in the session, the
# desktop's Bluetooth and volume tools are there, and on dwm the keyboard's volume
# keys change the volume.
{ self }:
let
  machine =
    session:
    { modulesPath, pkgs, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.desktop = {
        inherit session;
        autoLoginUser = "alice";
      };
      # What nix/hosts/desktop turns on for installed machines.
      tulsi.bluetoothSound.enable = true;
      # Its first-login window would cover the screen.
      services.starah.session.enable = false;
      # Bluetooth's kernel module, as a real controller's driver would load it:
      # bluetoothd starts only when /sys/class/bluetooth exists.
      boot.kernelModules = [ "bluetooth" ];
      environment.systemPackages = [
        pkgs.xdotool
        # pactl, a PulseAudio client, to check pipewire-pulse and make a null sink.
        pkgs.pulseaudio
      ];
      virtualisation.memorySize = 2048;
    };
in
{
  name = "bluetooth-audio";

  nodes = {
    dwm = machine "dwm";
    ocimum = machine "ocimum";
  };

  testScript = ''
    import shlex

    env = ("XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
           "DISPLAY=:0")

    def su(node, command):
        return node.succeed("su - alice -c " + shlex.quote(f"{env} {command}"))

    def x_alice(node, command):
        # With the session's X authority, from the window manager's environment.
        pid = node.succeed("pgrep -u alice -o -x dwm || pgrep -u alice -o -f bin/cinnamon").strip().split()[0]
        environ = node.succeed(f"tr '\\0' '\\n' < /proc/{pid}/environ")
        xauth = next((l.split("=", 1)[1] for l in environ.splitlines() if l.startswith("XAUTHORITY=")), "")
        return su(node, f"XAUTHORITY={xauth} {command}")

    def volume(node):
        out = su(node, "wpctl get-volume @DEFAULT_AUDIO_SINK@")
        node.log(f"volume: {out}")
        return float(out.split()[1])

    start_all()
    dwm.wait_until_succeeds("pgrep -u alice -x dwm", timeout=180)
    ocimum.wait_until_succeeds("pgrep -u alice -f cinnamon-session", timeout=180)

    for node in [dwm, ocimum]:
        with subtest(f"{node.name}: bluetoothd runs with TulsiOS's settings"):
            conf = node.succeed("cat /etc/bluetooth/main.conf")
            assert "Experimental=true" in conf.replace(" ", ""), conf
            assert "FastConnectable=true" in conf.replace(" ", ""), conf
            # udev starts bluetoothd when a controller appears; with none (a VM),
            # asking org.bluez on D-Bus starts it, as Blueman or bluetoothctl do.
            # (bluetoothctl is interactive and can hang without a terminal.)
            node.wait_until_succeeds(
                "busctl call org.bluez / org.freedesktop.DBus.ObjectManager GetManagedObjects",
                timeout=60,
            )
            node.wait_for_unit("bluetooth.service")

        with subtest(f"{node.name}: PipeWire, WirePlumber and PulseAudio clients in the session"):
            node.wait_until_succeeds("pgrep -u alice -x wireplumber", timeout=120)
            status = su(node, "wpctl status")
            assert "PipeWire" in status, status
            info = su(node, "pactl info")
            assert "PulseAudio (on PipeWire" in info, info

        with subtest(f"{node.name}: Blueman's applet runs"):
            node.wait_until_succeeds("pgrep -u alice -f blueman-applet", timeout=120)

    with subtest("dwm: the volume icon in the tray, pavucontrol as the mixer"):
        dwm.wait_until_succeeds(
            "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 systemctl --user is-active tulsi-volume-tray.service'",
            timeout=120,
        )
        # (Its process is the GTK wrapper's .pasystray-wrapped.)
        dwm.wait_until_succeeds("pgrep -u alice -f bin/.*pasystray", timeout=60)
        dwm.succeed("command -v pavucontrol")

    with subtest("dwm: the keyboard's volume and mute keys"):
        # A sink to turn up and down (no sound card in the VM).
        su(dwm, "pactl load-module module-null-sink sink_name=test_sink")
        su(dwm, "pactl set-default-sink test_sink")
        su(dwm, "wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.5")
        dwm.wait_until_succeeds(f"su - alice -c {shlex.quote(env + ' wpctl get-volume @DEFAULT_AUDIO_SINK@')} | grep -q 0.50")
        x_alice(dwm, "xdotool key XF86AudioRaiseVolume")
        dwm.wait_until_succeeds(f"su - alice -c {shlex.quote(env + ' wpctl get-volume @DEFAULT_AUDIO_SINK@')} | grep -q 0.55", timeout=10)
        x_alice(dwm, "xdotool key XF86AudioLowerVolume XF86AudioLowerVolume")
        dwm.wait_until_succeeds(f"su - alice -c {shlex.quote(env + ' wpctl get-volume @DEFAULT_AUDIO_SINK@')} | grep -q 0.45", timeout=10)
        x_alice(dwm, "xdotool key XF86AudioMute")
        dwm.wait_until_succeeds(f"su - alice -c {shlex.quote(env + ' wpctl get-volume @DEFAULT_AUDIO_SINK@')} | grep -q MUTED", timeout=10)
        # Never above 100%.
        su(dwm, "wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.98")
        x_alice(dwm, "xdotool key XF86AudioRaiseVolume")
        dwm.sleep(1)
        assert volume(dwm) <= 1.0
        dwm.screenshot("dwm_tray_sound_bluetooth")

    with subtest("ocimum: the panel's sound applet, with the null sink"):
        su(ocimum, "pactl load-module module-null-sink sink_name=test_sink")
        applet = 'imports.ui.appletManager.getRunningInstancesForUuid("sound@cinnamon.org")'

        def cinnamon(js):
            return su(ocimum, "gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval " + shlex.quote(js))

        ocimum.wait_until_succeeds(
            "su - alice -c " + shlex.quote(
                f"{env} gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval "
                + shlex.quote(applet + ".length")
            ) + " | grep -qF " + shlex.quote("(true, '1')"),
            timeout=120,
        )
        # Its menu, opened from Cinnamon's main loop (it grabs input), for the screenshot.
        cinnamon(f"imports.gi.GLib.idle_add(0, () => {{ {applet}[0].menu.open(false); return false; }})")
        ocimum.sleep(3)
        ocimum.screenshot("ocimum_panel_sound_bluetooth")
        cinnamon(f"imports.gi.GLib.idle_add(0, () => {{ {applet}[0].menu.close(false); return false; }})")
  '';
}
