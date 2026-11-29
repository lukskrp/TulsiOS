# Bluetooth and sound

Bluetooth and sound work out of the box: no driver download needed for most
computers, headsets, speakers, mice and keyboards.

## Pairing a Bluetooth device

Put the device in pairing mode (usually by holding its power or Bluetooth button),
then:

- **Ocimum Desktop:** click the Bluetooth icon in the panel's tray (or open
  **Bluetooth Manager** from the menu), choose **Search**, then right-click the
  device → **Pair**.
- **SonicDE:** click the Bluetooth icon in the panel → **Add New Device**.
- **dwm:** click the Bluetooth icon in the bar's tray → **Set up New Device…**, or
  run `blueman-manager`.

Paired devices reconnect on their own when they're turned on. A paired keyboard
also works at the login screen.

**Battery level:** headsets, mice and keyboards that report it show it in the
Bluetooth manager, and in the sound settings for headsets.

## Choosing where sound plays

- **Ocimum Desktop:** click the speaker icon in the panel. It lists outputs
  (speakers, headphones, HDMI, Bluetooth headsets) and each app's volume.
  **System Settings → Sound** has the rest.
- **SonicDE:** click the speaker icon in the panel.
- **dwm:** use the keyboard's volume and mute keys, or the speaker icon in the
  tray: scroll to change the volume, middle-click to mute, click for outputs. Its
  menu opens **Volume Control** (pavucontrol), the full mixer.

## A headset's microphone

Bluetooth headsets have two modes: good-quality music playback (A2DP) and
headset mode with the microphone (lower quality). Calls switch to headset mode on
their own in most apps. To choose by hand: in **Volume Control** (dwm, or
`pavucontrol` anywhere) → **Configuration**, or in the Bluetooth manager →
right-click the device → **Audio Profile**.

## If something doesn't work

- **No Bluetooth at all:** check that Bluetooth isn't switched off with a key or
  in the BIOS, and look in **Drivers**. A few older Broadcom USB adapters need a
  driver that can't be included by default.
- **No sound:** check the output in the speaker menu: HDMI or a Bluetooth headset
  may have taken over. Plugging in headphones switches to them.
- In a terminal: `wpctl status` lists outputs, inputs and what's playing;
  `bluetoothctl` pairs devices without a window.
