# Secure Boot

Secure Boot makes the computer start only boot loaders and systems signed with keys
its firmware trusts. TulsiOS can turn it on with **keys made on your computer**. It's
off unless you turn it on.

## Installing

TulsiOS's installer USB stick isn't signed, so **turn Secure Boot off** in the
firmware settings to install. After installing, you can turn it on again the TulsiOS
way, below.

## Turning it on

Open **Drivers** (from the menu, or the Welcome window) and find **Secure Boot**.

1. Tick **Secure Boot with this computer's own keys** and choose **Apply Changes**.
   Restart when asked. TulsiOS starts with signed boot entries and makes your keys.
2. After the restart, Drivers asks whether everything works: choose **Keep**. Your
   keys are then made ready.
3. Choose **Restart into Firmware Settings** in Drivers. In the firmware's settings:
   - clear the Secure Boot keys. The setting is often called "Reset to Setup Mode",
     "Clear Secure Boot keys" or "Delete all keys";
   - set **Secure Boot** to **Enabled**;
   - save and exit.
4. TulsiOS's boot menu adds your keys by itself: it counts down, then restarts once.
   Drivers then says **On, with this computer's own keys**.

Microsoft's keys are added too, so Windows and your graphics card's firmware keep
starting.

**If Windows uses BitLocker,** have its recovery key ready (from your Microsoft
account, or wherever you saved it). Windows asks for it once after the keys change.

If you change your mind at step 2 (**Go Back**, or restart without keeping it), the
system before comes back and nothing changes in the firmware.

## Turning it off

1. Turn **Secure Boot** off in the firmware settings.
2. In Drivers, untick **Secure Boot with this computer's own keys** and apply.

Drivers won't do step 2 while Secure Boot is on: TulsiOS's usual boot loader isn't
signed, so the firmware would refuse to start it. Your keys can stay in the firmware.

## Why not a key from Microsoft, like Ubuntu?

Ubuntu and Fedora ship a small boot loader that Microsoft signs, and that loader holds
their own key, which signs every kernel. TulsiOS builds each computer's boot files on
that computer: drivers, settings and updates all make new ones. A key held by TulsiOS
couldn't sign them. Your own keys can. ADR 0063 has the details.

## Checking it

```
bootctl status        # "Secure Boot: enabled (user)"
sudo sbctl status     # your keys, and Microsoft's
```
