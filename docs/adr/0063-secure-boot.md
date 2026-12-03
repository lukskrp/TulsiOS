# ADR 0063: Secure Boot with the computer's own keys

Status: accepted (2026-12-03).

## Context

- **TulsiOS doesn't start with Secure Boot on.** The ISO and installed machines are
  unsigned; ADR 0016 and the ISO's README say to turn Secure Boot off. The 1.0 exit
  criteria ask for "Secure Boot supported, or documented as off".
- **No NixOS install is Secure Boot ready out of the box.** People set it up
  themselves, with Lanzaboote (nix-community, outside nixpkgs) or Limine's
  `secureBoot` option, making their own keys with `sbctl` and enrolling them in the
  firmware.
- **The way Ubuntu and Fedora do it doesn't fit TulsiOS.** They ship a **shim** that
  Microsoft signs with its UEFI CA (the 2011 CA expired in June 2026; new signatures
  use the 2023 CA) after the public shim-review board accepts it. The shim carries the
  distribution's key, and that key signs the boot loader, every kernel and every
  module. For TulsiOS:
  - every machine builds its own boot files: each rebuild makes a new initrd, Drivers
    builds NVIDIA's modules, Recipes build local packages. A vendor key can only sign
    what the vendor's own servers built, so the key would have to be on every machine,
    which defeats the point;
  - the review expects an organisation with the key in a hardware security module, a
    security-response process and SBAT revocations. That is not a one-person project
    before 1.0.
- **Lanzaboote 1.2** (2026-09) can make the keys and have systemd-boot enroll them by
  itself when the firmware is in Setup Mode, with Microsoft's keys included.

## Decision

- **Own keys, opt-in, from Drivers.** Secure Boot is off unless the person turns it on.
  It's ready out of the box: `tulsi.secureBoot` (`nix/modules/secure-boot.nix`) is in
  every TulsiOS system, and Drivers has a **Secure Boot** section.
- **Lanzaboote** (flake input, pinned to a release) replaces systemd-boot when it's on.
  It keeps systemd-boot's menu and writes signed entries. Only UEFI installs with
  systemd-boot qualify; GRUB installs are told why not.
- **The steps, each shown in Drivers:**
  1. **Turn it on** (Drivers asks first, naming BitLocker). Like a driver, the change
     takes effect at the next restart, on trial: the system before stays the default,
     and the new one starts once. That start makes the keys (`/var/lib/sbctl`).
  2. **Keep it.** Only then are the keys put on the EFI partition for enrolling (PK,
     KEK and db with Microsoft's keys), and everything there is signed with them.
     Not before: if the change isn't kept, the system before (unsigned) must still
     start, and a boot menu that found keys waiting would enroll them anyway.
     (Lanzaboote's own `autoEnrollKeys` doesn't wait, so TulsiOS doesn't use it.)
  3. **The firmware.** Drivers says what to do and offers **Restart into Firmware
     Settings**: clear the Secure Boot keys (Setup Mode) and set Secure Boot to Enabled.
  4. **The next start** enrolls the keys (`secure-boot-enroll force`), restarts once,
     and TulsiOS starts with Secure Boot on. Drivers then says "On, with this computer's
     own keys".
- **Microsoft's keys are always enrolled too.** Windows' boot manager and the firmware
  of graphics cards and other devices (option ROMs) are signed by Microsoft. Without its
  keys, Windows wouldn't start, and some machines would show no picture.
- **Turning it off** first needs Secure Boot off in the firmware: TulsiOS's usual boot
  loader isn't signed, so the firmware would refuse it. Drivers and `tulsi-drivers`
  refuse to turn it off while the firmware enforces it. The keys left in the firmware
  are harmless.
- **Only the person decides.** The firmware's keys are outside every generation and
  every Undo. `tulsi-drivers set secure-boot` needs `--accept-firmware-keys`, and the
  agent skill says never to run it for the person.
- **Modules still load.** NixOS's kernel doesn't force module signatures or lockdown
  under Secure Boot, so NVIDIA's driver and other out-of-tree modules work.
- **The ISO stays unsigned.** Install with Secure Boot off, then turn it on in Drivers.
  A signed ISO (through a reviewed shim) can be revisited after 1.0, for the live
  system only.

## Consequences

- People who need Secure Boot (some anti-cheat games, company policies, Windows 11
  dual boot without toggling the firmware each time) can have it. Nobody else is
  affected.
- **BitLocker:** changing the firmware's keys changes what the TPM measures, so Windows
  asks once for its BitLocker recovery key. Drivers warns before step 1.
- tulsid's trial finds Lanzaboote's entries (`EFI/Linux/*.efi`) by the `init=` in their
  command line, as it does systemd-boot's.
- `checks.secure-boot` covers the whole path in a VM:
  - an installed machine turns it on, and it's on trial;
  - not kept, the system before starts again, with no keys enrolled;
  - kept, the keys go out signed, and the boot menu enrolls them;
  - the firmware then checks signatures ("enabled (user)", Microsoft's keys present);
  - turning it off is refused.
  
  The VM's firmware is OVMF with Secure Boot but without SMM, because nested KVM
  under Hyper-V/WSL2 can't enter SMM.
