# tulsi.hyprland — Hyprland as TulsiOS's native Wayland tiling session (ADR 0072).
#
# Hyprland 0.57.2 (native Lua configuration) + Waybar + fuzzel + swaybg + mako +
# hyprlock + Velocitty (TulsiOS's GTK3-O/OTK terminal), running natively on
# Wayland with XWayland support and zero XLibre X server in the closure. Logs in
# through the dual-mode Ocimum Greeter (cage on VT1).
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.hyprland;
  light = config.tulsi.appearance == "light";

  defaultBg = if light then "#eff1f5" else cfg.background;
  defaultFg = if light then "#1e2420" else "#e6eae6";
  defaultSurface = if light then "#e2e6e3" else "#232724";
  defaultAccent = "#3f8a4f";
  defaultInactive = if light then "#b6bfb8" else "#3a423c";

  wallpaperCmd =
    if cfg.wallpaper != null then
      "${pkgs.swaybg}/bin/swaybg -i ${cfg.wallpaper} -m fill"
    else
      "${pkgs.swaybg}/bin/swaybg -c ${lib.escapeShellArg defaultBg}";

  wallpaperHelper = pkgs.writeShellScriptBin "tulsi-hypr-wallpaper" ''
    set -eu
    ${pkgs.procps}/bin/pkill -x .swaybg-wrapped 2>/dev/null || ${pkgs.procps}/bin/pkill -x swaybg 2>/dev/null || true
    if [ -f "$HOME/.config/tulsi/theme.wallpaper" ]; then
      wp="$(cat "$HOME/.config/tulsi/theme.wallpaper")"
      if [ -f "$wp" ]; then
        exec ${pkgs.swaybg}/bin/swaybg -i "$wp" -m fill
      fi
    fi
    exec ${wallpaperCmd}
  '';

  defaultThemeLua = pkgs.writeText "tulsi-hyprland-theme-default.lua" ''
    -- Default TulsiOS Hyprland colours (overwritten by tulsi-theme).
    hl.config({
        general = {
            col = {
                active_border = "rgb(${lib.removePrefix "#" defaultAccent})",
                inactive_border = "rgb(${lib.removePrefix "#" defaultInactive})",
            },
        },
    })
  '';

  defaultWaybarThemeCss = pkgs.writeText "tulsi-waybar-theme-default.css" ''
    /* Default TulsiOS Waybar colours (overwritten by tulsi-theme). */
    @define-color tulsi_bg ${defaultSurface};
    @define-color tulsi_fg ${defaultFg};
    @define-color tulsi_accent ${defaultAccent};
    @define-color tulsi_muted ${defaultInactive};
  '';

  defaultHyprlandLua = pkgs.writeText "tulsi-hyprland.lua" ''
    -- TulsiOS default Hyprland 0.57+ Lua configuration
    -- (copied to ~/.config/hypr/hyprland.lua on first login).
    -- Customise freely; tulsi-theme writes colour updates to ~/.config/tulsi/hyprland-theme.lua.

    hl.monitor({
        output = "",
        mode = "preferred",
        position = "auto",
        scale = "auto",
    })

    hl.env("XDG_CURRENT_DESKTOP", "Hyprland")
    hl.env("XDG_SESSION_TYPE", "wayland")
    hl.env("XDG_SESSION_DESKTOP", "Hyprland")
    hl.env("GDK_BACKEND", "wayland,x11,*")
    hl.env("QT_QPA_PLATFORM", "wayland;xcb")
    hl.env("MOZ_ENABLE_WAYLAND", "1")
    hl.env("NIXOS_OZONE_WL", "1")
    hl.env("XCURSOR_SIZE", "24")
    hl.env("HYPRCURSOR_SIZE", "24")

    hl.config({
        general = {
            gaps_in = 4,
            gaps_out = 8,
            border_size = 2,
            col = {
                active_border = "rgb(${lib.removePrefix "#" defaultAccent})",
                inactive_border = "rgb(${lib.removePrefix "#" defaultInactive})",
            },
            layout = "dwindle",
        },
        decoration = {
            rounding = 6,
            blur = {
                enabled = false,
            },
            shadow = {
                enabled = true,
                range = 12,
                render_power = 3,
            },
        },
        animations = {
            enabled = true,
        },
        dwindle = {
            preserve_split = true,
        },
        cursor = {
            no_hardware_cursors = 2,
        },
        misc = {
            disable_hyprland_logo = true,
            disable_splash_rendering = true,
            force_default_wallpaper = 0,
        },
        input = {
            kb_layout = "us",
            follow_mouse = 1,
        },
    })

    -- Live theme palette (managed by tulsi-theme; seeded on first login).
    local home = os.getenv("HOME") or ""
    pcall(dofile, home .. "/.config/tulsi/hyprland-theme.lua")

    -- Session bootstrap: publish Wayland env to systemd/D-Bus and start graphical-session.target
    -- (which brings up Starah, the polkit agent, browser extensions and adopt watchers).
    hl.on("hyprland.start", function()
        hl.exec_cmd("${pkgs.dbus}/bin/dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE && systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE && systemctl --user start graphical-session.target")
        hl.exec_cmd("${wallpaperHelper}/bin/tulsi-hypr-wallpaper")
        hl.exec_cmd("${pkgs.waybar}/bin/waybar")
        hl.exec_cmd("${pkgs.mako}/bin/mako")
        ${lib.optionalString config.networking.networkmanager.enable ''hl.exec_cmd("${pkgs.networkmanagerapplet}/bin/nm-applet --indicator")''}
        ${lib.optionalString config.hardware.bluetooth.enable ''hl.exec_cmd("${pkgs.blueman}/bin/blueman-applet")''}
    end)

    -- Keybindings (Super modifier, matching TulsiOS's dwm shortcuts plus Hyprland essentials).
    local mainMod = "SUPER"

    hl.bind(mainMod .. " + SHIFT + Return", hl.dsp.exec_cmd("velocitty"))
    hl.bind(mainMod .. " + P", hl.dsp.exec_cmd("fuzzel"))
    hl.bind(mainMod .. " + D", hl.dsp.exec_cmd("fuzzel"))
    hl.bind(mainMod .. " + A", hl.dsp.exec_cmd("ocimum-assistant"))
    hl.bind(mainMod .. " + S", hl.dsp.exec_cmd("ocimum-software-center"))
    hl.bind(mainMod .. " + SHIFT + A", hl.dsp.exec_cmd("ocimum-software-center --page ai"))
    hl.bind(mainMod .. " + Q", hl.dsp.window.close())
    hl.bind(mainMod .. " + SHIFT + C", hl.dsp.window.close())
    hl.bind(mainMod .. " + L", hl.dsp.exec_cmd("hyprlock"))
    hl.bind(mainMod .. " + SHIFT + L", hl.dsp.exec_cmd("hyprlock"))
    hl.bind(mainMod .. " + F", hl.dsp.window.fullscreen())
    hl.bind(mainMod .. " + SHIFT + space", hl.dsp.window.float({ action = "toggle" }))
    hl.bind(mainMod .. " + SHIFT + E", hl.dsp.exit())

    -- Screenshots: region to clipboard (Super+Shift+S) or full screen to clipboard (Print).
    hl.bind(mainMod .. " + SHIFT + S", hl.dsp.exec_cmd([[sh -c 'grim -g "$(slurp)" - | wl-copy']]))
    hl.bind("Print", hl.dsp.exec_cmd("sh -c 'grim - | wl-copy'"))

    -- Focus movement (arrow keys & vim keys).
    hl.bind(mainMod .. " + left", hl.dsp.focus({ direction = "left" }))
    hl.bind(mainMod .. " + right", hl.dsp.focus({ direction = "right" }))
    hl.bind(mainMod .. " + up", hl.dsp.focus({ direction = "up" }))
    hl.bind(mainMod .. " + down", hl.dsp.focus({ direction = "down" }))
    hl.bind(mainMod .. " + H", hl.dsp.focus({ direction = "left" }))
    hl.bind(mainMod .. " + J", hl.dsp.focus({ direction = "down" }))
    hl.bind(mainMod .. " + K", hl.dsp.focus({ direction = "up" }))

    -- Workspaces 1-9.
    for i = 1, 9 do
        hl.bind(mainMod .. " + " .. i, hl.dsp.focus({ workspace = i }))
        hl.bind(mainMod .. " + SHIFT + " .. i, hl.dsp.window.move({ workspace = i }))
    end

    -- Mouse move/resize with Super.
    hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(), { mouse = true })
    hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

    -- Media & brightness keys.
    hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+"), { locked = true, repeating = true })
    hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"), { locked = true, repeating = true })
    hl.bind("XF86AudioMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"), { locked = true })
    hl.bind("XF86AudioMicMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"), { locked = true })
    hl.bind("XF86MonBrightnessUp", hl.dsp.exec_cmd("brightnessctl set 5%+"), { locked = true, repeating = true })
    hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("brightnessctl set 5%-"), { locked = true, repeating = true })
  '';

  waybarConfig = pkgs.writeText "tulsi-waybar-config.jsonc" (
    builtins.toJSON {
      layer = "top";
      position = "top";
      height = 30;
      spacing = 6;
      modules-left = [
        "hyprland/workspaces"
        "hyprland/window"
      ];
      modules-center = [ "clock" ];
      modules-right = [
        "pulseaudio"
        "network"
        "tray"
      ];
      "hyprland/workspaces" = {
        format = "{name}";
        on-click = "activate";
      };
      "hyprland/window" = {
        max-length = 48;
      };
      clock = {
        format = "{:%a %d %b  %H:%M}";
      };
      pulseaudio = {
        format = "Vol {volume}%";
        format-muted = "Muted";
        on-click = "pavucontrol";
      };
      network = {
        format-wifi = "{essid}";
        format-ethernet = "Wired";
        format-disconnected = "Offline";
      };
      tray = {
        spacing = 8;
      };
    }
  );

  waybarStyle = pkgs.writeText "tulsi-waybar-style.css" ''
    @import url("file:///etc/xdg/waybar/tulsi-default-theme.css");

    * {
      font-family: sans-serif;
      font-size: 13px;
      min-height: 0;
    }

    window#waybar {
      background-color: @tulsi_bg;
      color: @tulsi_fg;
      border-bottom: 1px solid @tulsi_muted;
    }

    #workspaces button {
      padding: 0 8px;
      color: @tulsi_fg;
      background: transparent;
      border-radius: 4px;
      margin: 3px 2px;
    }

    #workspaces button.active {
      background-color: @tulsi_accent;
      color: #ffffff;
    }

    #clock, #pulseaudio, #network, #tray, #window {
      padding: 0 10px;
    }
  '';

  # Seed user-editable Hyprland Lua config and Tulsi theme files on first login
  # before handing off to start-hyprland.
  hyprlandLauncher = pkgs.writeShellScriptBin "tulsi-hyprland-session" ''
    set -eu
    mkdir -p "$HOME/.config/hypr" "$HOME/.config/tulsi" "$HOME/.config/waybar"
    if [ ! -f "$HOME/.config/hypr/hyprland.lua" ]; then
      cp /etc/tulsi/hyprland.lua "$HOME/.config/hypr/hyprland.lua"
      chmod u+w "$HOME/.config/hypr/hyprland.lua"
    fi
    if [ ! -f "$HOME/.config/tulsi/hyprland-theme.lua" ]; then
      cp /etc/tulsi/hyprland-theme-default.lua "$HOME/.config/tulsi/hyprland-theme.lua"
      chmod u+w "$HOME/.config/tulsi/hyprland-theme.lua"
    fi
    if [ ! -f "$HOME/.config/tulsi/waybar-theme.css" ]; then
      cp /etc/xdg/waybar/tulsi-default-theme.css "$HOME/.config/tulsi/waybar-theme.css"
      chmod u+w "$HOME/.config/tulsi/waybar-theme.css"
    fi
    if [ ! -f "$HOME/.config/waybar/style.css" ]; then
      cat > "$HOME/.config/waybar/style.css" <<EOF
    @import url("file:///etc/xdg/waybar/style.css");
    @import url("file://$HOME/.config/tulsi/waybar-theme.css");
    EOF
    fi
    exec ${cfg.package}/bin/start-hyprland
  '';

  # Wrap cfg.package so the single wayland-sessions/hyprland.desktop launches
  # tulsi-hyprland-session (which seeds user-editable TulsiOS defaults on first login).
  hyprlandPackage =
    let
      base = cfg.package.override { enableXWayland = true; };
      joined = pkgs.symlinkJoin {
        name = "${base.name}-tulsi";
        paths = [ base ];
        postBuild = ''
          rm -f "$out/share/wayland-sessions/hyprland.desktop" "$out/share/wayland-sessions/hyprland-uwsm.desktop"
          mkdir -p "$out/share/wayland-sessions"
          cat > "$out/share/wayland-sessions/hyprland.desktop" <<'DESKTOP'
          [Desktop Entry]
          Name=Hyprland
          Comment=TulsiOS Hyprland tiling Wayland session
          Exec=${hyprlandLauncher}/bin/tulsi-hyprland-session
          Type=Application
          DesktopNames=Hyprland
          Keywords=tiling;wayland;compositor;
          DESKTOP
        '';
        passthru.providedSessions = [ "hyprland" ];
      };
    in
    joined // { inherit (base) pname version; override = _: joined // { inherit (base) pname version; }; };
