#!/bin/bash
# TulsiOS adaptations applied to the vendored Omarchy tree at build time.
# The tree under data/omarchy is kept as close to upstream as possible; every
# TulsiOS-specific change lives here so an Omarchy update stays a simple copy.
set -eu
root=${1:?usage: adapt.sh <tree>}
py=${2:-python3}

# Omarchy hardcodes Arch's /usr/bin/python3 in a few helper spawns.
# NixOS has no /usr/bin/python3: use the interpreter from PATH (or the store).
grep -rl '/usr/bin/python3' "$root" 2>/dev/null | while read -r f; do
  sed -i "s#/usr/bin/python3#${py}#g" "$f"
  echo "adapted python path: ${f#"$root"/}"
done

# Browser policies are part of the NixOS system configuration, not a runtime
# sudo write into /etc; the theme's browser retint has nothing to do here.
f="$root/bin/omarchy-theme-set-browser"
if [ -f "$f" ] && ! grep -q 'TulsiOS: browser policy' "$f"; then
  sed -i '1a # TulsiOS: browser policy is part of the NixOS system configuration.\nexit 0' "$f"
  echo "adapted browser retint: bin/omarchy-theme-set-browser"
fi

# Software through the Software Center, declarative settings out of the menu.
if [ -f "$root/default/omarchy/omarchy-menu.jsonc" ]; then
  "$py" "$root/menu-port.py" "$root/default/omarchy/omarchy-menu.jsonc"
fi
