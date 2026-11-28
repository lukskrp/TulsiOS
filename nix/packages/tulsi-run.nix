# tulsi-run (ADR 0049): run a program built for another Linux distribution once,
# in a pinch, without installing anything.
#
# It runs inside a compatibility environment (buildFHSEnv: /lib64/ld-linux…, /usr/lib
# and the common libraries, the same free set appimage-run uses, taken from the
# Steam chroot), as the person, with their home as it is. AppImages go to
# appimage-run. A downloaded file without the executable bit starts through the
# environment's loader, so no chmod is needed.
{
  lib,
  buildFHSEnv,
  appimageTools,
  appimage-run,
  writeShellScript,
  writeShellApplication,
  coreutils,
}:

let
  # Inside the environment: run it, through the loader if it isn't executable
  # (a fresh download).
  inner = writeShellScript "tulsi-run-inner" ''
    prog=$1
    shift
    if [ -x "$prog" ]; then exec "$prog" "$@"; fi
    exec /lib64/ld-linux-x86-64.so.2 "$prog" "$@"
  '';

  env = buildFHSEnv (
    appimageTools.defaultFhsEnvArgs
    // {
      name = "tulsi-run-env";
      runScript = inner;
    }
  );
in
writeShellApplication {
  name = "tulsi-run";
  runtimeInputs = [ coreutils ];
  text = ''
    if [ $# -lt 1 ] || [ "$1" = --help ] || [ "$1" = -h ]; then
      echo "usage: tulsi-run PROGRAM [ARGUMENTS…]"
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
    exec ${env}/bin/tulsi-run-env "$prog" "$@"
  '';
  meta = {
    description = "Run a program built for another Linux distribution, once, in a compatibility environment";
    license = lib.licenses.mit;
    platforms = [ "x86_64-linux" ];
    mainProgram = "tulsi-run";
  };
}
