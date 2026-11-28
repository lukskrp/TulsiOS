# tulsi-run (ADR 0049): run a program built for another Linux distribution once,
# in a pinch, without installing anything.
#
# It runs inside a compatibility environment (buildFHSEnv: /lib64/ld-linux…, /usr/lib
# and the common libraries, the same free set appimage-run uses, taken from the
# Steam chroot), as the person, with their home as it is. AppImages go to
# appimage-run. A downloaded file without the executable bit starts through the
# environment's loader, so no chmod is needed.
#
# multiArch (on when the system has 32-bit graphics, hardware.graphics.enable32Bit)
# adds the 32-bit libraries, so 32-bit programs run too.
#
# `tulsi-run --automatic on|off|status` is the person's own switch: with it on,
# TulsiOS's loader stub hands every program from another distribution to tulsi-run
# directly (no window), as if it ran natively.
{
  lib,
  buildFHSEnv,
  appimageTools,
  appimage-run,
  writeShellScript,
  writeShellApplication,
  coreutils,
  multiArch ? false,
}:

let
  # Inside the environment: run it, through the loader for its class if it isn't
  # executable (a fresh download).
  inner = writeShellScript "tulsi-run-inner" ''
    prog=$1
    shift
    if [ -x "$prog" ]; then exec "$prog" "$@"; fi
    if [ "$(od -An -tu1 -j4 -N1 -- "$prog" | tr -d ' \n')" = 1 ]; then
      exec /lib/ld-linux.so.2 "$prog" "$@"
    fi
    exec /lib64/ld-linux-x86-64.so.2 "$prog" "$@"
  '';

  env = buildFHSEnv (
    appimageTools.defaultFhsEnvArgs
    // {
      name = "tulsi-run-env";
      inherit multiArch;
      runScript = inner;
    }
  );
in
writeShellApplication {
  name = "tulsi-run";
  runtimeInputs = [ coreutils ];
  text = ''
    marker="''${XDG_CONFIG_HOME:-$HOME/.config}/tulsi/run-anyway-automatically"

    if [ "''${1:-}" = --automatic ]; then
      case "''${2:-status}" in
        on)
          mkdir -p "$(dirname "$marker")"
          : > "$marker"
          echo "Programs from other distributions now run automatically for you (in tulsi-run)."
          ;;
        off)
          rm -f "$marker"
          echo "Programs from other distributions ask again before they run."
          ;;
        status)
          if [ -e "$marker" ]; then echo on; else echo off; fi
          ;;
        *)
          echo "usage: tulsi-run --automatic on|off|status" >&2
          exit 2
          ;;
      esac
      exit 0
    fi

    if [ $# -lt 1 ] || [ "$1" = --help ] || [ "$1" = -h ]; then
      echo "usage: tulsi-run PROGRAM [ARGUMENTS…]"
      echo "       tulsi-run --automatic on|off|status"
      echo "Runs a program made for another Linux distribution once, as you, without"
      echo "installing it. To keep it, install it the TulsiOS way (Software Center,"
      echo "a Recipe, or ask the Assistant)."
      [ $# -ge 1 ] && exit 0 || exit 2
    fi
    prog=$1
    shift
    case $prog in
      */*) ;;
      *) found=$(command -v -- "$prog" || true); [ -z "$found" ] || prog=$found ;;
    esac
    if [ ! -f "$prog" ]; then
      echo "tulsi-run: $prog: no such file" >&2
      exit 127
    fi
    prog=$(realpath -- "$prog")
    # AppImages ("AI" at byte 8, or the name): appimage-run unpacks and runs them.
    magic=$(od -An -c -j8 -N2 -- "$prog" | tr -d ' \n')
    case $prog in *.AppImage | *.appimage) magic=AI ;; esac
    if [ "$magic" = AI ]; then
      exec ${lib.getExe appimage-run} "$prog" "$@"
    fi
    # ELF class (byte 4): without the 32-bit libraries, say where to turn them on.
    ${lib.optionalString (!multiArch) ''
      if [ "$(od -An -tu1 -j4 -N1 -- "$prog" | tr -d ' \n')" = 1 ]; then
        echo "tulsi-run: $prog is a 32-bit program. Turn on \"32-bit graphics libraries\" in" >&2
        echo "the Drivers app (it adds what 32-bit programs need), then run it again." >&2
        exit 126
      fi
    ''}
    exec ${env}/bin/tulsi-run-env "$prog" "$@"
  '';
  meta = {
    description = "Run a program built for another Linux distribution, once, in a compatibility environment";
    license = lib.licenses.mit;
    platforms = [ "x86_64-linux" ];
    mainProgram = "tulsi-run";
  };
}
