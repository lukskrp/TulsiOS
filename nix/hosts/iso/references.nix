# The ISO's offline reference installs (see nix/lib/reference-system.nix):
# Ocimum Desktop (Wayland, default), Hyprland (Wayland tiling), dwm (X11) and
# SonicDE (X11), covering both UEFI and BIOS boot loaders between them. Only
# COSMIC and KDE Plasma 6 install online from the TulsiOS cache (ADR 0072).
{
  self,
  testing ? false,
}:
map (r: import ../../lib/reference-system.nix ({ inherit self testing; } // r)) [
  {
    desktop = "ocimum";
    boot = "uefi";
  }
  {
    desktop = "hyprland";
    boot = "bios";
  }
  {
    desktop = "dwm";
    boot = "bios";
  }
  {
    desktop = "sonic";
    boot = "uefi";
  }
  # "GTK only" (ADR 0065, 0067): the Qt-free firewalld, hplip and Brave,
  # shared with Hyprland's GTK-only install too.
  {
    desktop = "ocimum";
    boot = "uefi";
    toolkitOnly = true;
  }
]
