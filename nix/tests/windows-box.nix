# Windows Box (ADR 0060): a person's Windows runs in rootless Podman from a
# systemd user unit, reachable only on 127.0.0.1, and its programs reach the menu
# and open through FreeRDP.
#
# No real Windows here (CI can't download it, and RemoteApp needs Windows): a
# stand-in image takes dockur's place (it records what it was given and answers
# RDP's first packet), and a stand-in xfreerdp records its arguments and, for the
# app lister, writes the apps.json Windows would.
{ self }:
{
  name = "windows-box";

  nodes.machine =
    { pkgs, modulesPath, ... }:
    let
      standIn = pkgs.dockerTools.buildImage {
        name = "tulsi-test/windows-stand-in";
        tag = "1";
        copyToRoot = pkgs.buildEnv {
          name = "root";
          paths = [ pkgs.python3Minimal ];
          pathsToLink = [ "/bin" ];
        };
        config.Cmd = [
          "/bin/python3"
          "-c"
          ''
            import os, signal, socket, sys
            signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
            env = {k: ("(set)" if k == "PASSWORD" else v) for k, v in os.environ.items()}
            open("/storage/seen-env", "w").write("\n".join(f"{k}={v}" for k, v in sorted(env.items())) + "\n")
            open("/storage/seen-oem", "w").write("\n".join(sorted(os.listdir("/oem"))) + "\n")
            open("/storage/seen-kvm", "w").write(str(os.path.exists("/dev/kvm")) + "\n")
            # What install.bat does at the end of a real installation.
            open("/shared/.tulsi-ready", "w").write("ready\r\n")
            print("Windows started successfully.", flush=True)
            s = socket.socket()
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", 3389))
            s.listen(5)
            while True:
                c, _ = s.accept()
                try:
                    c.recv(64)
                    c.sendall(b"\x03\x00\x00\x13" + bytes(15))
                finally:
                    c.close()
          ''
        ];
      };
      # xfreerdp's stand-in: logs the arguments it gets on stdin; for the app lister
      # (a hidden PowerShell), writes apps.json into the TulsiBox drive's folder.
      fakeFreerdp = pkgs.writeShellScript "xfreerdp" ''
        args=$(cat)
        printf '%s\n----\n' "$args" >> "$HOME/freerdp.log"
        case "$args" in
          *tulsi-apps.ps1*)
            out=$(printf '%s\n' "$args" | sed -n 's|^/drive:TulsiBox,||p')
            mkdir -p "$out"
            printf '{"apps": [{"id": "notepad-plus-plus", "name": "Notepad++", "program": "C:\\\\Program Files\\\\Notepad++\\\\notepad++.exe", "args": "", "icon": ""}]}' > "$out/apps.json"
            ;;
        esac
      '';
    in
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.windowsBox = {
        enable = true;
        image = standIn;
        imageName = "localhost/tulsi-test/windows-stand-in:1";
      };
      users.users.alice.linger = true;
      environment.variables.TULSI_WINDOWS_BOX_FREERDP = "${fakeFreerdp}";
      virtualisation.memorySize = 2048;
      virtualisation.diskSize = 4096;
    };

  testScript = ''
    import json
    import shlex

    def alice(command, check=True):
        env = "export XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus;"
        run = machine.succeed if check else machine.execute
        return run(f"su - alice -c '{env} {command}'")

    box = "/home/alice/.local/share/tulsi/windows-box"

    def settings(**values):
        text = json.dumps({"edition": "10", "ram_gb": 4, "cores": 2, "disk_gb": 64, **values})
        machine.succeed(f"mkdir -p {box} && echo {shlex.quote(text)} > {box}/settings.json"
                        " && chown -R alice: /home/alice/.local")

    machine.wait_for_unit("multi-user.target")
    machine.wait_for_unit("user@1000.service")
    # The test VM may have no nested virtualisation: a device node is enough for
    # the stand-in, which only checks that it was passed in.
    machine.succeed("test -e /dev/kvm || mknod -m 666 /dev/kvm c 10 232")

    with subtest("the system part: Podman, FreeRDP, the pinned image, the user units"):
        cfg = json.loads(machine.succeed("cat /etc/tulsi/windows-box.json"))
        assert cfg["image"]["name"] == "localhost/tulsi-test/windows-stand-in:1", cfg
        machine.succeed(f"test -e {cfg['image']['archive']}")
        machine.succeed("command -v podman && command -v tulsi-windows-box")
        machine.succeed(f"test -x {cfg['freerdp']}")
        machine.succeed("test -e /run/current-system/sw/share/applications/org.tulsi.WindowsBox.desktop")
        alice("systemctl --user cat tulsi-windows-box.service")
        alice("systemctl --user is-active tulsi-windows-box-idle.timer")
        # Rootless Podman needs subordinate ids; NixOS gives normal users a range.
        machine.succeed("grep -q '^alice:' /etc/subuid")

    with subtest("nothing starts before the person accepts the licence notice"):
        assert alice("tulsi-windows-box --status", check=False)[1].strip() == "new"
        settings()
        assert alice("tulsi-windows-box --status", check=False)[1].strip() == "new"
        alice("systemctl --user start tulsi-windows-box.service", check=False)
        machine.wait_until_succeeds(
            "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 systemctl --user is-failed tulsi-windows-box.service'",
            timeout=60)
        machine.succeed(f"test ! -e {box}/storage/seen-env")

    with subtest("after the notice: Windows (the stand-in) runs rootless, on 127.0.0.1 only"):
        settings(notice_accepted="2026-12-02")
        alice("systemctl --user reset-failed tulsi-windows-box.service")
        alice("systemctl --user start --no-block tulsi-windows-box.service")
        machine.wait_until_succeeds(
            "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 tulsi-windows-box --status' | grep -qx ready",
            timeout=300)
        seen = machine.succeed(f"cat {box}/storage/seen-env")
        for want in ["VERSION=10", "RAM_SIZE=4G", "CPU_CORES=2", "DISK_SIZE=64G", "USERNAME=tulsi", "PASSWORD=(set)"]:
            assert want in seen, (want, seen)
        assert machine.succeed(f"cat {box}/storage/seen-kvm").strip() == "True"
        oem = machine.succeed(f"cat {box}/storage/seen-oem")
        assert "install.bat" in oem and "tulsi-apps.ps1" in oem, oem
        # The password is in a 0600 env file, not on podman's command line.
        machine.succeed(f"stat -c %a {box}/container.env | grep -qx 600")
        machine.fail("ps -eo args | grep -v grep | grep -q 'PASSWORD='")
        # Rootless: alice's container, not root's.
        alice("podman ps --format {{.Names}} | grep -qx tulsi-windows-box")
        machine.fail("podman ps --format {{.Names}} | grep -q tulsi-windows-box")
        listening = machine.succeed("ss -Hltn")
        rdp_port = 40000 + (1000 % 10000) * 2
        assert f"127.0.0.1:{rdp_port}" in listening, listening
        assert f"0.0.0.0:{rdp_port}" not in listening and f"*:{rdp_port}" not in listening, listening

    with subtest("Windows' programs come to the menu"):
        alice("tulsi-windows-box --refresh-apps")
        desktop = alice("cat ~/.local/share/applications/tulsi-winbox-notepad-plus-plus.desktop")
        assert "Exec=tulsi-windows-box --run notepad-plus-plus" in desktop, desktop
        log = alice("cat ~/freerdp.log")
        assert "/app:program:C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" in log, log
        assert "/v:127.0.0.1:" in log, log

    with subtest("Windows sees only the chosen folders"):
        # The default: Documents, Downloads, Pictures, Desktop (those that exist),
        # plus Windows Box's own two folders; never the whole home folder.
        alice("mkdir -p ~/Downloads ~/Documents ~/.ssh")
        alice(": > ~/freerdp.log; tulsi-windows-box --run notepad-plus-plus")
        log = alice("cat ~/freerdp.log")
        assert "/drive:Downloads,/home/alice/Downloads" in log, log
        assert "/drive:Documents,/home/alice/Documents" in log, log
        assert "/drive:WindowsBox,/home/alice/Downloads/Windows Box" in log, log
        assert "+home-drive" not in log and "/drive:home," not in log, log
        assert "/app:program:C:\\Program Files\\Notepad++\\notepad++.exe,name:Notepad++" in log, log

    with subtest("a downloaded .exe runs in place; one from elsewhere is copied in"):
        alice("touch ~/Downloads/setup.exe && : > ~/freerdp.log")
        alice("tulsi-windows-box --open ~/Downloads/setup.exe")
        log = alice("cat ~/freerdp.log")
        assert "/app:program:\\\\tsclient\\Downloads\\setup.exe" in log, log
        # Outside the shared folders: copied into the inbox first.
        machine.succeed("touch /tmp/tool.msi && chmod 644 /tmp/tool.msi")
        alice(": > ~/freerdp.log; tulsi-windows-box --open /tmp/tool.msi")
        log = alice("cat ~/freerdp.log")
        assert "msiexec.exe" in log and "\\\\tsclient\\WindowsBox\\tool.msi" in log, log
        alice("test -e ~/Downloads/Windows\\ Box/tool.msi")

    with subtest("the whole home folder, when the person chooses it"):
        settings(notice_accepted="2026-12-02", installed=True, share_home=True)
        alice(": > ~/freerdp.log; tulsi-windows-box --open ~/Downloads/setup.exe")
        log = alice("cat ~/freerdp.log")
        assert "/drive:home,/home/alice" in log, log
        assert "/app:program:\\\\tsclient\\home\\Downloads\\setup.exe" in log, log

    with subtest("unused, it shuts down by itself"):
        settings(notice_accepted="2026-12-02", installed=True, idle_minutes=0)
        alice(f"touch -d @0 {box}/last-used")
        alice("tulsi-windows-box idle-check")
        for _ in range(60):
            _, out = machine.execute(
                "su - alice -c 'export XDG_RUNTIME_DIR=/run/user/1000; tulsi-windows-box --status 2>&1;"
                " systemctl --user is-active tulsi-windows-box.service'")
            machine.log(f"status: {out!r}")
            if out.splitlines()[:1] == ["stopped"]:
                break
            machine.sleep(3)
        else:
            raise AssertionError("Windows Box didn't report stopped")
        machine.wait_until_fails(
            "su - alice -c 'XDG_RUNTIME_DIR=/run/user/1000 podman ps --format {{.Names}}' | grep -q tulsi-windows-box",
            timeout=60)
  '';
}
