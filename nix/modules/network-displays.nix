# tulsi.networkDisplays: what GNOME Network Displays needs to cast the screen to a
# TV (Miracast over Wi-Fi Direct, or Chromecast), on by itself once it is installed
# from the Software Center (ADR 0045).
#
# - The TV connects back to its RTSP server on TCP 7236 (it uses firewalld to open
#   that, which NixOS doesn't have), so the port is opened here.
# - Chromecast pulls the stream from an HTTP server that upstream binds to a random
#   port (`soup_server_listen_all (..., 0, ...)` in src/cc/cc-http-server.c); the
#   overlay (nix/overlays/default.nix + the chromecast-port patch) pins it to TCP
#   7237, opened here.
# - Miracast needs wpa_supplicant with Wi-Fi Display (tulsipkgs sets
#   CONFIG_WIFI_DISPLAY) under NetworkManager, not iwd.
# - Chromecast is found over mDNS (Avahi).
{
  config,
  lib,
  ...
}:

let
  installed =
    if config.tulsi.state.enable then (lib.importJSON config.tulsi.state.file).packages or [ ] else [ ];
in
{
  options.tulsi.networkDisplays.enable = lib.mkOption {
    type = lib.types.bool;
    default = lib.elem "gnome-network-displays" installed;
    defaultText = lib.literalMD "on when Network Displays is installed (state.json)";
    description = "Firewall and Wi-Fi setup for casting the screen to TVs with GNOME Network Displays.";
  };

  config = lib.mkIf config.tulsi.networkDisplays.enable {
    # Miracast's RTSP server (7236) and Chromecast's HTTP stream (7237, pinned by
    # the overlay patch; upstream picks a random port, which a firewall can't open).
    # With TulsiOS's firewalld (ADR 0048) these are open on home networks; the
    # Wi-Fi Direct link to a TV has its own P2P-WiFi-Display zone.
    networking.firewall.allowedTCPPorts = [ 7236 7237 ];
    networking.networkmanager.wifi.backend = lib.mkDefault "wpa_supplicant";
    services.avahi = {
      enable = lib.mkDefault true;
      nssmdns4 = lib.mkDefault true;
    };
  };
}
