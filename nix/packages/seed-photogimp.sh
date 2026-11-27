#!/bin/sh
# Seed PhotoGIMP into GIMP's user config on first launch (TulsiOS).
# Upstream's install.sh copies its .config/GIMP/3.0 set into the config dir
# GIMP itself reports; here the wrapper runs this before GIMP starts, so a
# fresh config already looks like Photoshop. Afterwards a marker file stops
# it, so a person's own layout is never touched again.
set -eu
cfg="${XDG_CONFIG_HOME:-$HOME/.config}/GIMP/@APPVERSION@"
marker="$cfg/.photogimp-tulsi"
if [ ! -f "$marker" ]; then
  src="${0%/*}/config"
  mkdir -p "$cfg"
  if [ -n "$(ls -A "$cfg" 2>/dev/null)" ]; then
    bk="$(dirname "$cfg")/GIMP-backup-$(date +%Y%m%d-%H%M%S)"
    mkdir -p "$bk"
    cp -a "$cfg" "$bk/"
    chmod -R u+rwX "$bk"
  fi
  cp -a "$src"/. "$cfg"/
  # The seed ships from the read-only store; GIMP must be able to write its
  # own config (it saves settings on exit).
  chmod -R u+rwX "$cfg"
  touch "$marker"
fi
