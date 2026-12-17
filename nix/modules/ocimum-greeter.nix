# ocimum.greeter — TulsiOS's login screen (ADR 0010 / ADR 0072).
#
# greetd runs on VT1. Its greeter is the Ocimum Greeter (apps/ocimum-greeter, OTK)
# inside `cage` (minimal Wayland kiosk compositor, run as the unprivileged `greeter`
# user through logind).
#
# After login, Wayland sessions (`wayland-sessions/*.desktop`) launch directly via
# `ocimum-wayland-session` with zero X server. Optional X11/XLibre sessions
# (`xsessions/*.desktop`, e.g. dwm or SonicDE) launch via `ocimum-x-session` only
# when `services.xserver.enable` is true, so Wayland-only installs never pull in XLibre.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.ocimum.greeter;
  dm = config.services.displayManager;
  xdm = config.services.xserver.displayManager;
  x11Enabled = config.services.xserver.enable;

  waylandSessionsDir = "${dm.sessionData.desktops}/share/wayland-sessions";
  x11SessionsDir = "${dm.sessionData.desktops}/share/xsessions";
  defaultSession = if dm.defaultSession != null then dm.defaultSession else dm.sessionData.autologinSession;

  # X11/XLibre helper bits — evaluated only when `services.xserver.enable` is true.
  xserverArgs = lib.filter (
    arg: arg != "-terminate" && !(lib.hasPrefix ":" arg)
  ) xdm.xserverArgs;

  x11ToolPath = lib.makeBinPath [
    pkgs.coreutils
    pkgs.gnugrep
    pkgs.gnused
    pkgs.util-linux
    pkgs.xauth
    pkgs.xinit
  ];

  startX = ''
    runtime=''${XDG_RUNTIME_DIR:-/tmp/ocimum-x-$(id -u)}
    mkdir -p "$runtime"
    chmod 700 "$runtime"
    export XAUTHORITY="$runtime/ocimum-xauthority"
    rm -f "$XAUTHORITY"
    touch "$XAUTHORITY"
    chmod 600 "$XAUTHORITY"
    xauth -q -f "$XAUTHORITY" add :0 . "$(mcookie)"
    x_server() {
      echo "${pkgs.xorg-server}/bin/X" :0 "vt''${XDG_VTNR:-1}" -keeptty -auth "$XAUTHORITY" ${lib.escapeShellArgs xserverArgs}
    }
  '';

  waylandToolPath = lib.makeBinPath [
    pkgs.coreutils
    pkgs.gnugrep
    pkgs.gnused
  ];

  # Starts a Wayland session directly (no X server): `ocimum-wayland-session EXEC`
  # (from the greeter) or `ocimum-wayland-session --session NAME` (autologin).
  waylandSessionLauncher = pkgs.writeShellScriptBin "ocimum-wayland-session" ''
    set -eu
    if [ -r /etc/profile ]; then
      set +u
      # shellcheck disable=SC1091
      . /etc/profile
      if [ -f "$HOME/.profile" ]; then
        # shellcheck disable=SC1090
        . "$HOME/.profile"
      fi
      set -u
    fi
    cd "$HOME"

    login_path=''${PATH:-/run/current-system/sw/bin}
    case ":$login_path:" in
      *:/run/wrappers/bin:*) ;;
      *) login_path=/run/wrappers/bin:$login_path ;;
    esac

    if [ "''${1:-}" = "--session" ]; then
      file=${waylandSessionsDir}/"$2".desktop
      exec_line=$(${pkgs.gnugrep}/bin/grep -m1 '^Exec=' "$file" | ${pkgs.coreutils}/bin/cut -d= -f2-)
      names=$(${pkgs.gnugrep}/bin/grep -m1 '^DesktopNames=' "$file" | ${pkgs.coreutils}/bin/cut -d= -f2- | ${pkgs.gnused}/bin/sed 's/;$//; s/;/:/g' || true)
      export XDG_SESSION_TYPE=wayland XDG_SESSION_DESKTOP="$2"
      if [ -n "$names" ]; then export XDG_CURRENT_DESKTOP="$names"; fi
    else
      export XDG_SESSION_TYPE=''${XDG_SESSION_TYPE:-wayland}
      exec_line="$*"
    fi

    export PATH="$login_path"
    ${lib.optionalString (config.services.xserver.xkb.layout != "") ''
      export XKB_DEFAULT_LAYOUT=${lib.escapeShellArg config.services.xserver.xkb.layout}
    ''}
    ${lib.optionalString (config.services.xserver.xkb.variant != "") ''
      export XKB_DEFAULT_VARIANT=${lib.escapeShellArg config.services.xserver.xkb.variant}
    ''}
    ${config.systemd.package}/bin/systemctl --user import-environment       XDG_SESSION_TYPE XDG_SESSION_DESKTOP XDG_CURRENT_DESKTOP PATH XDG_DATA_DIRS       || true

    exec ${config.systemd.package}/bin/systemd-cat -t ocimum-wayland-session       ${pkgs.bash}/bin/bash -c "exec $exec_line"
  '';

  # Starts an XLibre X11 session when optional X11 desktops (dwm / SonicDE) are enabled.
  x11SessionLauncher = pkgs.writeShellScriptBin "ocimum-x-session" ''
    set -eu
    login_path=''${PATH:-/run/current-system/sw/bin}
    case ":$login_path:" in
      *:/run/wrappers/bin:*) ;;
      *) login_path=/run/wrappers/bin:$login_path ;;
    esac
    export PATH=${x11ToolPath}:/run/current-system/sw/bin
    if [ "''${1:-}" = "--session" ]; then
      file=${x11SessionsDir}/"$2".desktop
      exec_line=$(grep -m1 '^Exec=' "$file" | cut -d= -f2-)
      names=$(grep -m1 '^DesktopNames=' "$file" | cut -d= -f2- | sed 's/;$//; s/;/:/g' || true)
      export XDG_SESSION_TYPE=x11 XDG_SESSION_DESKTOP="$2"
      if [ -n "$names" ]; then export XDG_CURRENT_DESKTOP="$names"; fi
      set -- "$exec_line"
    fi
    ${startX}
    server=$(x_server)
    export PATH="$login_path"
    exec ${config.systemd.package}/bin/systemd-cat -t ocimum-x-session       ${pkgs.xinit}/bin/xinit ${dm.sessionData.wrapper} "$@" -- $server
  '';

  # Autologin dispatcher: chooses Wayland when NAME.desktop is in wayland-sessions, else X11.
  autologinDispatcher = pkgs.writeShellScript "ocimum-autologin-session" ''
    set -eu
    session="$1"
    if [ -f "${waylandSessionsDir}/$session.desktop" ]; then
      exec ${lib.getExe waylandSessionLauncher} --session "$session"
    fi
    ${lib.optionalString x11Enabled ''
      if [ -f "${x11SessionsDir}/$session.desktop" ]; then
        exec ${lib.getExe x11SessionLauncher} --session "$session"
      fi
    ''}
    echo "ocimum-autologin-session: session '$session' not found" >&2
    exit 1
  '';

  greeterConfig = pkgs.writeText "ocimum-greeter.json" (
    builtins.toJSON (
      {
        wayland_sessions_dir = waylandSessionsDir;
        wayland_launcher = lib.getExe waylandSessionLauncher;
        default_session = defaultSession;
        wallpaper = cfg.wallpaper;
        state_dir = "/var/cache/ocimum-greeter";
        title = cfg.title;
      }
      // lib.optionalAttrs x11Enabled {
        x11_sessions_dir = x11SessionsDir;
        x11_launcher = lib.getExe x11SessionLauncher;
      }
    )
  );

  # greetd's default_session: the OTK greeter natively on Wayland inside `cage`.
  greeterLauncher = pkgs.writeShellScript "ocimum-greeter-wayland" ''
    set -eu
    export PATH=${waylandToolPath}:/run/current-system/sw/bin
    export GDK_BACKEND=wayland
    export WLR_RENDERER_ALLOW_SOFTWARE=1
    export WLR_NO_HARDWARE_CURSORS=1
    export GTK_THEME=${lib.escapeShellArg cfg.theme}
    export XDG_DATA_DIRS=${lib.makeSearchPath "share" cfg.themePackages}''${XDG_DATA_DIRS:+:$XDG_DATA_DIRS}
    ${lib.optionalString (config.services.xserver.xkb.layout != "") ''
      export XKB_DEFAULT_LAYOUT=${lib.escapeShellArg config.services.xserver.xkb.layout}
    ''}
    ${lib.optionalString (config.services.xserver.xkb.variant != "") ''
      export XKB_DEFAULT_VARIANT=${lib.escapeShellArg config.services.xserver.xkb.variant}
    ''}
    # greetd does not keep the greeter's output: send it (and cage's) to the journal.
    exec ${config.systemd.package}/bin/systemd-cat -t ocimum-greeter       ${pkgs.cage}/bin/cage -s -- ${lib.getExe cfg.package} --config ${greeterConfig}
  '';
