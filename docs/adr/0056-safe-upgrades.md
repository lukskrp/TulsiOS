# ADR 0056: Safe upgrades, kept only if the system is healthy

Status: accepted (2026-12-01).

## Context

- **Upgrades switched at once** (ADR 0017): `nixos-rebuild switch`, then "restart to
  finish". An upgrade that breaks the next start (a failing login screen, network or
  sound) left the person to find the older entry in the boot menu.
- **Drivers already go on trial** (ADR 0029):
  - the change is built for the next start;
  - on systemd-boot that start happens once (`bootctl set-oneshot`), so any restart
    goes back;
  - on GRUB, the change is undone after a time limit;
  - but only the person can keep it, because only they can see the screen works.
- **Mint and Zorin can't promise this.** NixOS generations make it cheap: the system
  before is still built and in the boot menu.

## Decision

- **Upgrades go on trial too** (`tulsi.daemon.safeUpgrades`, on by default):
  - `Upgrade` builds the new release for the next start (the boot rebuild) and records
    the trial with `kind: "upgrade"`.
  - Before that it measures the running system's health (`before`).
  - The message says: restart to finish; TulsiOS checks and keeps it, or goes back on
    its own.
  - `UpgradeNow` (`tulsi upgrade --now`) keeps the old immediate switch. Machines
    without a known boot loader upgrade at once too.
- **A health check decides, not the person.** When tulsid starts in the new system, it
  waits for the start to finish (`systemctl is-system-running --wait`). It then
  measures again, for up to `tulsi.daemon.healthWait` seconds (180), since a network
  can take a while. The upgrade fails the check if:
  - a system service failed that hadn't failed before;
  - the login screen, NetworkManager or D-Bus ran before and doesn't now;
  - the computer had a default route before and hasn't now;
  - there are fewer sound cards (`/proc/asound/cards`) or graphics devices
    (`/dev/dri/card*`).
- **What happens with the result:**
  - **It passes:** tulsid releases the one-shot boot entry, so the new release becomes
    the default. The trial becomes `kept`, with a notice.
  - **It fails:** the upgrade is undone through the trial's ordinary revert. The
    flake.lock comes back and the system before is rebuilt for the next start. The
    notice names what got worse.
  - **Either way,** the login prompt (`tulsi-drivers-app --trial-prompt`) waits for the
    check and says what it decided, once. `tulsi trial status`, the Drivers app and the
    Update Manager show it too.
- **Driver trials are unchanged:** the person keeps them.

## Consequences

- An upgrade finishes at the next restart, not at once: the same as before in practice,
  since tulsid already said "restart to finish".
- A broken upgrade costs one more restart instead of a hunt in the boot menu, and the
  person is told why.
- **What the check can't see:** a broken desktop session, a theme or an app is not
  measured. Those are still undone by hand (`tulsi undo`, the Update Manager's
  versions).
- On GRUB the new release is the default while it is checked. If the check never
  decides, GRUB's time limit (`trialTimeout`, 10 minutes) still undoes the upgrade.
  This matters only when tulsid itself starts; if it can't, nothing is undone.
- `checks.safe-upgrade` covers systemd-boot (a healthy release kept, a release with a
  failing service undone). GRUB is covered by `checks.drivers-trial` for the trial
  mechanics only.
