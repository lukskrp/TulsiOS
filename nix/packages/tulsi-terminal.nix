# tulsi-terminal [--hold] [--] COMMAND [ARGS…]: runs a command in the desktop's own
# terminal (Velocitty on Ocimum, Konsole on SonicDE, st on dwm), so a launcher or
# an app can open a terminal tool without knowing the desktop.
# --hold waits for Enter before the window closes, to leave the output to read.
# Velocitty is one process for all its windows: it returns at once, while GNOME
# Terminal (where still installed) waits for the command.
{ writeShellApplication }:

writeShellApplication {
  name = "tulsi-terminal";
  text = ''
    hold=
    while [ $# -gt 0 ]; do
      case "$1" in
        --hold) hold=1; shift ;;
        --) shift; break ;;
        *) break ;;
      esac
    done
    if [ $# -eq 0 ]; then
      echo "usage: tulsi-terminal [--hold] [--] COMMAND [ARGS...]" >&2
      exit 2
    fi
    if [ -n "$hold" ]; then
      # shellcheck disable=SC2016
      set -- sh -c '"$@"; status=$?; printf "\nPress Enter to close this window. "; read -r _; exit $status' tulsi-terminal "$@"
    fi

    case "''${XDG_CURRENT_DESKTOP:-}" in
      *[Cc]innamon* | *[Hh]yprland*) order="velocitty gnome-terminal konsole st xterm" ;;
      *KDE* | *[Ss]onic*) order="konsole velocitty gnome-terminal st xterm" ;;
      *[Cc][Oo][Ss][Mm][Ii][Cc]*) order="cosmic-term velocitty gnome-terminal st xterm" ;;
      *) order="st velocitty gnome-terminal konsole xterm" ;;
    esac
    for terminal in $order; do
      command -v "$terminal" >/dev/null || continue
      case "$terminal" in
        velocitty) exec velocitty --new-window -- "$@" ;;
        gnome-terminal) exec gnome-terminal --wait -- "$@" ;;
        konsole) exec konsole -e "$@" ;;
        cosmic-term) exec cosmic-term -- "$@" ;;
        *) exec "$terminal" -e "$@" ;;
      esac
    done
    echo "tulsi-terminal: no terminal found (tried: $order)" >&2
    exit 1
  '';
}
