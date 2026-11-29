# ADR 0045: cast the screen to a TV with Network Displays

Status: accepted (2026-11-27). Amends ADR 0032 (the installer's "Extra software"
page) and ADR 0034 (the Featured page).

## Context

People want the computer's screen on the TV: photos, videos, a presentation.
GNOME Network Displays does that over Miracast (Wi-Fi Direct to the TV) and
Chromecast (over the home Wi-Fi). It is small (~1 MiB on Ocimum: its GTK4 and
GStreamer pieces are already there) and works on X11: when the screen-sharing
portal is missing, it grabs frames from X directly. It is GPL-3.0-or-later.

Two things stopped it on TulsiOS:

- Miracast finds TVs through Wi-Fi Direct. That needs `wpa_supplicant` built
  with Wi-Fi Display information elements (`CONFIG_WIFI_DISPLAY`), and
  NetworkManager driving it (not iwd). tulsipkgs built `wpa_supplicant`
  without it.
- The firewall blocks the TV from connecting back. Miracast's TV connects to
  the app's RTSP server on TCP 7236; Chromecast pulls the stream from an HTTP
  server on a random port. The app opens ports through firewalld, which NixOS
  doesn't have, so on NixOS it assumes there is no firewall at all.

## Decision

- **tulsipkgs:** `wpa_supplicant` is built with `CONFIG_WIFI_DISPLAY=y`, so its
  P2P device carries the Wi-Fi Display elements Network Displays looks for.
  Only `wpa_supplicant` itself rebuilds.
- **`tulsi.networkDisplays`** (`nix/modules/network-displays.nix`): on by
  itself once Network Displays is installed from the Software Center
  (`state.json`), following the `tulsi.agentGating` pattern. It opens TCP 7236
  and 7237, keeps `networking.networkmanager.wifi.backend` on
  `wpa_supplicant`, and turns Avahi (mDNS, for Chromecast discovery) on.
- **Chromecast on a fixed port:** the overlay (`nix/overlays/default.nix`)
  patches `gnome-network-displays`
  (`nix/packages/gnome-network-displays-chromecast-port.patch`) to listen on
  TCP 7237 instead of a random port, which the module opens.
- **Featured page:** a "Connectivity" section suggests Network Displays, next
  to Office, Windows programs and Everyday. The index check covers it, and it
  is free software.
- **Xournal++ on the installer's "Extra software" page** (unticked): handwritten
  notes, sketches and PDF annotation (1.3.8, GPL-2.0-or-later, ~15 MiB). Ticked,
  `xournalpp` goes into `state.json`'s packages (an ordinary Software Center
  package, removable later). It needs the TulsiOS cache (`tulsios-online`
  checks it); `extras-cache` holds it.

## Consequences

- Installing Network Displays from the Software Center is enough: the next
  rebuild opens the ports and sets up Wi-Fi and mDNS. Removing it closes the
  ports again.
- Two open TCP ports (7236, 7237) while it is installed, only reachable on the
  local network the TV is on.
- Casting still needs a TV on the same network (Chromecast) or in Wi-Fi Direct
  reach (Miracast), which no VM test can provide. The VM test runs the app in
  upstream's dummy mode (`NETWORK_DISPLAYS_DUMMY=1`), checks the ports, Avahi,
  NetworkManager and `wpa_supplicant`, and screenshots its window.

## Verification

- **Installer tests:** Xournal++ ticked lands in `state.json`; the online check
  names it without the cache and passes with it.
- **Index check:** the Featured Connectivity app exists and is free.
- **VM test `checks.network-displays`:** with the app installed, the firewall
  opens 7236/7237, Avahi and NetworkManager run with `wpa_supplicant`, and the
  app's window opens in dummy mode (screenshot); without it, the ports stay
  shut and the app is absent.
