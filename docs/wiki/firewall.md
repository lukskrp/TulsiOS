# Firewall

TulsiOS's firewall decides what other devices on your networks can reach on this
computer. It is on from the start. Open **Firewall** from the app menu
(Settings) to see and change it.

## Home and public networks

Each network you join is either **Home** or **Public**:

- **Home**, for networks you trust: your devices can use LocalSend, find your
  printers and scanners, and cast to a TV, and reach the apps you allow.
- **Public**, for a café's, hotel's, airport's or school's Wi-Fi: nothing on the
  network can reach this computer. You can still browse and use everything as usual.

The first time you connect to a network, TulsiOS asks: **Do you trust this
network?** Choose **Home** for your own home or work network, **Public** for
anything shared. TulsiOS remembers the answer for that network. Until you answer
(or if you close the question), the network is Public.

To change it later, open **Firewall** and pick Home or Public under **Your
networks**.

## Allowing an app or a port

Some apps need other devices to reach them: KDE Connect for your phone, Syncthing,
Steam Remote Play, a game or web server you run.

- **Allow an App…** lists them by name. Tick **Also on public networks** only if you
  need it there too.
- **Allow a Port…** is for anything else: a name, the port (for example `8080`,
  or `27015/udp`), and where it applies.

To stop allowing something, click **−** next to it. Every change is in the
Software Center's **History**, where you can undo it.

The list also shows what TulsiOS itself opened on home networks, and why.

## Turning it off

The switch at the top turns the firewall off. Then anything on your networks can
reach every app on this computer that listens for connections. It warns you first,
and you can turn it back on or undo it in History.

## Advanced

**Advanced…** opens **firewall-config**, firewalld's own window with zones, services
and rules. TulsiOS's profiles are the `home` and `public` zones. Changes you make
there aren't in History, and TulsiOS's own zones can't be saved there; prefer the
Firewall app for anything it can do.

In a terminal:

```sh
tulsi-firewall status
tulsi-firewall allow 8080
tulsi-firewall allow-app kdeconnect --everywhere
tulsi-firewall remove 8080
tulsi-firewall profile "Café Wi-Fi" public
```
