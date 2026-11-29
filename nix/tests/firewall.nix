# ADR 0048: the firewall is firewalld with Home and Public profiles. On a home
# network, what TulsiOS's features need and the person's own rules are reachable;
# on a public one, nothing is. `tulsi-firewall profile` marks a network public
# through NetworkManager. The Firewall app and firewall-config start (screenshots).
{ self }:
{
  name = "firewall";

  nodes.machine =
    { pkgs, modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      ocimum.desktop.enable = true;
      ocimum.desktop.autoLoginUser = "alice";
      services.starah.session.enable = false;
      # The person's own rules, as the Firewall app writes them.
      tulsi.firewall.allowed = [
        {
          name = "Web server";
          port = 8080;
        }
        {
          name = "SSH";
          service = "ssh";
          profiles = [ "public" ];
        }
      ];
      environment.systemPackages = [
        pkgs.python3
        pkgs.xorg.xwininfo
      ];
      virtualisation.memorySize = 2048;
    };

  nodes.client =
    { pkgs, ... }:
    {
      environment.systemPackages = [ pkgs.curl ];
    };

  testScript = ''
    import shlex

    bus = "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus DISPLAY=:0"

    def as_alice(command):
        return "su - alice -c " + shlex.quote(f"{bus} {command}")

    def x_alice(command):
        pid = machine.succeed("pgrep -u alice -o -x cinnamon || pgrep -u alice -o -f bin/cinnamon").strip().split()[0]
        env = dict(
            line.split("=", 1)
            for line in machine.succeed(f"tr '\\0' '\\n' < /proc/{pid}/environ").splitlines()
            if "=" in line
        )
        xauth = env.get("XAUTHORITY", "")
        return as_alice(f"XAUTHORITY={xauth} {command}")

    def spawn(argv):
        js = "imports.misc.util.spawn(" + repr(argv).replace("'", '"') + ")"
        machine.succeed(as_alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval " + shlex.quote(js)))

    start_all()
    machine.wait_for_unit("firewalld.service")
    client.wait_for_unit("multi-user.target")

    def connection_of(device):
        out = machine.succeed("nmcli -t -f NAME,DEVICE connection show --active")
        for line in out.splitlines():
            name, _, dev = line.rpartition(":")
            if dev == device:
                return name.replace("\\:", ":")
        raise AssertionError(f"no active NetworkManager connection on {device}: {out}")

    def reachable():
        return client.execute("curl -sf --max-time 5 http://machine:8080/ >/dev/null")[0] == 0

    with subtest("firewalld: unknown networks are public, TulsiOS's ports and the person's rules"):
        assert machine.succeed("firewall-cmd --state").strip() == "running"
        assert machine.succeed("firewall-cmd --get-default-zone").strip() == "public"
        home = machine.succeed("firewall-cmd --zone=home --list-ports").split()
        public = machine.succeed("firewall-cmd --zone=public --list-ports").split()
        assert "53317/tcp" in home, home  # LocalSend
        assert "8080/tcp" in home, home  # the person's rule, home only
        assert "8080/tcp" not in public and "53317/tcp" not in public, public
        assert "ssh" in machine.succeed("firewall-cmd --zone=public --list-services").split()
        assert "7236/tcp" in machine.succeed("firewall-cmd --zone=P2P-WiFi-Display --list-ports").split()

    with subtest("not chosen: public; marked home: reachable; marked public: not"):
        machine.succeed("cd /tmp && (python3 -m http.server 8080 >/tmp/http.log 2>&1 &)")
        machine.wait_for_open_port(8080)
        eth1 = connection_of("eth1")
        status = machine.succeed("tulsi-firewall status")
        machine.log(status)
        assert "Firewall: on" in status and "53317/tcp: LocalSend" in status, status
        assert f"{eth1} (eth1): not chosen yet (public)" in status, status
        assert not reachable(), "reachable on a network nobody has classified"
        machine.succeed(f"tulsi-firewall profile {shlex.quote(eth1)} home")
        machine.wait_until_succeeds("firewall-cmd --get-zone-of-interface=eth1 | grep -qx home", timeout=30)
        client.wait_until_succeeds("curl -sf --max-time 5 http://machine:8080/ >/dev/null", timeout=30)
        machine.succeed(f"tulsi-firewall profile {shlex.quote(eth1)} public")
        machine.wait_until_succeeds("firewall-cmd --get-zone-of-interface=eth1 | grep -qx public", timeout=30)
        assert not reachable(), "reachable on a public network"
        assert f"{eth1} (eth1): public" in machine.succeed("tulsi-firewall status")

    with subtest("at login, the prompt asks about a network nobody has classified"):
        machine.wait_for_x()
        machine.wait_until_succeeds(
            as_alice("gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval Main.runState")
            + " | grep -q 'true,..2'"
        )
        # eth0's connection is still unclassified: the watcher (xdg autostart) asks.
        machine.succeed("test -e /run/current-system/sw/etc/xdg/autostart/tulsi-firewall-prompt.desktop")
        machine.wait_until_succeeds("pgrep -u alice -f 'firewall-app.* --watch-networks'", timeout=60)
        try:
            machine.wait_until_succeeds(x_alice("xwininfo -root -tree") + " | grep -qF '\"Firewall\"'", timeout=60)
        except Exception:
            # What the watcher sees, from inside alice's session.
            spawn(["sh", "-c", "{ firewall-cmd --state; tulsi-firewall status; cat ~/.local/state/tulsi/firewall-asked; } > /tmp/watcher-view 2>&1"])
            machine.sleep(5)
            machine.log(machine.execute("cat /tmp/watcher-view; pgrep -af watch-networks")[1])
            raise
        machine.sleep(3)
        machine.screenshot("network-prompt")
        # The person at the computer can read what is open without a password.
        spawn(["sh", "-c", "firewall-cmd --zone=home --list-ports > /tmp/alice-ports 2>&1"])
        machine.wait_until_succeeds("grep -q 53317/tcp /tmp/alice-ports", timeout=30)

    with subtest("the Firewall app and firewall-config start"):
        machine.succeed("test -e /run/current-system/sw/share/applications/org.tulsi.Firewall.desktop")
        machine.succeed("test -e /run/current-system/sw/share/applications/firewall-config.desktop")
        before = int(machine.succeed(x_alice("xwininfo -root -tree") + " | grep -cF '\"Firewall\"' || true").strip() or 0)
        spawn(["tulsi-firewall-app"])
        machine.wait_until_succeeds(
            x_alice("xwininfo -root -tree") + f" | grep -cF '\"Firewall\"' | awk '{{exit !($1 > {before})}}'",
            timeout=120,
        )
        machine.sleep(3)
        machine.screenshot("firewall-app")
        spawn(["firewall-config"])
        machine.wait_until_succeeds(x_alice("xwininfo -root -tree") + " | grep -q 'Firewall Configuration'", timeout=120)
        machine.sleep(3)
        machine.screenshot("firewall-config")
  '';
}
