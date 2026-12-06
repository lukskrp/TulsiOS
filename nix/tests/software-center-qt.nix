# SonicDE's Qt Software Center (ADR 0066), in a real SonicDE session against a real
# tulsid (fake rebuild): the main window (milestone 1), AI Agents, Express, My Home
# System, Try and Approve (2), and the install wizard (3), by the same window titles,
# keys and org.gtk.Actions as checks.software-center and checks.adopt; and it is Qt:
# Sonic's Kirigami in the process, no GTK, and no GTK Software Center installed.
# Screenshots land in the output.
{ self }:
let
  # A program built for another distribution: the standard loader path, no RUNPATH
  # (as checks.adopt).
  foreignize =
    pkgs: program: name:
    pkgs.runCommand name { nativeBuildInputs = [ pkgs.patchelf ]; } ''
      cp ${program} $out
      chmod u+w $out
      patchelf --set-interpreter /lib64/ld-linux-x86-64.so.2 --remove-rpath $out
    '';
  # A .deb with a menu entry that points into /usr (as checks.adopt's wizard subtest).
  greeterDeb =
    pkgs:
    pkgs.runCommand "greeter_1.0_amd64.deb" { nativeBuildInputs = [ pkgs.dpkg ]; } ''
      mkdir -p pkg/DEBIAN pkg/usr/bin pkg/usr/share/applications
      printf '%s\n' 'Package: greeter' 'Version: 1.0' 'Architecture: amd64' \
        'Maintainer: Test <test@example.org>' 'Description: Greets people' > pkg/DEBIAN/control
      cp ${foreignize pkgs "${pkgs.hello}/bin/hello" "greeter"} pkg/usr/bin/greeter
      chmod 755 pkg/usr/bin/greeter
      printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=Greeter' 'Exec=/usr/bin/greeter' \
        > pkg/usr/share/applications/greeter.desktop
      dpkg-deb --root-owner-group -b pkg $out
    '';
