# ADR 0045: with Network Displays installed, the firewall and Wi-Fi are ready to
# cast the screen to a TV (Miracast and Chromecast), and the app's own window
# opens. Xournal++ is offered on the installer's Extra software page.
{ self }:
{ hostPkgs, ... }:
let
  # Miracast needs wpa_supplicant built with Wi-Fi Display (tulsipkgs sets
  # CONFIG_WIFI_DISPLAY). Checked on the build machine: NixOS test VMs force
  # Wi-Fi off (qemu-vm.nix), so there is no wpa_supplicant to look at in them.
  wifiDisplay = hostPkgs.runCommand "wpa-supplicant-wifi-display" { } ''
    grep -aq WFD_SUBELEM ${hostPkgs.wpa_supplicant}/sbin/wpa_supplicant
    touch $out
  '';
in
{
  name = "network-displays";

  nodes = {
    # Installed from the Software Center (state.json): the module switches on.
    withApp =
      { modulesPath, ... }:
      {
        imports = [
          self.nixosModules.default
          (modulesPath + "/../tests/common/x11.nix")
          (modulesPath + "/../tests/common/user-account.nix")
        ];
        test-support.displayManager.auto.user = "alice";
        tulsi.state = {
          enable = true;
          file = ./network-displays-state.json;
        };
        services.starah.session.enable = false;
        # As every TulsiOS desktop has it (this machine has no desktop).
        networking.networkmanager.enable = true;
        virtualisation.memorySize = 2048;
      };
    # Without it: the module stays off, the ports stay shut.
    without =
      { ... }:
      {
        imports = [ self.nixosModules.default ];
      };
  };

  testScript = ''
    from datetime import timedelta

    # Checked when the test was built: ${wifiDisplay}

    start_all()

    with subtest("with the app: firewall, NetworkManager and Avahi are ready"):
        withApp.wait_for_unit("multi-user.target")
        withApp.succeed("command -v gnome-network-displays")
        ports = withApp.succeed("{ iptables-save 2>/dev/null || true; nft list ruleset 2>/dev/null || true; }")
        assert "7236" in ports, ports
        # Chromecast's HTTP stream is pinned to 7237 (the overlay patch).
        assert "7237" in ports, ports
        withApp.succeed("systemctl is-active avahi-daemon.service")
        # Miracast needs wpa_supplicant under NetworkManager, not iwd.
        withApp.succeed("grep -q 'wifi.backend=wpa_supplicant' /etc/NetworkManager/NetworkManager.conf")
        withApp.succeed("systemctl is-active NetworkManager.service")
        # wpa_supplicant's Wi-Fi Display: see wifiDisplay above (no Wi-Fi in a test VM).

    with subtest("with the app: the window opens in dummy mode, with a screenshot"):
        withApp.wait_for_x()
        withApp.wait_until_succeeds("pgrep -u alice -o icewm", timeout=timedelta(minutes=5))
        wm = withApp.succeed("pgrep -u alice -o icewm").strip()
        session = dict(
            line.split("=", 1)
            for line in withApp.succeed(f"tr '\\0' '\\n' < /proc/{wm}/environ").splitlines()
            if "=" in line
        )
        env = " ".join(f"{k}={session[k]}" for k in ["DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS"] if k in session)
        # Dummy sink (upstream's test mode): a fake TV to connect to on localhost.
        withApp.succeed(f"su - alice -c '{env} NETWORK_DISPLAYS_DUMMY=1 gnome-network-displays >/tmp/nd.log 2>&1 &'")
        withApp.wait_until_succeeds(
            f"su - alice -c '{env} xwininfo -root -tree 2>/dev/null' | grep -qi 'network displays'",
            timeout=timedelta(seconds=120),
        )
        withApp.sleep(3)
        withApp.screenshot("network-displays")
        withApp.succeed("pgrep -u alice -f gnome-network-displays")
        withApp.fail("grep -Eq 'CRITICAL|Segmentation' /tmp/nd.log")

    with subtest("without the app: the ports stay shut"):
        without.wait_for_unit("multi-user.target")
        without.fail("command -v gnome-network-displays")
        ports = without.succeed("{ iptables-save 2>/dev/null || true; nft list ruleset 2>/dev/null || true; }")
        assert "7236" not in ports, ports
        assert "7237" not in ports, ports
  '';
}
