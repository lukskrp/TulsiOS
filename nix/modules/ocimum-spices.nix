# ocimum.desktop.spices: applets, desklets and extensions from Cinnamon Spices
# (System Settings → Applets → Download) work as on Linux Mint (ADR 0042).
#
# Spices are written for Mint, and the most-used ones expect what Mint has and NixOS
# hasn't (a survey of the top 40 applets, 2026-11-27):
# - Python scripts with `#!/usr/bin/python3` (136 of them in the applets repository),
#   importing gi (GTK 3, XApp, GSound), setproctitle and sometimes Cinnamon's own
#   settings modules from /usr/share/cinnamon/cinnamon-settings/bin;
# - Cinnamon's files under /usr/share/cinnamon (thumbnails, settings, xlets);
# - typelibs Cinnamon itself doesn't use: GTop (System Monitor, multicore
#   monitor), GUdev (hardware monitor), Geoclue/GeocodeGlib (Weather's location);
# - small tools they run: notify-send, xclip, play, playerctl, sensors, xdotool.
# Spices still live in each person's home, as on Mint; this only gives them a Mint
# to run on.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.ocimum.desktop.spices;

  # Typelibs spices import that Cinnamon's own wrapper doesn't carry, with the
  # typelibs of everything they depend on (GeocodeGlib needs Soup and Json, …):
  # every typelib in their runtime closure, in one directory. The build fails if one
  # of them has none (a library that lost its introspection data would otherwise
  # only show up as a broken applet).
  extraTypelibs = map lib.getLib [
    pkgs.libgtop
    pkgs.libgudev
    pkgs.geoclue2
    pkgs.geocode-glib_2
    pkgs.libsoup_3 # Weather asks for Soup 3.0 itself
  ];
  typelibsOf =
    name: roots:
    pkgs.runCommand name { closure = pkgs.closureInfo { rootPaths = roots; }; } ''
      mkdir -p $out/lib/girepository-1.0
      for p in ${lib.escapeShellArgs roots}; do
        ls "$p"/lib/girepository-1.0/*.typelib >/dev/null 2>&1 || { echo "no typelib in $p" >&2; exit 1; }
      done
      # Roots first, so their own versions win over anything else in the closure.
      for p in ${lib.escapeShellArgs roots} $(cat $closure/store-paths); do
        for t in "$p"/lib/girepository-1.0/*.typelib; do
          [ -e "$t" ] && [ ! -e "$out/lib/girepository-1.0/$(basename "$t")" ] && ln -s "$t" $out/lib/girepository-1.0/
        done
      done
    '';
  spiceTypelibs = typelibsOf "ocimum-spice-typelibs" extraTypelibs;

  # What the spices' Python scripts import, with the typelibs a GTK 3 script needs
  # when it is started outside Cinnamon (Cinnamon's own environment has them).
  spicePython = pkgs.python3.withPackages (
    pp: with pp; [
      pygobject3
      pycairo
      python-xapp
      setproctitle
      requests
      dbus-python
      pillow
    ]
  );
  # The GTK 3 side, with what it depends on (Pango, HarfBuzz, GLib, …).
  scriptTypelibs = typelibsOf "ocimum-spice-script-typelibs" (
    map lib.getLib (
      with pkgs;
      [
        gtk3
        xapp
        gsound
        libnotify
        cinnamon-desktop
        gobject-introspection # cairo, freetype, …
      ]
    )
    ++ extraTypelibs
  );
  python = pkgs.runCommand "ocimum-spice-python" { nativeBuildInputs = [ pkgs.makeWrapper ]; } ''
    mkdir -p $out/bin
    for b in python3 python; do
      makeWrapper ${spicePython}/bin/python3 $out/bin/$b \
        --suffix GI_TYPELIB_PATH : ${scriptTypelibs}/lib/girepository-1.0
    done
  '';
in
{
  options.ocimum.desktop.spices.enable = lib.mkOption {
    type = lib.types.bool;
    default = config.ocimum.desktop.enable;
    defaultText = lib.literalMD "on with the Ocimum Desktop";
    description = ''
      Make downloaded Cinnamon Spices (applets, desklets, extensions) work as on
      Linux Mint: /usr/bin/python3 for their scripts, /usr/share/cinnamon, the
      typelibs and the small tools the popular ones use.
    '';
  };

  config = lib.mkIf cfg.enable {
    # Appended: Cinnamon's wrapper puts its own typelibs first.
    environment.sessionVariables.GI_TYPELIB_PATH = [ "${spiceTypelibs}/lib/girepository-1.0" ];

    systemd.tmpfiles.rules = [
      "d /usr/share 0755 root root -"
      "L+ /usr/bin/python3 - - - - ${python}/bin/python3"
      "L+ /usr/share/cinnamon - - - - ${pkgs.cinnamon}/share/cinnamon"
    ];

    environment.systemPackages = [
      # `#!/usr/bin/env python3` finds it too. Low priority: a Python installed on
      # purpose (Software Center, a dev shell) wins.
      (lib.lowPrio python)
    ]
    ++ (with pkgs; [
      libnotify # notify-send
      xclip
      wl-clipboard
      sox # play
      playerctl
      lm_sensors
      xdotool
    ]);
  };
}
