# ADR 0042: applets downloaded from Cinnamon Spices run on Ocimum as on Mint.
# Four popular ones, as System Settings â†’ Applets â†’ Download installs them (into
# ~/.local/share/cinnamon/applets), from the spices repository at a fixed commit:
# - System Monitor (sysmonitor@orcus): the GTop typelib;
# - Graphical hardware monitor (hwmonitor@sylfurd): GUdev and GTop;
# - Weather (weather@mockturtl), the most popular applet;
# - Places Center (placesCenter@scollins): its #!/usr/bin/python3 GTK search window.
# A screenshot of the panel lands in the test's output.
{ self }:
let
  applets = [
    "sysmonitor@orcus"
    "hwmonitor@sylfurd"
    "weather@mockturtl"
    "placesCenter@scollins"
  ];
in
{
  name = "ocimum-spices";

  nodes.machine =
    { pkgs, modulesPath, ... }:
    let
      spices = pkgs.fetchFromGitHub {
        owner = "linuxmint";
        repo = "cinnamon-spices-applets";
        rev = "27e131c4ea94815b80bced2fae4b11b2e0b68275";
        sparseCheckout = applets;
        hash = "sha256-BKWSFQ/iACjzy2aXqI9IzjZE5q6XQhb41R+VSi9Uf3k=";
      };
    in
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      ocimum.desktop.enable = true;
      ocimum.desktop.autoLoginUser = "alice";
      # Its first-login window would cover the panel.
      services.starah.session.enable = false;
      # For the "Ask the Assistant" button on a spice that doesn't load.
      ocimum.assistant.enable = true;
      tulsi.daemon.enable = true;
      environment.etc."spices".source = spices;
      # What spices' scripts import, run as they are run from a terminal.
      environment.etc."spice-imports.py".text = ''
        import sys
        # As spices' settings windows do (SettingsWidgets imports through `bin.`).
        sys.path.append("/usr/share/cinnamon/cinnamon-settings")
        sys.path.append("/usr/share/cinnamon/cinnamon-settings/bin")
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("XApp", "1.0")
        gi.require_version("GSound", "1.0")
        from gi.repository import Gtk, XApp, GSound
        import setproctitle, requests, dbus, PIL
        import SettingsWidgets, JsonSettingsWidgets  # Cinnamon's own settings modules
        print("ok")
      '';
      # A spice that can't run here, like one needing a library from apt.
      environment.etc."broken-spice/metadata.json".text = builtins.toJSON {
        uuid = "needs-apt@tulsi";
        name = "Needs apt";
        description = "Shows something, with a library only apt installs.";
      };
      environment.etc."broken-spice/applet.js".text = ''
        const Missing = imports.gi.OnlyFromApt;
        function main(metadata, orientation, panelHeight, instanceId) { return null; }
      '';
      environment.systemPackages = [ pkgs.xorg.xwininfo ];
      virtualisation.memorySize = 2048;
    };

  testScript = ''
    import shlex

    applets = ${builtins.toJSON applets}
    bus = "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus DISPLAY=:0"

    def as_alice(command):
        return "su - alice -c " + shlex.quote(f"{bus} {command}")

    def su(command):
        return machine.succeed(as_alice(command))

    def eval_cmd(js):
        # org.Cinnamon.Eval answers (success, the result as JSON).
        return as_alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval " + shlex.quote(js))

    def x_alice(command):
        # alice's command with her session's X authority, read from Cinnamon's environment.
        pid = machine.succeed("pgrep -u alice -o -x cinnamon || pgrep -u alice -o -f bin/cinnamon").strip().split()[0]
        env = dict(
            line.split("=", 1)
            for line in machine.succeed(f"tr '\\0' '\\n' < /proc/{pid}/environ").splitlines()
            if "=" in line
        )
        xauth = env.get("XAUTHORITY", "")
        return as_alice(f"XAUTHORITY={xauth} {command}")

    def cinnamon(js):
        out = machine.succeed(eval_cmd(js))
        machine.log(f"Eval {js}: {out}")
        return out

    machine.wait_for_unit("multi-user.target")

    with subtest("Mint's paths and tools are there"):
        machine.succeed("test -x /usr/bin/python3")
        machine.succeed("test -d /usr/share/cinnamon/cinnamon-settings/bin")
        machine.succeed("test -d /usr/share/cinnamon/applets/menu@cinnamon.org")
        # A spice's script outside Cinnamon (a terminal): GTK 3, XApp, Cinnamon's settings modules.
        # (Cinnamon's settings modules print a little on import; "ok" comes last.)
        for python in ["/usr/bin/python3", "/usr/bin/env python3"]:
            out = su(f"{python} /etc/spice-imports.py")
            assert out.strip().splitlines()[-1] == "ok", (python, out)
        for tool in ["notify-send", "xclip", "play", "playerctl", "sensors", "xdotool"]:
            su(f"command -v {tool}")

    with subtest("the Cinnamon session starts"):
        machine.wait_for_x()
        machine.wait_until_succeeds(eval_cmd("Main.runState") + " | grep -q 'true,..2'")

    with subtest("Cinnamon can load the typelibs spices import"):
        for lib in ["GTop", "GUdev", "Geoclue", "GeocodeGlib"]:
            out = cinnamon(f"typeof imports.gi.{lib}")
            assert out.startswith("(true,") and '"object"' in out, (lib, out)

    with subtest("downloaded applets load on the panel"):
        su("mkdir -p .local/share/cinnamon/applets")
        for uuid in applets:
            su(f"cp -r /etc/spices/{uuid}/files/{uuid} .local/share/cinnamon/applets/")
        su("chmod -R u+w .local/share/cinnamon/applets")
        current = su("gsettings get org.cinnamon enabled-applets").strip()
        entries = [e.strip().strip("'") for e in current.strip("[]").split(",") if e.strip()]
        entries += [f"panel1:center:{i}:{uuid}" for i, uuid in enumerate(applets)]
        value = "[" + ", ".join(f"'{e}'" for e in entries) + "]"
        su("gsettings set org.cinnamon enabled-applets " + shlex.quote(value))
        for uuid in applets:
            js = f'imports.ui.appletManager.getRunningInstancesForUuid("{uuid}").length'
            machine.wait_until_succeeds(eval_cmd(js) + " | grep -qF " + shlex.quote("(true, '1')"), timeout=60)
        machine.sleep(5)
        machine.screenshot("panel")

    with subtest("Places Center's Python search window opens, started the applet's way"):
        path = "/home/alice/.local/share/cinnamon/applets/placesCenter@scollins/search.py"
        cinnamon(f'imports.misc.util.spawnCommandLine("{path} /home/alice")')
        machine.wait_until_succeeds("pgrep -u alice -f placesCenter@scollins/search.py", timeout=60)
        machine.sleep(5)
        # Still running: it opened its window instead of failing on an import.
        machine.succeed("pgrep -u alice -f placesCenter@scollins/search.py")
        machine.screenshot("places-search")
        machine.succeed("pkill -u alice -f placesCenter@scollins/search.py")

    with subtest("a spice that can't run here: the Applets page says why and offers an agent"):
        su("cp -r /etc/broken-spice .local/share/cinnamon/applets/needs-apt@tulsi && chmod -R u+w .local/share/cinnamon/applets")
        current = su("gsettings get org.cinnamon enabled-applets").strip()
        value = current.rstrip("]") + ", 'panel1:center:9:needs-apt@tulsi']"
        su("gsettings set org.cinnamon enabled-applets " + shlex.quote(value))
        machine.sleep(5)
        js = 'imports.ui.appletManager.getRunningInstancesForUuid("needs-apt@tulsi").length'
        assert "(true, '0')" in cinnamon(js)
        # What System Settings asks Cinnamon: the broken one isn't running, the others are.
        running = su("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.GetRunningXletUUIDs applet")
        machine.log(running)
        assert "needs-apt@tulsi" not in running, running
        assert "sysmonitor@orcus" in running, running
        # Started by Cinnamon, as from the menu: the session's X authority comes with it.
        cinnamon('imports.misc.util.spawn(["sh", "-c", "cinnamon-settings applets >/tmp/cs.log 2>&1"])')
        # "Applets", or "System Settings > Applets".
        try:
            machine.wait_until_succeeds(x_alice("xwininfo -root -tree") + " | grep -q 'Applets\"'", timeout=120)
        except Exception:
            machine.log(machine.execute("cat /tmp/cs.log; pgrep -af cinnamon-settings")[1])
            raise
        machine.sleep(5)
        machine.screenshot("applets-note")
        machine.fail("grep -q Traceback /tmp/cs.log")

    with subtest("ocimum-assistant --ask opens the Assistant with the question"):
        cinnamon('imports.misc.util.spawn(["ocimum-assistant", "--ask", "Why does my applet Needs apt not load?"])')
        try:
            machine.wait_until_succeeds(x_alice("xwininfo -root -tree") + " | grep -qF '\"Assistant\"'", timeout=120)
        except Exception:
            machine.log(machine.execute("journalctl -b --no-pager | grep -i -A5 assistant | tail -40")[1])
            raise
        machine.sleep(3)
        machine.screenshot("assistant-ask")
  '';
}
