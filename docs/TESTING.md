# Testing TulsiOS by hand

The automated checks (`nix flake check`, 62 of them) all run in VMs. This page
covers what they can't: real hardware, the Calamares installer as a person uses it,
and upgrades over the network. For 1.0, at least 8 machines in the matrix must pass
on all three desktops (ROADMAP: Road to 1.0).

## How to report a result

- **Coverage:** one row per machine in the matrix, with a cell per desktop.
- **Results:** ✅ passes, ⚠️ works with a problem (link the issue), ❌ fails (link the issue),
  – not tried.
- **Details:** note the release (e.g. `0.2.0`), the date, and the hardware details that
  matter: CPU, GPU, Wi-Fi and Bluetooth chip (`lspci -nn`, `lsusb`), and the firmware mode
  (UEFI or BIOS).

## Hardware matrix

| # | Machine | CPU / GPU | Wi-Fi / Bluetooth | Firmware | Release | Ocimum | dwm | SonicDE | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Intel desktop | | | UEFI | | | | | |
| 2 | AMD desktop | | | UEFI | | | | | |
| 3 | NVIDIA desktop | | | UEFI | | | | | |
| 4 | Laptop (Intel) | | | UEFI | | | | | |
| 5 | Laptop (AMD) | | | UEFI | | | | | |
| 6 | Laptop with Broadcom or Realtek Wi-Fi | | | UEFI | | | | | |
| 7 | HiDPI screen | | | UEFI | | | | | |
| 8 | Old BIOS-only machine | | | BIOS | | | | | |
| 9 | Hyper-V Gen 2 | | – | UEFI | | | | | |
| 10 | QEMU (BIOS and UEFI) | | – | both | | | | | |

## Hand-install checklist

Do it per machine and per desktop. SonicDE needs a network connection during installation.

### Live session and installer
- [ ] **Boot:** the ISO boots from a USB stick written with the USB Sticks app or
      `dd`, in UEFI (and BIOS where the machine has it).
- [ ] **Live session:** the display, keyboard, mouse/touchpad and Wi-Fi work.
- [ ] **The installer:**
  - [ ] Language, keyboard and time zone are picked correctly.
  - [ ] Partitioning works: erase disk, alongside another OS, manual, and encrypted (LUKS).
  - [ ] The Media page (codecs) and the Extra software page are shown, with their
        download sizes.
  - [ ] Installing offline finishes (no network) for Ocimum and dwm.
  - [ ] Installing online finishes, with at least one extra ticked.
- [ ] **First boot:** the boot menu, the greeter, logging in, and the Welcome window.

### Hardware in the installed system
- [ ] **Graphics:** the right driver. For NVIDIA, the Drivers app offers it, and a trial
      boot keeps or reverts it.
- [ ] **Secure Boot** (ADR 0063): Drivers → Secure Boot on, Keep, Restart into Firmware
      Settings, clear the keys and enable Secure Boot; TulsiOS enrolls its keys and
      `bootctl status` says "enabled (user)"; Windows still starts (dual boot), and
      BitLocker asks for its recovery key once.
- [ ] **Displays:** an external monitor (hot-plug and mirror/extend); HiDPI scaling is
      readable.
- [ ] **Wi-Fi:** connect, reconnect after suspend, and the Home/Public firewall prompt.
- [ ] **Bluetooth:** pair headphones (music, then the headset microphone in a call), a
      mouse and a keyboard; the battery level is shown.
- [ ] **Sound:** speakers, headphone jack (switching when plugged in), HDMI audio,
      microphone, volume and mute keys.
- [ ] **Laptops:**
  - [ ] Suspend and resume (lid and menu).
  - [ ] With "Compressed memory (zram)" picked on the installer's Memory page, `swapon --show` lists `/dev/zram0` (half the RAM) before any swap partition; with the default, no zram.
  - [ ] Brightness keys.
  - [ ] Battery shown.
  - [ ] Touchpad tap and two-finger scroll.
  - [ ] Webcam.
- [ ] **Printing and scanning:** a USB or network printer prints, and a scanner scans.
- [ ] **USB:** a stick mounts, the USB Sticks app writes an ISO, and Backup to a USB
      drive works.

### Everyday use
- [ ] **Software Center:** install and remove an app, then `tulsi undo`.
- [ ] **Media:** a video and music play (codecs), and the default apps open PDFs, pictures
      and archives.
- [ ] **Desktop:** the theme switches and undo restores it; Night Light works (Ocimum).
- [ ] **Programs:** a Windows program in Bottles, and an AppImage with Run Anyway.
- [ ] **Updates:** the Update Manager shows the release and older versions.

## Upgrade checklist

Run it per release, starting from a machine installed with the previous release.
- [ ] **Offered:** the upgrade is offered (Software Center → Updates, or
      `tulsi upgrade --check`).
- [ ] **Applied:** `tulsi upgrade` finishes over the network; after a reboot, the new
      version shows (`tulsi upgrade --check` prints it first).
- [ ] **Kept:** your files, the apps you installed, your theme and your settings are still
      there.
- [ ] **Undone:** `tulsi undo` returns to the previous release, and it boots.

## Reporting a problem

- **Where:** open an issue on GitHub (lukskrp/TulsiOS).
- **Include:** the matrix row, the checklist item, what happened, and if possible
  the output of `journalctl -b -p warning`, `lspci -nn` and `lsusb`. Screenshots help for
  the installer and greeter.
