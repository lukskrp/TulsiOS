"""Applying a palette to Hyprland 0.57+ (Wayland tiling session, ADR 0072).

- ~/.config/tulsi/hyprland-theme.lua sets active/inactive border colours;
  `hyprctl reload` applies them live.
- ~/.config/tulsi/waybar-theme.css updates Waybar's @tulsi_* colours and
  SIGUSR2 reloads Waybar in place.
- ~/.config/gtk-3.0/settings.ini updates GTK3/OTK theme, icons, and dark mode.
- ~/.config/tulsi/theme.wallpaper records the wallpaper and `tulsi-hypr-wallpaper`
  (swaybg) applies it live.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from . import run, store, xres
from .palette import Palette

HYPR_DEFAULTS = {
    "accent": "#3f8a4f",
    "inactive": "#3a423c",
    "surface": "#232724",
    "foreground": "#e6eae6",
}


def theme_conf_file() -> Path:
    return store.config_dir() / "hyprland-theme.lua"


def waybar_css_file() -> Path:
    return store.config_dir() / "waybar-theme.css"


def _hex(colour: str) -> str:
    return colour.lstrip("#")


def render_hypr_lua(accent: str, inactive: str) -> str:
    return (
        "-- Managed by tulsi-theme.\n"
        "hl.config({\n"
        "    general = {\n"
        "        col = {\n"
        f'            active_border = "rgb({_hex(accent)})",\n'
        f'            inactive_border = "rgb({_hex(inactive)})",\n'
        "        },\n"
        "    },\n"
        "})\n"
    )


def render_waybar_css(bg: str, fg: str, accent: str, muted: str) -> str:
    return (
        "/* Managed by tulsi-theme. */\n"
        f"@define-color tulsi_bg {bg};\n"
        f"@define-color tulsi_fg {fg};\n"
        f"@define-color tulsi_accent {accent};\n"
        f"@define-color tulsi_muted {muted};\n"
    )


def _reload_live() -> None:
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and run.have("hyprctl"):
        run.run("hyprctl", "reload")
    if run.have("pkill"):
        run.run("pkill", "-SIGUSR2", "waybar")


def apply(p: Palette, background: Path | None, gtk_theme: str | None = None, icon_theme: str | None = None) -> None:
    store.config_dir().mkdir(parents=True, exist_ok=True)
    theme_conf_file().write_text(render_hypr_lua(p["accent"], p["muted"]))
    waybar_css_file().write_text(
        render_waybar_css(p["dark_background"], p["foreground"], p["accent"], p["muted"])
    )
    if gtk_theme:
        xres._gtk_settings({
            "gtk-theme-name": gtk_theme,
            "gtk-icon-theme-name": icon_theme or "Mint-Y",
            "gtk-application-prefer-dark-theme": "1" if p.dark else "0",
        })
    if background:
        xres.wallpaper_file().write_text(str(background.resolve()) + "\n")
        if os.environ.get("WAYLAND_DISPLAY") and run.have("tulsi-hypr-wallpaper"):
            subprocess.Popen(
                ["tulsi-hypr-wallpaper"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
    _reload_live()


def reset() -> None:
    """Restore TulsiOS's default Hyprland and Waybar palette, GTK settings and wallpaper."""
    store.config_dir().mkdir(parents=True, exist_ok=True)
    theme_conf_file().write_text(
        render_hypr_lua(HYPR_DEFAULTS["accent"], HYPR_DEFAULTS["inactive"])
    )
    waybar_css_file().write_text(
        render_waybar_css(
            HYPR_DEFAULTS["surface"],
            HYPR_DEFAULTS["foreground"],
            HYPR_DEFAULTS["accent"],
            HYPR_DEFAULTS["inactive"],
        )
    )
    if xres.gtk_settings_file().exists():
        xres._gtk_settings(None)
    w = xres.wallpaper_file()
    if w.exists():
        w.unlink()
    if os.environ.get("WAYLAND_DISPLAY") and run.have("tulsi-hypr-wallpaper"):
        subprocess.Popen(
            ["tulsi-hypr-wallpaper"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    _reload_live()
