# Sharing files and networks

## LocalSend: files between your devices

**LocalSend** sends files, photos and text between devices on the same network:
phones and computers, Android, iPhone, Windows, macOS and Linux. It needs no account
and no internet. TulsiOS comes with it; find it in the app menu.

1. Install LocalSend on the other device too, from its app store or
   [localsend.org](https://localsend.org).
2. Open LocalSend on both. They find each other on their own.
3. Choose **Send**, pick files, and pick the other device. The other device asks
   whether to accept them.

TulsiOS opens the ports LocalSend needs (53317) in its firewall, so other devices
can find yours. To turn LocalSend off entirely, add
`programs.localsend.enable = false;` with `tulsi config`.

## Tailscale: your devices as one private network

[Tailscale](https://tailscale.com) connects your computers and phones into a private
network, wherever they are, so you can reach one from another. It isn't installed by
default: install **Tailscale** from the Software Center (System & Utilities), which
also starts its service. Then sign in, in a terminal:

```sh
sudo tailscale up                # prints a link: open it and sign in
tailscale status                 # your devices
```

Your Tailscale network counts as a **Home** network for the firewall, since it is
only your own devices: LocalSend and the like work across it. Removing Tailscale in
the Software Center (or `tulsi undo`) takes it all back. From a terminal,
`tulsi service enable tailscale` does the same as installing it.

## LibreOffice

The installer can download **LibreOffice** while it installs TulsiOS: tick it on the
"Extra software" page. You can also install it any time from the Software Center.

LibreOffice is free, made by The Document Foundation and thousands of volunteers. If
you use it, consider supporting them: <https://www.libreoffice.org/donate/>. The
Software Center links that page next to LibreOffice too.

## On the TV: Network Displays

Install **Network Displays** from the Software Center (on its Featured page, under
Connectivity) to show this screen on a TV, over Miracast or Chromecast.

1. Put the TV ready to receive: its screen-sharing / screen-mirroring input.
2. Open Network Displays and pick the TV. The TV connects back to this computer,
   so keep it on the same home Wi-Fi (Chromecast) or nearby (Miracast).

TulsiOS opens what casting needs once the app is installed: the firewall ports
(7236, 7237), Wi-Fi through `wpa_supplicant`, and discovery over the local
network. Removing the app closes the ports again.

Casting over Wi-Fi (Chromecast, or a TV on the same network) works on networks
you marked **Home** in the [Firewall](firewall.html); on a **Public** one the TV
can't connect back. Miracast's direct Wi-Fi link to the TV has its own firewall
zone and works either way.
