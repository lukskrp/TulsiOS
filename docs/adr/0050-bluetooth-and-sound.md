# ADR 0050: Bluetooth and sound

Status: accepted (2026-11-29).

## Context

- **What installs already had** (`nix/hosts/desktop`):
  - BlueZ (`hardware.bluetooth`);
  - PipeWire with ALSA and PulseAudio compatibility, WirePlumber as its session manager,
    and rtkit;
  - `hardware.enableRedistributableFirmware` (ADR 0029's drivers), which brings
    linux-firmware (Intel, Realtek, MediaTek and Qualcomm Bluetooth/Wi-Fi), `sof-firmware`
    (most Intel laptops' sound since 2019) and `alsa-firmware`.
- **Ocimum** got Blueman from nixpkgs' Cinnamon module (Linux Mint's own Bluetooth
  manager since Mint 21), plus Cinnamon's sound applet and settings page.
- **SonicDE** has BlueDevil and plasma-pa (ADR 0020).
- **dwm** had nothing: no Bluetooth manager, no volume icon or mixer, and the keyboard's
  volume keys did nothing.
- **No check** covered either.

## Decision

- **Backend: BlueZ + PipeWire/WirePlumber, unchanged.** They're the standard on every
  current desktop distribution.
  - WirePlumber's bluez5 monitor handles Bluetooth audio by itself: A2DP with SBC, AAC,
    LDAC and aptX, and headset profiles with mSBC. No PulseAudio modules are needed.
  - Apps written for PulseAudio talk to pipewire-pulse; JACK apps use PipeWire's JACK
    libraries.
- **One module, `tulsi.bluetoothSound`** (`nix/modules/bluetooth-sound.nix`): what
  `nix/hosts/desktop` had inline, so tests get the same settings. Installed machines
  turn it on.
- **BlueZ settings for every desktop:**
  - `Experimental = true`: the battery level of headsets, mice and keyboards (BlueZ's
    battery provider), shown by Blueman, BlueDevil and PipeWire.
  - `FastConnectable = true`: paired headsets reconnect faster, at a little more idle
    power, as on Mint and Fedora.
  - `powerOnBoot` stays on, so a paired keyboard works at the greeter.
- **The GUI is each desktop's own, so no second toolkit:**

  | Desktop | Bluetooth | Volume | Mixer |
  | --- | --- | --- | --- |
  | Ocimum | Blueman (tray, Cinnamon module) | Cinnamon sound applet | Settings → Sound |
  | SonicDE | BlueDevil | plasma-pa | plasma-pa |
  | dwm | Blueman (XEmbed tray) | pasystray (XEmbed tray) | pavucontrol |

  - **dwm:** Blueman, pasystray and pavucontrol are all GTK 3, the same libraries the
    session already has. pwvucontrol and GNOME's settings were left out: they'd bring
    GTK 4 and libadwaita for one window.
  - **dwm's volume keys** (`data/dwm/config.h`): XF86AudioRaiseVolume/LowerVolume (5%
    steps, capped at 100%), Mute and MicMute, through `wpctl`.

## Not covered

- **Broadcom Bluetooth blobs** (`broadcom-bt-firmware`, only in `enableAllFirmware`, not
  redistributable). Some older Broadcom USB adapters need them; the Drivers app could
  offer them like its Wi-Fi drivers.
- **Pro audio** (low latency, JACK sessions): PipeWire already runs JACK apps, but there's
  no tuning, no realtime kernel, and no GUI for quantum or rate.
- **Test coverage:** `checks.bluetooth-audio` runs on dwm and Ocimum with the install
  defaults. VMs have neither a Bluetooth controller nor a sound card, so it checks the
  plumbing (bluetoothd with these settings, PipeWire/WirePlumber/pipewire-pulse in the
  session, Blueman's applet, dwm's tray and volume keys on a null sink), not pairing or
  playback.
