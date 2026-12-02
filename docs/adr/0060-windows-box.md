# ADR 0060: Windows Box

Status: accepted (2026-12-02). Extends ADR 0034 (Windows programs with Bottles) and
ADR 0058 (Coming from Windows).

## Context

- **Wine and Proton run many Windows programs, not all.** Bottles (ADR 0034) is the
  first choice and stays so. What fails is mostly:
  - Microsoft Office with its add-ins;
  - some tax, banking and design programs;
  - device tools that need Windows drivers;
  - kernel anti-cheat.
- **Nothing helped when Bottles failed.** The wiki's answer for a .exe was Bottles,
  and nothing after it.
- **LiberNT doesn't change that** (looked at on 2026-12-02). It is a ReactOS fork: a
  whole NT operating system, not a layer on Linux.
  - Its Windows user-mode code is Wine's own: WINESYNC.txt lists hundreds of DLLs
    synced to Wine 11.14 or 11.23.
  - Its own work is kernel code: a memory manager, a WDDM graphics kernel, NTFS and
    bus drivers. That can't run on Linux, and it is GPL-3.0 while Linux is
    GPL-2.0-only.
  - Its builds are debug pre-releases.
- **The way past Wine on Linux is a real Windows in a virtual machine,** with its
  programs shown as ordinary windows through RDP's RemoteApp. WinApps and WinBoat do
  this; both use dockur/windows.
  - **WinBoat:** Electron, still beta, with no release since August 2026. Its guest
    server had a PowerShell-injection hole, and USB passthrough needs Docker.
  - **WinApps:** bash scripts under AGPL-3.0, with leftover code that carries no
    licence.
- **XLibre/X11 suits RemoteApp.** FreeRDP's X11 client is RemoteApp's reference
  client; its Wayland client has no RemoteApp support at all.

## Decision

- **Windows Box**: TulsiOS's own app, `tulsi-windows-box` (Python and GTK3, MIT), on
  every desktop (`tulsi.windowsBox.app`).
  - **It reimplements the approach,** not WinApps' code.
  - **The virtual machine is dockur/windows** (MIT): QEMU/KVM in a container.
    - It runs under **rootless Podman** as the person, never as root.
    - Each person gets their own Windows, started on demand by the systemd user unit
      `tulsi-windows-box.service`.
  - **Programs open through FreeRDP 3's RemoteApp** (`xfreerdp`).
- **Off until the person asks.** `tulsi.windowsBox.enable` adds Podman, FreeRDP and
  the container image (dockur 6.06, pinned by digest with `dockerTools.pullImage`,
  served from the TulsiOS cache).
  - **The app turns it on** through `tulsi config`, as the Welcome window turns on
    the codecs (ADR 0035). It asks for an administrator's password, and History
    undoes it.
- **Windows itself is never shipped:** not on the ISO, not in the cache, not in an
  image.
  - **The download:** dockur downloads it from Microsoft's servers on the person's
    computer, or uses their own ISO (mounted read-only at `/custom.iso`).
  - **Offered editions:** Windows 11 Pro (the default), Windows 10 Pro, and Windows
    11/10 LTSC. No modified builds (Tiny10/11) and no third-party mirrors.
  - **The notice:** before anything downloads, the wizard says that Windows is
    Microsoft's, that a licence is the person's to have (unactivated Windows still
    works), and that TulsiOS isn't affiliated with Microsoft. The person ticks that
    themselves, and `container-run` refuses until they have, so an agent can't
    accept it for them.
  - **No Microsoft logos** and no activation tricks.
- **The setup wizard:**
  1. **Checks:** KVM; at least 8 GB of memory (16 GB is comfortable); free disk for
     the virtual disk plus 10 GB.
  2. **Edition** or own ISO.
  3. **Resources:** a quarter of the memory (4–8 GB) and half the cores (2–4) by
     default, and a 64 GB virtual disk that grows as it fills.
  4. **The notice.**
  5. **The install:** about 20–40 minutes, unattended. It shows dockur's progress, and
     "Watch the Installation" opens dockur's viewer on 127.0.0.1.
     - **Finished means finished.** Windows' RDP listener answers while setup still
       shows "Installing 100%", before the account exists (seen on the first real
       install).
     - So the last thing our `install.bat` does, at the first login, is leave
       `.tulsi-ready` in Windows Box's shared folder. dockur shares
       `~/.local/share/tulsi/windows-box/shared` with Windows as `\\host.lan\Data`.
     - Only that marker counts as installed. The RDP handshake below is for "is it
       running".
- **Isolation and secrets:**
  - RDP and the viewer listen on **127.0.0.1 only**, on per-person ports (40000 + 2 ×
    (uid mod 10000)).
  - Windows' password is random and kept 0600 in the person's Windows Box folder.
  - It reaches dockur through an env file (0600) and FreeRDP through
    `/args-from:stdin`, so it is never on a command line.
- **Programs in the menu:**
  - dockur runs our `install.bat` at the end of the install. It turns on Microsoft's
    documented RemoteApp allow-list switches (`fDisabledAllowList`,
    `fAllowUnlistedRemotePrograms`).
  - **Find Programs** runs our `tulsi-apps.ps1` hidden. It lists the Start menu's
    programs and icons into `apps.json`, which becomes `tulsi-winbox-ID.desktop`
    launchers. Each can be taken out of the menu again.
