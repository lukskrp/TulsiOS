#!/usr/bin/env python3
"""TulsiOS port of Omarchy's menu entries (data/omarchy/adapt.sh runs it).

Omarchy's menu installs and removes software with pacman and updates the
system with pacman, and its setup rows change the machine with sudo. On
TulsiOS software comes from the Software Center and the system is declared in
Nix. So, for the Hyprland (Omarchy-style) session:

- anything that installs software opens the Software Center;
- anything that removes software opens its installed page;
- updating the system opens its updates page;
- Omarchy's release plumbing, and rows that would rewrite the NixOS system
  (channels, preinstalls, firmware, config refreshes, PAM/sudo/session
  security, DNS, extra fonts, region editions) are hidden;
- Windows VM rows open TulsiOS's Windows Box, and Log out exits Hyprland.

The JSONC is one entry per line; each line is parsed and re-written on its
own, so comments, order and every untouched entry stay as they are.
"""
import json
import re
import sys

SOFTWARE_CENTER = "ocimum-software-center"
INSTALLED_PAGE = "ocimum-software-center --page installed"
UPDATES_PAGE = "ocimum-software-center --upgrade"

INSTALL_PREFIXES = (
    "omarchy-pkg-install",
    "omarchy-pkg-add",
    "omarchy-pkg-aur-install",
    "omarchy-install-",
    "omarchy-tui-install",
    "omarchy-webapp-install",
    "omarchy-games-vibes-install",
    "omarchy-games-retro-install",
)

REMOVE_PREFIXES = (
    "omarchy-pkg-remove",
    "omarchy-remove-",
    "omarchy-tui-remove",
    "omarchy-webapp-remove",
    "omarchy-games-vibes-remove",
)

# Rows that make no sense on TulsiOS (hidden with `when: false`).
HIDE_EXACT = {
    "update.themes",
    "update.icons",
    "update.games",
    "update.firmware",
    "update.time",
    "update.password",
    "install.preinstalls",
    "remove.preinstalls",
    "remove.factory-reset",
    "system.tiny",
    "system.snapshots.restore",
    "install.phone",
    "remove.phone",
    "setup.network.hostname",
}

HIDE_PREFIXES = (
    "update.channel.",
    "update.config.",
    "install.style.font.",
    "setup.security.",
    "setup.network.dns.",
    "setup.region.edition.",
)

# Rows with a TulsiOS counterpart.
OVERRIDES = {
    "update.omarchy": {"action": UPDATES_PAGE},
    "system.logout": {"action": "hyprctl dispatch exit"},
    "install.windows": {"action": "tulsi-windows-box"},
    "remove.windows": {"action": "tulsi-windows-box"},
}


def adapt(key, action):
    if key in HIDE_EXACT or key.startswith(HIDE_PREFIXES):
        return {"when": "false"}
    if key in OVERRIDES:
        return OVERRIDES[key]
    if any(prefix in action for prefix in INSTALL_PREFIXES):
        return {"action": SOFTWARE_CENTER}
    if any(prefix in action for prefix in REMOVE_PREFIXES):
        return {"action": INSTALLED_PAGE}
    return {}


def main(path):
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    changed = 0
    for i, line in enumerate(lines):
        m = re.match(r'^(\s*)"([^"]+)": (\{.*\}),\s*$', line)
        if not m:
            continue
        indent, key, raw = m.groups()
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        new = dict(entry)
        new.update(adapt(key, entry.get("action", "")))
        if new != entry:
            lines[i] = (
                indent
                + json.dumps(key, ensure_ascii=False)
                + ": "
                + json.dumps(new, ensure_ascii=False, separators=(",", ":"))
                + ","
            )
            changed += 1
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))
    print("menu-port: %d entries adapted" % changed)


if __name__ == "__main__":
    main(sys.argv[1])