in
{
  name = "software-center-qt";

  # The SonicDE module overlays kdePackages with Sonic's (as checks.sonic-desktop).
  node.pkgsReadOnly = false;

  nodes.machine =
    { pkgs, modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      users.users.alice.extraGroups = [ "wheel" ];
      tulsi.desktop = {
        session = "sonic";
        autoLoginUser = "alice";
      };
      # Starah's first-login window would cover the desktop; it has its own test.
      services.starah.session.enable = false;
      virtualisation.memorySize = 4096;
      virtualisation.diskSize = 8192;

      # SonicDE alone: the Qt Software Center is the default (ADR 0066), with
      # tulsi-adopt (tulsi.adopt is on with the Software Center on SonicDE).
      ocimum.softwareCenter.enable = true;
      tulsi.state = {
        enable = true;
        file = ./state-test.json;
      };
      tulsi.daemon = {
        enable = true;
        wheelNoPassword = true;
        packageIndex = ./index-test.json;
        rebuildCommand = [
          "${pkgs.writeShellScript "fake-rebuild" ''
            echo "building the system configuration..."
            sleep 2
            echo "activating the configuration..."
          ''}"
        ];
      };

      # Try (ADR 0057) without a network: a stand-in `nix build` that "fetches" sl,
      # which is in the store but not installed (as checks.software-center).
      # The wizard's recipe builds the .deb offline (as checks.adopt).
      system.extraDependencies = with pkgs; [
        sl
        stdenvNoCC
        stdenv
        autoPatchelfHook
        makeWrapper
        copyDesktopItems
        desktop-file-utils
        dpkg
        libarchive
        zlib
      ];
      nix.settings.substituters = pkgs.lib.mkForce [ ];
      environment.etc."adopt-test/greeter_1.0_amd64.deb".source = greeterDeb pkgs;
      environment.etc."adopt-test/foreign-hello".source = foreignize pkgs "${pkgs.hello}/bin/hello" "foreign-hello";
      environment.etc."try-test/nix".source = pkgs.writeShellScript "fake-nix" ''
        echo "copying path '${pkgs.sl}' from 'https://cache.nixos.org'..." >&2
        echo ${pkgs.sl}
      '';
      environment.etc."approve-test/request.json".text = builtins.toJSON {
        title = "An AI agent wants to change this system";
        reason = "The person asked for a media player";
        requester = "claude (through Starah)";
        changes = [ "+ package vlc" ];
        diff = "+  \"vlc\"";
      };
      environment.systemPackages = [
        pkgs.git
        pkgs.jq
        pkgs.xdotool
        pkgs.xwininfo
        (pkgs.writeShellScriptBin "sc-action" ''
          # sc-action ACTION [ARG]: an org.gtk.Actions action, as the wizard and tools call them
          if [ $# -ge 2 ]; then param="[<'$2'>]"; else param="[]"; fi
          exec ${pkgs.glib.bin}/bin/gdbus call --session --dest org.tulsi.SoftwareCenter \
            --object-path /org/tulsi/SoftwareCenter \
            --method org.gtk.Actions.Activate "$1" "$param" "{}"
        '')
      ];
    };

  testScript =
    { nodes, ... }:
    let
      sonicKirigami = nodes.machine.sonic.desktop.packages.kirigami.unwrapped;
    in
    ''
      from datetime import timedelta

      machine.wait_for_unit("multi-user.target")
      machine.wait_for_x()
      machine.wait_until_succeeds("pgrep -u alice -f bin/sonicshell", timeout=timedelta(minutes=4))
      machine.wait_for_unit("tulsid.service")

      # Programs start in the session's environment (display, X authority, D-Bus,
      # Sonic's platform theme), as the panel starts them.
      machine.succeed(
          "cat > /tmp/in-session <<'EOF'\n"
          "#!/bin/sh\n"
          "eval \"$(tr '\\0' '\\n' < /proc/$(pgrep -u alice -of bin/sonicshell)/environ | sed -n 's/^\\([A-Z_][A-Z0-9_]*\\)=\\(.*\\)$/export \\1='\"'\"'\\2'\"'\"'/p')\"\n"
          "exec \"$@\"\n"
          "EOF\n"
          "chmod 755 /tmp/in-session"
      )

      def alice(cmd):
          return f"su - alice -c '/tmp/in-session {cmd}'"

      def wait_window(title, seconds=120):
          # Shown windows only: a dialog closed earlier stays in the tree, unmapped.
          machine.wait_until_succeeds(
              alice(f"xdotool search --onlyvisible --name \"^{title}$\""),
              timeout=timedelta(seconds=seconds),
          )

      def wait_gone(title, seconds=30):
          machine.wait_until_fails(
              alice(f"xdotool search --onlyvisible --name \"^{title}$\""),
              timeout=timedelta(seconds=seconds),
          )

      def focus(title):
          # The dialog has the focus already on sonic-win; make sure before a key.
          machine.succeed(alice(f"xdotool search --name \"^{title}$\" windowactivate --sync") + " || true")

      def sc_pid():
          return machine.succeed("pgrep -u alice -o -f 'ocimum-software-center' ").strip()

      with subtest("the app opens: a window titled Software Center"):
          machine.succeed(alice("env PYTHONFAULTHANDLER=1 ocimum-software-center >/tmp/sc.log 2>&1 &"))
          try:
              wait_window("Software Center")
          except BaseException:
              # What is there instead, and where the app is (every thread's Python stack).
              print(machine.execute(alice("xwininfo -root -tree") + " | grep -v '(has no name)' | head -60")[1])
              machine.screenshot("qt-00-no-window")
              machine.execute("pkill -ABRT -u alice -f ocimum-software-center; sleep 2")
              raise
          finally:
              print(machine.execute("cat /tmp/sc.log; pgrep -a -u alice -f software-center")[1])
          # Software OpenGL in the VM: the first paint takes a while.
          machine.sleep(8)
          machine.screenshot("qt-01-featured")

      with subtest("it is Qt with Sonic's Kirigami, and no GTK"):
          pid = sc_pid()
          maps = machine.succeed(f"cat /proc/{pid}/maps")
          assert "libgtk-3" not in maps, "GTK in the Qt Software Center"
          assert "libQt6Core" in maps and "libQt6Quick" in maps
          assert "${sonicKirigami}" in maps, "not Sonic's Kirigami"
          assert "qtwebengine" not in maps.lower()

      with subtest("--page hands over to the running app, which stays the only one"):
          machine.succeed(alice("timeout 20 ocimum-software-center --page cat-internet"))
          machine.sleep(5)
          machine.screenshot("qt-02-category")
          assert machine.succeed("pgrep -u alice -c -f 'ocimum-software-center'").strip() == "1"
          machine.succeed(alice("sc-action show-page all"))
          machine.sleep(8)
          machine.screenshot("qt-02-all-software")

      with subtest("search finds packages from the index"):
          machine.succeed(alice("sc-action search cow"))
          machine.sleep(3)
          machine.screenshot("qt-03-search")

      with subtest("installing goes through Confirm Changes and tulsid"):
          machine.succeed(alice("sc-action install cowsay"))
          wait_window("Confirm Changes")
          machine.sleep(1)
          machine.screenshot("qt-04-confirm")
          focus("Confirm Changes")
          machine.send_key("ret")
          wait_gone("Confirm Changes")
          machine.wait_until_succeeds("grep -q cowsay /etc/nixos/tulsi/state.json", timeout=timedelta(seconds=60))
          machine.wait_until_succeeds(
              "git -C /etc/nixos log -1 --format=%s | grep -qx 'tulsi: install cowsay'", timeout=timedelta(seconds=60)
          )
          machine.sleep(2)
          machine.screenshot("qt-05-installed")

      with subtest("undo from the app"):
          machine.succeed(alice("sc-action undo"))
          wait_window("Confirm Changes")
          focus("Confirm Changes")
          machine.send_key("ret")
          wait_gone("Confirm Changes")
          machine.wait_until_succeeds("! grep -q cowsay /etc/nixos/tulsi/state.json", timeout=timedelta(seconds=60))
          machine.sleep(2)
          machine.screenshot("qt-06-undone")

      with subtest("an unfree package is installed only after its licence is accepted"):
          machine.succeed(alice("sc-action install claude-code"))
          wait_window("Software Licence")
          machine.sleep(1)
          machine.screenshot("qt-07-licence")
          # Enter is Cancel here (the default), as in the GTK dialog.
          focus("Software Licence")
          machine.send_key("ret")
          wait_gone("Software Licence")
          machine.sleep(1)
          machine.fail(alice("xdotool search --onlyvisible --name \"^Confirm Changes$\""))
          # Alt+A accepts, then the change is confirmed as any other.
          machine.succeed(alice("sc-action install claude-code"))
          wait_window("Software Licence")
          focus("Software Licence")
          machine.send_key("alt-a")
          wait_gone("Software Licence")
          wait_window("Confirm Changes")
          focus("Confirm Changes")
          machine.send_key("ret")
          wait_gone("Confirm Changes")
          machine.wait_until_succeeds("jq -e '.acceptedLicenses == [\"claude-code\"] and "
                                      "(.packages | index(\"claude-code\"))' /etc/nixos/tulsi/state.json",
                                      timeout=timedelta(seconds=60))

      with subtest("milestone 2: AI Agents, Express and My Home System pages"):
          machine.succeed(alice("timeout 20 ocimum-software-center --page ai"))
          machine.sleep(5)
          machine.screenshot("qt-10-ai-agents")
          for page in ["express", "home-system"]:
              machine.succeed(alice(f"sc-action show-page {page}"))
              machine.sleep(4)
              machine.screenshot(f"qt-11-{page}")

      with subtest("milestone 2: Try runs a package without installing it, in Qt"):
          assert "sonic-software-center" in machine.succeed("readlink -f $(command -v tulsi-try)")
          assert "sonic-software-center" in machine.succeed("readlink -f $(command -v ocimum-approve)")
          before = machine.succeed("cat /etc/nixos/tulsi/state.json")
          machine.succeed(alice("env TULSI_TRY_NIX=/etc/try-test/nix tulsi-try sl sl >/tmp/try.log 2>&1 &"))
          wait_window("Try sl")
          # A terminal program runs in SonicDE's terminal; nothing is installed.
          machine.wait_until_succeeds("pgrep -u alice -f 'konsole -e bash -c .*-sl-.*/bin/sl'", timeout=90)
          machine.sleep(2)
          machine.screenshot("qt-12-trying")
          assert machine.succeed("cat /etc/nixos/tulsi/state.json") == before
          machine.fail("command -v sl")
          # Wrapped: the command line is .tulsi-try-wrapped sl sl.
          pid = machine.succeed("pgrep -u alice -f 'tulsi-try.* sl sl' | head -1").strip()
          assert "libgtk-3" not in machine.succeed(f"cat /proc/{pid}/maps")
          machine.execute("pkill -u alice -f tulsi-try; pkill -u alice konsole")

      with subtest("milestone 2: ocimum-approve rejects on Enter, in Qt"):
          machine.succeed(alice("sh -c \"ocimum-approve < /etc/approve-test/request.json; echo \\$? > /tmp/approve.rc\" "
                                ">/tmp/approve.log 2>&1 &"))
          wait_window("Approve System Change")
          machine.sleep(2)
          machine.screenshot("qt-13-approve")
          focus("Approve System Change")
          machine.send_key("ret")
          machine.wait_until_succeeds("test -s /tmp/approve.rc", timeout=30)
          assert machine.succeed("cat /tmp/approve.rc").strip() == "1", machine.succeed("cat /tmp/approve.log")

      with subtest("milestone 3: SonicDE has only the Qt Software Center, tulsi-adopt and the shims too"):
          assert "sonic-software-center" in machine.succeed("readlink -f $(command -v tulsi-adopt)")
          assert "sonic-software-center" in machine.succeed("cat $(command -v apt)")
          closure = machine.succeed("nix-store -qR /run/current-system")
          assert "-ocimum-software-center-" not in closure, [l for l in closure.split() if "ocimum-software-center" in l]

      def wizard_pid(pattern):
          return machine.succeed(f"pgrep -u alice -f '{pattern}' | head -1").strip()

      with subtest("milestone 3: apt opens the Qt wizard on what TulsiOS has; Alt+I installs it"):
          rc, out = machine.execute(alice("apt install -y cowsay 2>&1"), timeout=60)
          assert rc == 1 and "does not install software with apt" in out and "tulsi install cowsay" in out, out
          wait_window("Install the TulsiOS Way")
          maps = machine.succeed(f"cat /proc/{wizard_pid('tulsi-adopt.*--tool apt')}/maps")
          assert "libgtk-3" not in maps and "libQt6Quick" in maps and "${sonicKirigami}" in maps
          machine.sleep(5)
          machine.screenshot("qt-20-wizard-match")
          focus("Install the TulsiOS Way")
          machine.send_key("alt-i")
          wait_window("Confirm Changes")
          focus("Confirm Changes")
          machine.send_key("ret")
          wait_gone("Confirm Changes")
          machine.wait_until_succeeds(
              "git -C /etc/nixos log -1 --format=%s | grep -qx 'tulsi: install cowsay'", timeout=timedelta(seconds=60)
          )
          wait_gone("Install the TulsiOS Way")
          # Once tulsid has finished the change (its rebuild), undo it.
          machine.wait_until_succeeds(alice("tulsi undo"), timeout=timedelta(seconds=60))
          machine.wait_until_succeeds("! grep -q cowsay /etc/nixos/tulsi/state.json", timeout=timedelta(seconds=60))

      with subtest("milestone 3: a foreign program: Always (Alt+A), then Run Anyway (Alt+R)"):
          machine.succeed("install -m755 -o alice /etc/adopt-test/foreign-hello /home/alice/foreign-hello")
          machine.succeed(alice("tulsi-adopt --binary /home/alice/foreign-hello >/tmp/adopt-run.log 2>&1 &"))
          wait_window("Install the TulsiOS Way")
          machine.sleep(4)
          focus("Install the TulsiOS Way")
          machine.send_key("alt-a")
          machine.sleep(2)
          machine.screenshot("qt-21-wizard-binary")
          machine.send_key("alt-r")
          try:
              wait_gone("Install the TulsiOS Way")
          finally:
              print(machine.execute("cat /tmp/adopt-run.log")[1])
          machine.succeed("grep -q 'running anyway' /tmp/adopt-run.log")
          machine.succeed("test -e /home/alice/.config/tulsi/run-anyway-automatically")
          machine.succeed(alice("tulsi-run --automatic off"))

      with subtest("milestone 3: step by step with the keys, from the Software Center to an install"):
          machine.succeed("install -D -o alice -m644 /etc/adopt-test/greeter_1.0_amd64.deb "
                          "/home/alice/Downloads/greeter_1.0_amd64.deb")
          # The Software Center starts the wizard, so its log is the Software Center's.
          machine.succeed(alice("sc-action install-file /home/alice/Downloads/greeter_1.0_amd64.deb"))
          wait_window("Install the TulsiOS Way")
          shot = iter(range(22, 40))

          def step(name, timeout=60):
              try:
                  machine.wait_until_succeeds(f"grep -q 'tulsi-adopt: step: {name}' /tmp/sc.log",
                                              timeout=timedelta(seconds=timeout))
              except BaseException:
                  machine.screenshot(f"qt-wizard-failed-{name}")
                  print(machine.execute("tail -n 40 /tmp/sc.log")[1])
                  raise
              machine.sleep(3)
              machine.screenshot(f"qt-{next(shot)}-wizard-{name}")
              focus("Install the TulsiOS Way")

          # Nothing in TulsiOS matches it, so the window stays on "What it is".
          step("about")
          machine.wait_until_succeeds("grep -q 'tulsi-adopt: matches: $' /tmp/sc.log", timeout=timedelta(seconds=60))
          machine.send_key("alt-n")
          step("match")
          machine.send_key("alt-n")
          step("how")
          machine.send_key("alt-n")
          step("details")
          machine.send_key("alt-f")   # Free software
          machine.send_key("alt-u")   # Build
          step("build")
          machine.wait_until_succeeds("grep -q 'recipe finished: ok=True' /tmp/sc.log", timeout=timedelta(seconds=1800))
          step("install")
          machine.send_key("alt-i")   # Install: the Software Center's confirmation
          wait_window("Confirm Changes")
          focus("Confirm Changes")
          machine.send_key("ret")
          machine.wait_until_succeeds("jq -e '.localPackages | index(\"greeter\")' /etc/nixos/tulsi/state.json",
                                      timeout=timedelta(seconds=60))
          machine.succeed("jq -e '.keepSources | index(\"greeter\")' /etc/nixos/tulsi/state.json")
          wait_gone("Install the TulsiOS Way")
          machine.wait_until_succeeds(alice("tulsi undo"), timeout=timedelta(seconds=60))

      with subtest("History and Updates"):
          machine.succeed(alice("timeout 20 ocimum-software-center --history"))
          machine.sleep(3)
          machine.screenshot("qt-08-history")
          machine.succeed(alice("sc-action show-page installed"))
          machine.sleep(2)
          machine.screenshot("qt-09-installed")

      sc_log = machine.succeed("cat /tmp/sc.log")
      print(sc_log)
      assert "Traceback" not in sc_log, sc_log
    '';
}