- **Opening a program** (`--run ID`, `--open FILE`):
  - Windows starts if it isn't running, and the program opens when RDP answers. The
    app sends a real RDP Connection Request to check: Podman's port forwarder alone
    accepts connections, so an open port proves nothing.
  - **An `.msi`** goes through `msiexec /i`.
- **What Windows sees: the folders the person shares** (`shares.py`), each a FreeRDP
  drive for the session (`/drive:NAME,PATH`, `\\tsclient\NAME` in Windows).
  - **Default: chosen folders, not the home folder.** The wizard starts with
    Documents, Downloads, Pictures and Desktop ticked.
    - That keeps hidden settings, browser profiles and SSH keys out of reach.
    - The person ticks more, adds any folder (**Add Folder…**), or picks "My whole
      home folder" (one `home` drive).
    - Later, **Shared Folders…** in the app changes it. It takes effect at the next
      connection.
  - **Keyboard first:** the arrow keys move through the folders, Space or Enter ticks
    one, Tab moves on, and Enter saves. A click does the same.
  - **Always shared:**
    - `WindowsBox`, the folder `~/Downloads/Windows Box`. A file opened from a folder
      Windows can't see (not shared, a USB stick, `/tmp`) is copied there first.
    - `TulsiBox`, Windows Box's own program list.
  - **Paths map through the innermost share,** so a downloaded `setup.exe` runs in
    place as `\\tsclient\Downloads\setup.exe`.
  - **Folders whose path has a comma can't be drives** (FreeRDP's separator). The app
    says so.
- **Unused Windows shuts down by itself.** A user timer checks every five minutes, and
  stops Windows after 30 minutes with no Windows Box window open.
- **Where it's offered:**
  - **The .exe dialog** (ADR 0034): "Run in Windows Box", below Bottles, with
    "Didn't work in Bottles?". If Windows Box isn't set up yet, its wizard opens and
    then runs the file.
  - **The Welcome window's From Windows page** (ADR 0058).
  - **The Featured page's** Windows section intro. Featured lists packages, and
    Windows Box is a setting, so it is named there rather than listed.
  - **The wiki:** a "Windows Box" page, linked from "Windows programs" and "Coming
    from Windows".
- **Remove Windows Box** deletes the virtual disk and every launcher, after asking.
  It also forgets the certificate FreeRDP pinned on first use (`/cert:tofu`), so a
  reinstalled Windows isn't refused as "changed".
  Turning the setting off is `tulsi config` or History.

## Consequences

- **The programs Wine can't run now have a way to run** that needs no other operating
  system on the disk.
- **It is heavy:** 4–8 GB of memory while running, a 64 GB disk that grows as it
  fills, a download of 5–8 GB, and 20–40 minutes to install. The wizard says so, and
  refuses when memory, disk space or KVM is missing.
- **Not for games:**
  - There is no GPU on the TulsiOS side: what reaches the desktop is an RDP stream.
  - Games with kernel anti-cheat refuse virtual machines.
  - Lutris, Steam and Bottles stay the answer for games.
- **Multi-monitor RemoteApp is unreliable in FreeRDP;** one screen works best.
- **Windows programs in the box can read and change the shared folders while a
  session is open.** By default that is four usual folders, not the whole home
  folder as with Bottles.
- **The automated download depends on Microsoft's web pages,** which can change or
  block. The own-ISO path stays, and dockur updates (ADR 0059's upkeep) follow
  Microsoft's changes.
- **The password is a file, not a keyring entry.** It only unlocks RDP on 127.0.0.1,
  for the same person whose home folder holds the virtual disk.
- **Only for programs in the Start menu.** Store apps (UWP) don't appear in Find
  Programs; Show the Windows Screen reaches them.

## Verification

- **Unit tests** (`apps/tulsi-windows-box/tests`):
  - FreeRDP's arguments, path mapping, the `.msi` route and the localhost-only ports;
  - the env file, the CRLF OEM scripts and the RDP probe;
  - settings, the 0600 password, the wizard's checks and editions;
  - `apps.json` parsing and launchers, and the `configuration.nix` setting.
- **`checks.windows-box`** (CI's vm-desktop group) uses a stand-in image and a stand-in
  `xfreerdp`, because CI can't download Windows. It checks:
  - nothing starts before the notice is accepted;
  - the stand-in runs rootless with the settings, the OEM files and `/dev/kvm`, and
    Windows Box counts it installed only after its ready marker;
  - RDP listens on 127.0.0.1 only, and the password is on no command line;
  - Find Programs makes a launcher;
  - by default only the chosen folders are drives, never the home folder or `~/.ssh`,
    and the whole home folder only when chosen;
  - `--run` and `--open` (a downloaded file, and an `.msi` from elsewhere, copied into
    the inbox) pass the right RemoteApp;
  - the idle check shuts Windows down.
- **By hand, on a real machine:** install Windows 11 from Microsoft's download, add a
  program to the menu, and open it and a downloaded `.exe` on Ocimum and dwm. Record
  the results here.
