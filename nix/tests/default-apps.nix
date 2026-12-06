# ADR 0041: Lunduke Paint comes with every desktop and starts; VLC, ticked in the
# installer, becomes the player for music and video over the desktop's choice.
# ADR 0046: GIMP starts with PhotoGIMP (Photoshop's layout and shortcuts).
# Solitaire (AisleRiot), the installer's one game, starts a game of Klondike.
# A screenshot of Lunduke Paint lands in the test's output.
# ADR 0065: dwm with GTK only has no Qt at all, Brave opens web links, and Lunduke
# Video (VLC's GTK stand-in) plays music and video, and plays a clip.
{ self }:
{
  name = "default-apps";

  # Ocimum with VLC ticked (tulsi.defaultApps.vlc), as the installer writes it.
  nodes.ocimum =
    { modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      ocimum.desktop.enable = true;
      tulsi.defaultApps.vlc.enable = true;
      virtualisation.memorySize = 2048;
    };

  # dwm with "One toolkit family only" (ADR 0065), as the installer writes it, and
  # VLC ticked, which the installer turned into Lunduke Video.
  nodes.dwm =
    { modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      tulsi.dwm.enable = true;
      tulsi.toolkit.only = true;
      tulsi.defaultApps.lundukeVideo.enable = true;
      tulsi.printingScanning.enable = true;
      tulsi.firewall.enable = true;
      # Marks need only the file, not the whole index of nixpkgs.
      tulsi.toolkit.index = builtins.toFile "toolkits.json" (builtins.toJSON { vlc = "qt"; });
      virtualisation.memorySize = 2048;
    };

  # Lunduke Paint on a plain X session, to start it.
  nodes.paint =
    { pkgs, modulesPath, ... }:
    {
      imports = [
        self.nixosModules.default
        (modulesPath + "/../tests/common/x11.nix")
        (modulesPath + "/../tests/common/user-account.nix")
      ];
      test-support.displayManager.auto.user = "alice";
      tulsi.defaultApps.paint.enable = true;
      environment.systemPackages = [
        pkgs.xdotool
        # With PhotoGIMP baked in (the gimp overlay, ADR 0046).
        pkgs.gimp
        # The installer's one game (Solitaire); tulsipkgs' build, without gcc.
        pkgs.aisleriot
        # The frugal GTK player (ADR 0065).
        pkgs.lunduke-video
      ];
      # Two seconds of test pattern and tone, for Lunduke Video to play.
      environment.etc."test/clip.mkv".source = pkgs.runCommand "clip.mkv" { nativeBuildInputs = [ pkgs.ffmpeg-headless ]; } ''
        ffmpeg -loglevel error -f lavfi -i testsrc=duration=2:size=320x240:rate=25 \
          -f lavfi -i sine=frequency=440:duration=2 -c:v libx264 -c:a aac -shortest $out.mkv
        mv $out.mkv $out
      '';
      virtualisation.memorySize = 2048;
    };

  testScript = ''
    import json
    from datetime import timedelta

    start_all()

    with subtest("Ocimum: Lunduke Paint is there, and VLC plays music and video"):
        ocimum.wait_for_unit("multi-user.target")
        ocimum.succeed("test -x /run/current-system/sw/bin/lunduke-paint")
        ocimum.succeed("test -e /run/current-system/sw/share/applications/org.lunduke.LundukePaint.desktop")
        ocimum.succeed("test -e /run/current-system/sw/share/applications/vlc.desktop")
        mimeapps = ocimum.succeed("cat /etc/xdg/mimeapps.list")
        for mime in ["audio/mpeg", "audio/flac", "video/mp4", "video/x-matroska"]:
            assert f"{mime}=vlc.desktop" in mimeapps, (mime, mimeapps)
        # The rest of Ocimum's choices stay.
        assert "application/pdf=xreader.desktop" in mimeapps, mimeapps
        assert "image/jpeg=xviewer.desktop" in mimeapps, mimeapps

    with subtest("dwm, GTK only: Brave for the web, Lunduke Video plays, no Qt at all"):
        dwm.wait_for_unit("multi-user.target")
        mimeapps = dwm.succeed("cat /etc/xdg/mimeapps.list")
        assert "x-scheme-handler/https=brave-origin.desktop" in mimeapps, mimeapps
        for mime in ["audio/mpeg", "video/mp4"]:
            assert f"{mime}=org.lunduke.LundukeVideo.desktop" in mimeapps, (mime, mimeapps)
        dwm.succeed("test -x /run/current-system/sw/bin/brave-origin")
        dwm.succeed("test -x /run/current-system/sw/bin/lunduke-video")
        dwm.succeed("test -x /run/current-system/sw/bin/firewall-config")
        dwm.fail("test -e /run/current-system/sw/bin/firewall-applet")
        qt = dwm.succeed("nix-store -qR /run/current-system | grep -E -- '-(qt[a-z0-9]*-[56]\\.|python3[.0-9]*-pyqt)' || true")
        assert qt.strip() == "", qt
        toolkit = json.loads(dwm.succeed("cat /etc/tulsi/toolkit.json"))
        assert toolkit["family"] == "gtk" and toolkit["only"] is True, toolkit
        assert json.loads(dwm.succeed(f"cat {toolkit['index']}")) == {"vlc": "qt"}

    with subtest("Lunduke Paint starts and opens a picture"):
        paint.wait_for_x()
        paint.wait_until_succeeds("pgrep -u alice -o icewm", timeout=timedelta(seconds=300))
        wm = paint.succeed("pgrep -u alice -o icewm").strip()
        session = dict(
            line.split("=", 1)
            for line in paint.succeed(f"tr '\\0' '\\n' < /proc/{wm}/environ").splitlines()
            if "=" in line
        )
        env = " ".join(f"{k}={session[k]}" for k in ["DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS"] if k in session)
        icon = "/run/current-system/sw/share/icons/hicolor/256x256/apps/org.lunduke.LundukePaint.png"
        paint.succeed(f"su - alice -c 'cp {icon} /home/alice/picture.png'")
        paint.succeed(f"su - alice -c '{env} lunduke-paint /home/alice/picture.png >/tmp/paint.log 2>&1 &'")
        paint.wait_until_succeeds(
            f"su - alice -c '{env} xwininfo -root -tree 2>/dev/null' | grep -q 'picture.png'",
            timeout=timedelta(seconds=120),
        )
        paint.sleep(3)
        paint.screenshot("lunduke-paint")
        # Still running after drawing the picture (the wrapper keeps argv[0]).
        paint.succeed("pgrep -u alice -f 'lunduke-paint /home/alice/picture.png'")
        paint.fail("grep -Eq 'CRITICAL|ERROR|Segmentation' /tmp/paint.log")

    with subtest("GIMP starts with PhotoGIMP (Photoshop's layout and shortcuts)"):
        # PhotoGIMP comes with GIMP's wrapper (it isn't installed on its own).
        photogimp = paint.succeed(
            "grep -ao '/nix/store/[a-z0-9]*-photogimp-[^/]*' $(readlink -f /run/current-system/sw/bin/gimp) | head -1"
        ).strip()
        paint.succeed(f"ls {photogimp}/share/photogimp/config/gimprc")
        paint.succeed(f"su - alice -c '{env} gimp >/tmp/gimp.log 2>&1 &'")
        paint.wait_until_succeeds(
            f"su - alice -c '{env} xwininfo -root -tree 2>/dev/null' | grep -qi 'GNU Image Manipulation Program'",
            timeout=timedelta(seconds=180),
        )
        paint.sleep(5)
        paint.screenshot("gimp-photogimp")
        # The wrapper seeded PhotoGIMP on first launch, then left a marker.
        paint.succeed("ls /home/alice/.config/GIMP/*/.photogimp-tulsi")
        # Photoshop's shortcuts: duplicate layer on Ctrl+J.
        paint.succeed("grep -q 'layers-duplicate.*<Primary>j' /home/alice/.config/GIMP/*/shortcutsrc")
        # Still running (wrapped twice, so its command line is GIMP's real binary).
        paint.succeed("pgrep -u alice -f 'gimp'")
        paint.fail("grep -Eq 'CRITICAL|Segmentation' /tmp/gimp.log")
        paint.execute("pkill -u alice -f gimp")

    with subtest("Solitaire (AisleRiot) starts a game of Klondike"):
        paint.succeed("test -e /run/current-system/sw/share/applications/sol.desktop")
        paint.succeed(f"su - alice -c '{env} sol >/tmp/sol.log 2>&1 &'")
        # Its games are Guile Scheme: the window is titled after the game once it loaded.
        paint.wait_until_succeeds(
            f"su - alice -c '{env} xwininfo -root -tree 2>/dev/null' | grep -q 'Klondike'",
            timeout=timedelta(seconds=120),
        )
        paint.sleep(3)
        paint.screenshot("solitaire")
        paint.succeed("pgrep -u alice -f sol")
        paint.fail("grep -Eiq 'error|Segmentation|backtrace' /tmp/sol.log")
        paint.execute("pkill -u alice -f sol")

    with subtest("Lunduke Video plays a clip"):
        paint.succeed(f"su - alice -c '{env} lunduke-video /etc/test/clip.mkv >/tmp/video.log 2>&1 &'")
        paint.wait_until_succeeds(
            f"su - alice -c '{env} xwininfo -root -tree 2>/dev/null' | grep -qi 'clip.mkv'",
            timeout=timedelta(seconds=120),
        )
        paint.sleep(1)
        paint.screenshot("lunduke-video")
        paint.succeed("pgrep -u alice -f 'lunduke-video /etc/test/clip.mkv'")
        paint.fail("grep -Eq 'Segmentation|core dumped' /tmp/video.log")
  '';
}
