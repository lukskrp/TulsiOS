# ADR 0048: firewalld and the Firewall app

Status: accepted (2026-11-28).

## Context

- TulsiOS had NixOS's own firewall (iptables or nftables rules from
  `networking.firewall.*`), with nothing to see or change it in the desktop. Opening
  a port meant a `tulsi config` edit.
- A café's Wi-Fi and the home network were treated alike. Every port TulsiOS's
  features open (LocalSend, printers, casting) was open on both.
- Apps written for Fedora expect **firewalld** and its D-Bus interface, including
  GNOME Network Displays (ADR 0045) and NetworkManager's per-connection zones.
  Without it, they assume there's no firewall.

The candidates for a firewall GUI:

| Option | Why not (or why) |
| --- | --- |
| UFW + GUFW (Mint's) | Not packaged; no NixOS module; would fight NixOS's own firewall rules. |
| Cockpit (packaged, `services.cockpit`) | A web console at https://localhost:9090: certificate warning, login, a listening service; zone-centric; changes outside History. Fine as an optional admin tool, not as the desktop's firewall GUI. |
| firewall-config (firewalld's GTK 3 window) | Native, complete, but a power-user tool (zones, services, rich rules), and its changes are outside History. |
| An own simple app | GUFW's simplicity, saved the TulsiOS way. **Chosen**, with firewall-config for advanced use. |

## Decision

- **firewalld everywhere** (`nix/modules/firewall.nix`, `tulsi.firewall`, on with
  every TulsiOS desktop, off on the live installer):
  - `networking.firewall.backend = "firewalld"` with nftables. Everything TulsiOS
    opens with `networking.firewall.allowed*` keeps working.
  - firewalld is built with its GUI, so firewall-config is there.
- **Two profiles**, as firewalld zones declared in Nix:
  - **home**: what TulsiOS's features need, plus the person's rules for home.
  - **public** (the default zone): nothing reaches the computer except DHCPv6 and
    mDNS answers, plus the person's rules for public networks.
  - **New networks are public until the person says otherwise, and they're asked,
    as Windows does.** The first time a network connects, the Firewall prompt (a
    login watcher, `tulsi-firewall-app --watch-networks`) asks: "Do you trust
    *network*?", Home or Public. The answer is the NetworkManager connection's zone.
    Closing the prompt leaves the network public, and it isn't asked about again.
    This replaced an earlier "home by default", which left a café's Wi-Fi as open as
    home until someone marked it.
  - Network Displays' `P2P-WiFi-Display` zone is declared too, so it's there before
    it's first used.
- **The Firewall app** (`apps/tulsi-firewall`, `tulsi-firewall-app`) and
  **`tulsi-firewall`** (the same changes from a terminal, for agents). Following the
  Drivers app (ADR 0029):
  - **On/Off and the person's rules** (allow an app by firewalld service name, or a
    port, on home networks or everywhere) are a marked block of `tulsi.firewall.*`
    settings in configuration.nix, applied with `tulsi config apply --summary`. So
    they're in History, undoable, and asked about by Starah when an agent makes them.
  - **A network's profile** is its NetworkManager connection's zone (per-network
    data, like the Wi-Fi password), changed with nmcli and applied at once.
  - **What TulsiOS opened** is listed read-only with the reason. **Advanced…** opens
    firewall-config.

## Consequences

- On public networks, LocalSend, printer sharing and casting aren't reachable,
  which is the point. The app says so next to each network.
- Each new network costs one click (Home) before LocalSend, printer discovery and
  casting work on it. After this update the home network is asked about once too.
- Changes made in firewall-config or with `firewall-cmd --permanent` are outside
  configuration.nix. NixOS's zone files under /etc/firewalld are read-only links,
  so permanent edits to TulsiOS's zones can't be saved there; the wiki and the
  skill point to the Firewall app instead.
- Turning the firewall off is one switch, with a warning and History to undo it.
- `checks.firewall` proves it:
  - default zone public;
  - LocalSend open in home only;
  - a person's rule unreachable from another machine while the network is
    unclassified, reachable once `tulsi-firewall profile` marks it home, and not
    once it's public;
  - the prompt appears at login for an unclassified network;
  - both windows start (screenshots).