in
{
  options.ocimum.greeter = {
    enable = lib.mkEnableOption "the Ocimum Greeter (greetd) as the login screen";

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.callPackage ../packages/ocimum-greeter.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ../packages/ocimum-greeter.nix { }";
      description = "The Ocimum Greeter package.";
    };

    title = lib.mkOption {
      type = lib.types.str;
      default = "TulsiOS";
      description = "Heading of the login screen.";
    };

    wallpaper = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = null;
      description = "Background of the login screen.";
    };

    theme = lib.mkOption {
      type = lib.types.str;
      default = "Mint-Y-Dark";
      description = "GTK 3 theme of the login screen (OTK shares GTK 3's themes).";
    };

    themePackages = lib.mkOption {
      type = lib.types.listOf lib.types.package;
      default = [
        pkgs.mint-themes
        pkgs.mint-y-icons
        pkgs.adwaita-icon-theme
        pkgs.hicolor-icon-theme
      ];
      defaultText = lib.literalExpression "[ pkgs.mint-themes pkgs.mint-y-icons pkgs.adwaita-icon-theme pkgs.hicolor-icon-theme ]";
      description = "Packages providing the theme and icons the greeter uses.";
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = !(xdm.lightdm.enable || dm.sddm.enable || dm.gdm.enable);
        message = "ocimum.greeter is TulsiOS's login screen; disable LightDM, SDDM and GDM.";
      }
      {
        assertion = defaultSession != null;
        message = "ocimum.greeter needs a Wayland or X11 session (services.displayManager.defaultSession).";
      }
    ];

    services.greetd = {
      enable = true;
      settings = {
        default_session.command = "${greeterLauncher}";
        initial_session = lib.mkIf dm.autoLogin.enable {
          user = dm.autoLogin.user;
          command = "${autologinDispatcher} ${lib.escapeShellArg defaultSession}";
        };
      };
    };

    # Expose Wayland session launcher always, and X11 session launcher only when X11 is enabled.
    environment.systemPackages =
      [ waylandSessionLauncher ] ++ lib.optional x11Enabled x11SessionLauncher;

    # The greeter remembers who logged in last.
    systemd.tmpfiles.rules = [ "d /var/cache/ocimum-greeter 0750 greeter greeter - -" ];
  };
}
