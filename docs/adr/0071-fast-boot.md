# ADR 0071: Declarative fast boot for installed systems

Status: accepted (2026-12-08).

## Context

Installed TulsiOS machines already use a lean boot foundation—`systemd-boot` on
UEFI (with Lanzaboote for Secure Boot, ADR 0063), systemd Stage-1 initrd with
`zstd` compression (tulsipkgs defaults; scripted Stage-1 has been removed
upstream), socket-activated CUPS (`services.printing.startWhenNeeded = true`),
and `greetd` + `ocimum-greeter` instead of GDM or SDDM (ADR 0010).

Several NixOS defaults still add avoidable seconds to every boot:

- `boot.loader.timeout` defaults to 5 seconds on both `systemd-boot` and GRUB.
- `NetworkManager-wait-online.service` is enabled by default with
  NetworkManager and can stall boot for 2–15+ seconds on Wi-Fi or unplugged
  Ethernet.
- Early-boot console logging (`boot.consoleLogLevel = 4`) scrolls kernel and
  udev messages to the framebuffer.
- `tulsi-home-snapshots-setup` runs its `btrfs` check on every boot even after
  `/home/.snapshots` already exists.

Imperative post-install scripts (editing `/boot/loader/loader.conf` or running
`systemctl disable`) do not survive `nixos-rebuild switch` / `tulsi update`.

## Decision

- **A declarative NixOS module (`nix/modules/fast-boot.nix`, `tulsi.fastBoot`):**
  on by default on installed systems (`!config.tulsi.installer.enable`), off on
  the live installer ISO. Every setting uses `lib.mkDefault` (or merges cleanly
  into `boot.kernelParams`), so any machine can override individual options or
  disable the whole module (`tulsi.fastBoot.enable = false;`) via
  `tulsi config`.
  - `boot.loader.timeout`: `1` second on UEFI (`Space` or any key still opens
    the generation/rollback menu); `3` seconds when BIOS GRUB `useOSProber` is
    active so dual-boot menus remain easy to catch.
  - `systemd.services.NetworkManager-wait-online.enable = false`: prevents
    boot stalls waiting for network connectivity.
  - `boot.consoleLogLevel = 3` and `boot.kernelParams = [ "quiet" "rd.udev.log_level=3" ]`.
- **Skip redundant first-boot work:** `tulsi-home-snapshots-setup`
  (`nix/modules/home-snapshots.nix`) sets
  `unitConfig.ConditionPathExists = "!/home/.snapshots";`.
- **No bootloader or systemd replacement:** `systemd-boot` stays (same speed as
  Limine and required by Lanzaboote), and systemd itself is untouched (the
  options use standard NixOS/systemd primitives compatible across systemd
  255–262+).
- **Autologin and Plymouth stay user choices:** `tulsi.desktop.autoLoginUser`
  already skips the greeter's XLibre start when set; Plymouth remains off by
  default to avoid GPU/VT handoff overhead.

## Consequences

- Installed machines boot noticeably faster without losing generation rollback,
  Secure Boot, encrypted root/swap, or offline installs.
- Switching an existing system back to verbose boot or a longer menu wait is a
  single line in `/etc/nixos/configuration.nix` via `tulsi config`.

## Verification

- Evaluated `tulsi.fastBoot` across UEFI, BIOS dual-boot, and live ISO configs:
  - UEFI: `fastBoot = true`, `timeout = 1`, `NetworkManager-wait-online = false`,
    `consoleLogLevel = 3`, `kernelParams` contains `quiet`, `rd.udev.log_level=3`,
    and `loglevel=3`.
  - BIOS GRUB with `useOSProber = true`: `timeout = 3`, `NetworkManager-wait-online = false`.
  - Live ISO (`tulsi-iso`): `fastBoot = false`, `timeout = 10`.
- `tulsi-home-snapshots-setup` carries `ConditionPathExists = "!/home/.snapshots"`.