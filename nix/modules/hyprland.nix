# tulsi.hyprland — Hyprland as TulsiOS's native Wayland tiling session (ADR 0072).
#
# Hyprland 0.57.2 (native Lua configuration) running the real Omarchy shell
# (Quickshell: bar, dock, menus, notifications, lock, idle, OSD, polkit) with
# Omarchy's theming, plus Velocitty (TulsiOS's GTK3-O/OTK terminal), running
# natively on Wayland with XWayland support and zero XLibre X server in the
# closure. Logs in through the dual-mode Ocimum Greeter (cage on VT1).
#
# Omarchy (MIT, (c) David Heinemeier Hansson) is vendored under data/omarchy and
# adapted at build time (see data/omarchy/adapt.sh); the Hyprland keybindings and
# look follow Omarchy's defaults. TulsiOS keeps its own apps' shortcuts
# (Super+A Assistant, Super+S Software Center).
{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.tulsi.hyprland;
  light = config.tulsi.appearance == "light";

  defaultAccent = "#3f8a4f";
  defaultInactive = if light then "#b6bfb8" else "#3a423c";

  # The wallpaper the greeter uses, and the Omarchy background on first login.
  wallpaperPath = if cfg.wallpaper != null then toString cfg.wallpaper else "";

  defaultHyprlandLua = pkgs.writeText "tulsi-hyprland.lua" ''
    -- TulsiOS default Hyprland 0.57+ Lua configuration
    -- (copied to ~/.config/hypr/hyprland.lua on first login).
    -- Customise freely; the Omarchy theme switcher sets the session's colours.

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
    hl.env("OMARCHY_PATH", "/etc/omarchy")

    -- Look and feel: Omarchy's defaults (flat, no rounding, 5/10 gaps,
    -- dwindle with preserve_split and force_split) with TulsiOS's colours.
    hl.config({
        general = {
            gaps_in = 5,
            gaps_out = 10,
            border_size = 2,
            col = {
                active_border = "rgb(${lib.removePrefix "#" defaultAccent})",
                inactive_border = "rgb(${lib.removePrefix "#" defaultInactive})",
            },
            resize_on_border = true,
            extend_border_grab_area = 8,
            layout = "dwindle",
        },
        decoration = {
            rounding = 0,
            blur = {
                enabled = false,
            },
            shadow = {
                enabled = false,
            },
        },
        animations = {
            enabled = true,
        },
        dwindle = {
            preserve_split = true,
            force_split = 2,
        },
        cursor = {
            no_hardware_cursors = 2,
            hide_on_key_press = true,
            warp_on_change_workspace = 1,
        },
        misc = {
            disable_hyprland_logo = true,
            disable_splash_rendering = true,
            force_default_wallpaper = 0,
            focus_on_activate = true,
            initial_workspace_tracking = 0,
            vrr = 0,
            background_color = "rgb(${lib.removePrefix "#" cfg.background})",
        },
        input = {
            kb_layout = ${builtins.toJSON cfg.keyboardLayouts},
            kb_variant = ${builtins.toJSON cfg.keyboardVariant},
            kb_options = ${builtins.toJSON cfg.keyboardOptions},
            follow_mouse = 1,
            repeat_rate = 40,
            repeat_delay = 250,
            numlock_by_default = true,
            touchpad = {
                natural_scroll = false,
                clickfinger_behavior = true,
                scroll_factor = 0.4,
            },
        },
    })

    -- Theme: the Hyprland session uses Omarchy's theming. Read the current
    -- theme's colors.toml (written by Omarchy's theme switcher) for the border
    -- colours; Omarchy reloads Hyprland after a switch, so this re-reads.
    local home = os.getenv("HOME") or ""
    local colorsFile = io.open(home .. "/.local/state/omarchy/current/theme/colors.toml", "r")
    if colorsFile then
        local palette = {}
        for line in colorsFile:lines() do
            local key, value = line:match("^(%w+)%s*=%s*\"#(%x+)\"")
            if key then palette[key] = value end
        end
        colorsFile:close()
        if palette.accent or palette.muted then
            hl.config({
                general = {
                    col = {
                        active_border = palette.accent and ("rgb(" .. palette.accent .. ")") or nil,
                        inactive_border = palette.muted and ("rgb(" .. palette.muted .. ")") or nil,
                    },
                },
            })
        end
    end

    -- Session bootstrap: publish Wayland env to systemd/D-Bus and start graphical-session.target
    -- (which brings up Starah, the polkit agent, browser extensions and adopt watchers).
    hl.on("hyprland.start", function()
        hl.exec_cmd("${pkgs.dbus}/bin/dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE && systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE && systemctl --user start graphical-session.target")
        hl.exec_cmd("omarchy-launch-shell")
    end)

    -- Keybindings: Omarchy's defaults, adapted to TulsiOS (Super modifier).
    -- TulsiOS keeps Super+A for the Assistant and Super+S for the Software Center.
    local mainMod = "SUPER"

    -- Bind a dispatcher that this Hyprland build might not have without
    -- breaking the rest of the configuration.
    local function try_bind(chord, description, make)
        local ok, err = pcall(function()
            hl.bind(chord, make(), { description = description })
        end)
        if not ok then
            io.stderr:write("tulsi-hyprland: skipped " .. chord .. ": " .. tostring(err) .. "\n")
        end
    end

    -- Applications.
    hl.bind(mainMod .. " + Return", hl.dsp.exec_cmd("velocitty"), { description = "Terminal" })
    hl.bind(mainMod .. " + SHIFT + Return", hl.dsp.exec_cmd("xdg-open https://"), { description = "Browser" })
    hl.bind(mainMod .. " + SHIFT + F", hl.dsp.exec_cmd([[sh -c 'xdg-open "$HOME"']]), { description = "File manager" })
    hl.bind(mainMod .. " + SHIFT + N", hl.dsp.exec_cmd("ocimum-nix-editor /etc/nixos/configuration.nix"), { description = "Nix editor" })
    hl.bind(mainMod .. " + P", hl.dsp.exec_cmd("fuzzel"), { description = "Applications" })
    hl.bind(mainMod .. " + D", hl.dsp.exec_cmd("fuzzel"), { description = "Applications" })
    hl.bind(mainMod .. " + SPACE", hl.dsp.exec_cmd("omarchy-menu toggle root"), { description = "Omarchy menu" })
    hl.bind(mainMod .. " + K", hl.dsp.exec_cmd("omarchy-menu toggle learn.keybindings"), { description = "Keybindings" })
    hl.bind(mainMod .. " + ESCAPE", hl.dsp.exec_cmd("omarchy-menu toggle system"), { description = "System menu" })
    hl.bind(mainMod .. " + CTRL + T", hl.dsp.exec_cmd("omarchy-menu toggle appearance.theme"), { description = "Theme menu" })
    hl.bind(mainMod .. " + A", hl.dsp.exec_cmd("ocimum-assistant"), { description = "Assistant" })
    hl.bind(mainMod .. " + S", hl.dsp.exec_cmd("ocimum-software-center"), { description = "Software Center" })
    hl.bind(mainMod .. " + SHIFT + A", hl.dsp.exec_cmd("ocimum-software-center --page ai"), { description = "AI Agents" })

    -- Windows.
    hl.bind(mainMod .. " + Q", hl.dsp.window.close(), { description = "Close window" })
    hl.bind(mainMod .. " + W", hl.dsp.window.close(), { description = "Close window" })
    hl.bind(mainMod .. " + SHIFT + C", hl.dsp.window.close(), { description = "Close window" })
    hl.bind(mainMod .. " + T", hl.dsp.window.float({ action = "toggle" }), { description = "Toggle floating" })
    hl.bind(mainMod .. " + SHIFT + space", hl.dsp.window.float({ action = "toggle" }), { description = "Toggle floating" })
    hl.bind(mainMod .. " + F", hl.dsp.window.fullscreen(), { description = "Full screen" })
    try_bind(mainMod .. " + ALT + F", "Full width", function() return hl.dsp.window.fullscreen({ mode = "maximized" }) end)
    try_bind(mainMod .. " + J", "Toggle window split", function() return hl.dsp.layout("togglesplit") end)
    hl.bind(mainMod .. " + SHIFT + E", hl.dsp.exit(), { description = "Exit Hyprland" })

    -- Workspaces: Super+1..0, Super+Tab to cycle (Omarchy's layout).
    for i = 1, 10 do
        local key = "code:" .. tostring(i + 9)
        try_bind(mainMod .. " + " .. key, "Workspace " .. i, function() return hl.dsp.focus({ workspace = i }) end)
        try_bind(mainMod .. " + SHIFT + " .. key, "Move to workspace " .. i, function() return hl.dsp.window.move({ workspace = i }) end)
    end
    try_bind(mainMod .. " + TAB", "Next workspace", function() return hl.dsp.focus({ workspace = "m+1" }) end)
    try_bind(mainMod .. " + SHIFT + TAB", "Previous workspace", function() return hl.dsp.focus({ workspace = "m-1" }) end)

    -- The dock: Super+M sends a window there, Super+Shift+M shows or hides it.
    try_bind(mainMod .. " + M", "Minimize to the dock", function() return hl.dsp.window.move({ workspace = "special:dock", follow = false }) end)
    try_bind(mainMod .. " + SHIFT + M", "Toggle the dock", function() return hl.dsp.workspace.toggle_special("dock") end)

    -- Locking and screenshots (Omarchy's Super+Ctrl+L, plus TulsiOS's Super+L).
    hl.bind(mainMod .. " + L", hl.dsp.exec_cmd("omarchy-system-lock"), { description = "Lock" })
    hl.bind(mainMod .. " + SHIFT + L", hl.dsp.exec_cmd("omarchy-system-lock"), { description = "Lock" })
    hl.bind(mainMod .. " + CTRL + L", hl.dsp.exec_cmd("omarchy-system-lock"), { description = "Lock" })
    hl.bind(mainMod .. " + SHIFT + S", hl.dsp.exec_cmd([[sh -c 'grim -g "$(slurp)" - | wl-copy']]), { description = "Screenshot region" })
    hl.bind("Print", hl.dsp.exec_cmd("sh -c 'grim - | wl-copy'"), { description = "Screenshot screen" })

    -- Focus movement (arrow keys).
    hl.bind(mainMod .. " + left", hl.dsp.focus({ direction = "left" }))
    hl.bind(mainMod .. " + right", hl.dsp.focus({ direction = "right" }))
    hl.bind(mainMod .. " + up", hl.dsp.focus({ direction = "up" }))
    hl.bind(mainMod .. " + down", hl.dsp.focus({ direction = "down" }))

    -- Swap windows and resize.
    try_bind(mainMod .. " + SHIFT + left", "Swap window left", function() return hl.dsp.window.swap({ direction = "l" }) end)
    try_bind(mainMod .. " + SHIFT + right", "Swap window right", function() return hl.dsp.window.swap({ direction = "r" }) end)
    try_bind(mainMod .. " + SHIFT + up", "Swap window up", function() return hl.dsp.window.swap({ direction = "u" }) end)
    try_bind(mainMod .. " + SHIFT + down", "Swap window down", function() return hl.dsp.window.swap({ direction = "d" }) end)
    try_bind(mainMod .. " + code:20", "Expand window left", function() return hl.dsp.window.resize({ x = -100, y = 0, relative = true }) end)
    try_bind(mainMod .. " + code:21", "Shrink window left", function() return hl.dsp.window.resize({ x = 100, y = 0, relative = true }) end)
    try_bind(mainMod .. " + SHIFT + code:20", "Shrink window up", function() return hl.dsp.window.resize({ x = 0, y = -100, relative = true }) end)
    try_bind(mainMod .. " + SHIFT + code:21", "Expand window down", function() return hl.dsp.window.resize({ x = 0, y = 100, relative = true }) end)

    -- Mouse move/resize with Super.
    hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(), { mouse = true })
    hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

    -- Media, volume & brightness keys.
    hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+"), { locked = true, repeating = true })
    hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"), { locked = true, repeating = true })
    hl.bind("XF86AudioMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"), { locked = true })
    hl.bind("XF86AudioMicMute", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"), { locked = true })
    hl.bind("XF86AudioPlay", hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
    hl.bind("XF86AudioNext", hl.dsp.exec_cmd("playerctl next"), { locked = true })
    hl.bind("XF86AudioPrev", hl.dsp.exec_cmd("playerctl previous"), { locked = true })
    hl.bind("XF86MonBrightnessUp", hl.dsp.exec_cmd("brightnessctl set 5%+"), { locked = true, repeating = true })
    hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("brightnessctl set 5%-"), { locked = true, repeating = true })
  '';

  # The vendored Omarchy tree (shell, bin, config, default templates), MIT,
  # adapted for TulsiOS. /etc/omarchy is what OMARCHY_PATH points at.
  # Its scripts are copied and their shebangs rewritten for NixOS
  # (#!/bin/bash, #!/usr/bin/perl and the like do not exist there).
  omarchyTree = pkgs.runCommand "omarchy-tree" { nativeBuildInputs = with pkgs; [ perl python3 imagemagick ]; } ''
    cp -a ${../../data/omarchy} $out
    chmod -R u+w $out
    # The Omarchy themes TulsiOS already integrates (colors.toml palettes) are
    # what Omarchy's own theme engine, switcher and menu read.
    cp -a ${../../apps/ocimum-themes/themes} $out/themes
    chmod -R u+w $out/themes
    # The theme picker lists only themes with a preview; ours are palette-only,
    # so draw a small desktop mock from each palette.
    for t in $out/themes/*/; do
      [ -e "$t/preview.png" ] && continue
      bg=$(sed -n 's/^background = "\(.*\)"/\1/p' "$t/colors.toml")
      fg=$(sed -n 's/^foreground = "\(.*\)"/\1/p' "$t/colors.toml")
      ac=$(sed -n 's/^accent = "\(.*\)"/\1/p' "$t/colors.toml")
      mu=$(sed -n 's/^muted = "\(.*\)"/\1/p' "$t/colors.toml")
      magick -size 480x300 xc:"$bg" \
        -fill "$ac" -draw "rectangle 0,0 480,22" \
        -fill "$mu" -draw "rectangle 12,4 60,18" \
        -fill "$fg" -draw "rectangle 90,4 150,18" \
        -fill "$mu" -draw "rectangle 160,4 220,18" \
        -fill "$fg" -draw "roundrectangle 40,60 440,250 10,10" \
        -fill "$bg" -draw "rectangle 60,85 250,95" \
        -fill "$mu" -draw "rectangle 60,110 400,118" \
        -fill "$ac" -draw "rectangle 60,140 180,180" \
        "$t/preview.png"
    done
    bash $out/adapt.sh $out ${pkgs.python3}/bin/python3
    patchShebangs $out
  '';

  # Every omarchy-* command on PATH, from the vendored bin/ directory.
  omarchyBin = pkgs.runCommand "omarchy-bin" { } ''
    mkdir -p $out/bin
    for f in ${omarchyTree}/bin/*; do
      ln -s "$f" "$out/bin/$(basename "$f")"
    done
  '';

  # Seed the user-editable Hyprland config and Omarchy's default theme state on
  # first login, before handing off to start-hyprland.
  hyprlandLauncher = pkgs.writeShellScriptBin "tulsi-hyprland-session" ''
    set -eu
    mkdir -p "$HOME/.config/hypr" "$HOME/.local/state/omarchy/current/theme"
    if [ ! -f "$HOME/.config/hypr/hyprland.lua" ]; then
      cp /etc/tulsi/hyprland.lua "$HOME/.config/hypr/hyprland.lua"
      chmod u+w "$HOME/.config/hypr/hyprland.lua"
    fi
    if [ ! -f "$HOME/.local/state/omarchy/current/theme/colors.toml" ]; then
      cp ${omarchyTree}/themes/tulsi-leaf/colors.toml "$HOME/.local/state/omarchy/current/theme/colors.toml"
      echo tulsi-leaf > "$HOME/.local/state/omarchy/current/theme.name"
    fi
    if [ ! -e "$HOME/.local/state/omarchy/current/background" ] && [ -n "${wallpaperPath}" ]; then
      ln -sf "${wallpaperPath}" "$HOME/.local/state/omarchy/current/background"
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

    keyboardLayouts = lib.mkOption {
      type = lib.types.str;
      default = "us";
      example = "us,de";
      description = "XKB keyboard layout(s), comma-separated (Hyprland's input:kb_layout). With more than one, Left Alt + Right Alt switches between them.";
    };

    keyboardVariant = lib.mkOption {
      type = lib.types.str;
      default = "";
      example = "intl";
      description = "XKB variant(s) for the layouts above, paired by position (Hyprland's input:kb_variant).";
    };

    keyboardOptions = lib.mkOption {
      type = lib.types.str;
      default = "grp:alts_toggle";
      example = "grp:alts_toggle,caps:escape";
      description = "XKB options (Hyprland's input:kb_options). grp:alts_toggle makes Left Alt + Right Alt switch layouts, as on Omarchy.";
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

    # PAM services for the Omarchy shell's lock screen.
    security.pam.services.omarchy-lock-password = { };
    security.pam.services.omarchy-lock-fingerprint = { };

    ocimum.greeter.wallpaper = lib.mkDefault cfg.wallpaper;

    environment.etc = {
      "omarchy".source = omarchyTree;
      "tulsi/hyprland.lua".source = defaultHyprlandLua;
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
      omarchyBin
      pkgs.quickshell
      pkgs.socat
      pkgs.inotify-tools
      pkgs.jq
      pkgs.glib
      pkgs.gsettings-desktop-schemas
      pkgs.imagemagick
      pkgs.fuzzel
      pkgs.grim
      pkgs.slurp
      pkgs.wl-clipboard
      pkgs.brightnessctl
      pkgs.playerctl
      pkgs.libnotify
      pkgs.xdg-utils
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

    # Omarchy's icon font draws its logo in generated theme backgrounds.
    fonts.packages = [
      (pkgs.runCommand "omarchy-font" { } ''
        mkdir -p $out/share/fonts/truetype
        cp ${omarchyTree}/default/fonts/omarchy/*.ttf $out/share/fonts/truetype/
      '')
    ];
  };
}