in
{
  options.tulsi.hyprland = {
    enable = lib.mkEnableOption "Hyprland as the TulsiOS native Wayland tiling session";

    package = lib.mkOption {
      type = lib.types.package;
      default = pkgs.hyprland;
      defaultText = lib.literalExpression "pkgs.hyprland";
      description = "The Hyprland compositor package.";
    };

    wallpaper = lib.mkOption {
      type = lib.types.nullOr lib.types.path;
      default = ../../data/wallpapers/tulsios-leaf.png;
      defaultText = lib.literalExpression "../../data/wallpapers/tulsios-leaf.png";
      description = "Wallpaper of the session (and of the greeter), or null for a plain background.";
    };

    background = lib.mkOption {
      type = lib.types.str;
      default = "#1b1f1c";
      description = "Background colour when there is no wallpaper.";
    };

    browser = lib.mkOption {
      type = lib.types.nullOr lib.types.package;
      default = config.ocimum.desktop.browser.package;
      defaultText = lib.literalExpression "config.ocimum.desktop.browser.package";
      description = "The web browser that comes with the session (Brave Origin, as on Ocimum). null: none.";
    };
  };

  config = lib.mkIf cfg.enable {
    hardware.graphics.enable = lib.mkDefault true;

    programs.hyprland = {
      enable = true;
      package = hyprlandPackage;
      xwayland.enable = true;
    };

    # Keep xdg-desktop-portal-gtk available for file dialogs and dark/light preference.
    xdg.portal.extraPortals = [ pkgs.xdg-desktop-portal-gtk ];

    # PAM service for hyprlock screen locking.
    security.pam.services.hyprlock = { };

    ocimum.greeter.wallpaper = lib.mkDefault cfg.wallpaper;

    environment.etc = {
      "tulsi/hyprland.lua".source = defaultHyprlandLua;
      "tulsi/hyprland-theme-default.lua".source = defaultThemeLua;
      "xdg/waybar/config.jsonc".source = waybarConfig;
      "xdg/waybar/style.css".source = waybarStyle;
      "xdg/waybar/tulsi-default-theme.css".source = defaultWaybarThemeCss;
      "xdg/gtk-3.0/settings.ini".text = lib.mkDefault ''
        [Settings]
        gtk-theme-name=${if light then "Mint-Y" else "Mint-Y-Dark"}
        gtk-icon-theme-name=Mint-Y
        gtk-cursor-theme-name=Adwaita
        gtk-application-prefer-dark-theme=${if light then "0" else "1"}
      '';
    };

    environment.systemPackages = [
      hyprlandLauncher
      wallpaperHelper
      pkgs.waybar
      pkgs.fuzzel
      pkgs.swaybg
      pkgs.hyprlock
      pkgs.mako
      pkgs.grim
      pkgs.slurp
      pkgs.wl-clipboard
      pkgs.brightnessctl
      pkgs.velocitty
      pkgs.pavucontrol
      pkgs.gparted
      pkgs.gnome-calculator
      pkgs.mint-themes
      pkgs.mint-y-icons
      pkgs.adwaita-icon-theme
    ]
    ++ lib.optional (cfg.browser != null) cfg.browser;

    xdg.mime.enable = true;
    xdg.mime.defaultApplications = lib.mkIf (cfg.browser != null) (
      lib.genAttrs [
        "text/html"
        "application/xhtml+xml"
        "x-scheme-handler/http"
        "x-scheme-handler/https"
      ] (_: lib.mkDefault config.ocimum.desktop.browser.desktopFile)
    );

    programs.gnome-disks.enable = lib.mkDefault true;
    programs.dconf.enable = true;

    programs.nm-applet = lib.mkIf config.networking.networkmanager.enable {
      enable = true;
      indicator = true;
    };

    services.blueman.enable = lib.mkIf config.hardware.bluetooth.enable true;

    # Password prompts for the Software Center, tulsi-adopt, GParted and others.
    systemd.user.services.tulsi-hyprland-polkit-agent = {
      description = "polkit authentication agent for the Hyprland session";
      wantedBy = [ "graphical-session.target" ];
      partOf = [ "graphical-session.target" ];
      after = [ "graphical-session.target" ];
      serviceConfig = {
        ExecStart = "${pkgs.polkit_gnome}/libexec/polkit-gnome-authentication-agent-1";
        Restart = "on-failure";
      };
    };
  };
}
