# ADR 0058: Coming from Windows

Status: accepted (2026-12-01).

## Context

- **Windows 10 support ended in October 2025.** Many working PCs can't run Windows 11.
  TulsiOS suits them: its desktops use X11 (XLibre), which keeps older graphics cards,
  older NVIDIA ones included, working; installing is a GUI wizard; Windows programs run
  with Bottles (ADR 0034).
- **Nothing helped people bring their things over.** Their documents, pictures and
  browser bookmarks stayed on the Windows partition.
- **The live installer couldn't install alongside Windows.** Calamares offers "Install
  alongside" only when `os-prober` finds the other system, and the ISO didn't have
  it. Installed BIOS systems already ran os-prober for GRUB.
- **People search for the programs they know** (Photoshop, Office), which nixpkgs
  doesn't have.

## Decision

- **Bring Your Things from Windows** (`tulsi-windows-import`, in the File History
  package, menu entry `org.tulsi.WindowsImport`).
  - **Finding Windows:** it looks for NTFS partitions with `Windows/System32` and
    `Users`. It mounts them read-only through udisks, as the file manager would, with
    the person's own permission.
  - **BitLocker:** a BitLocker partition is named, with what to do in Windows first.
  - **Fast Startup** (on by default) leaves Windows half-hibernated, its disk marked
    as in use. When the mount fails for that reason ("hibernated", "unsafe state",
    "dirty"), the app says so and how to shut Windows down fully: hold Shift while
    clicking Shut down, or turn Fast Startup off. The wiki says it before anything
    else, since it also stops the installer from shrinking Windows for Install
    alongside.
  - **Copying:** the person picks a Windows user and folders (Desktop, Documents,
    Pictures, Music, Videos, Downloads). They are copied into the matching XDG folders
    here.
    - A file already there is skipped, never replaced.
    - `desktop.ini`, `Thumbs.db` and links are left out.
    - Free space is checked first.
  - **Bookmarks:** Edge, Chrome, Brave (Chromium's `Bookmarks` JSON) and Firefox
    (a copy of `places.sqlite`) become one Netscape `Bookmarks from Windows.html` in
    Documents. Every browser imports that format.
  - **What it says can't come along:**
    - Wi-Fi passwords, which Windows encrypts with a key only that installation can use;
    - programs, which point to Bottles.
  - **From a terminal:** `--list` and `--copy USER [--folders …] [--bookmarks]` do the
    same.
- **The Welcome window's "From Windows" page** appears when a disk has an NTFS or
  BitLocker partition. It links to Bring Your Things, Bottles and the wiki.
- **"Instead of…" in search:** `windows-equivalents.json` maps names people type
  (photoshop, office, notepad++ …) to free programs. Searching one shows those first,
  under "Instead of Photoshop, these free programs do the same job".
  `checks.ai-agents-index` checks that every one is in the package index and free.
- **Install alongside Windows:**
  - The live ISO now has `os-prober` and NTFS support, so Calamares finds Windows and
    offers **Install alongside**.
  - On UEFI, Calamares installs to Windows' EFI partition, where systemd-boot lists
    Windows Boot Manager on its own. BIOS installs keep GRUB's `useOSProber`.
  - Installed desktops support NTFS too (`boot.supportedFilesystems`), for the import.
- **Docs:** the wiki page *Coming from Windows* covers installing alongside or instead,
  BitLocker, bringing things over, what to use instead, and where things are.

## Consequences

- People switching from Windows keep their files and bookmarks in a few clicks, and
  Windows keeps its copy.
- **Not covered:**
  - Windows on a separate EFI partition (another disk): systemd-boot doesn't see it, and
    the firmware's boot menu is the way there. Writing
    `boot.loader.systemd-boot.windows` entries needs the firmware's device handle, which
    the installer can't know; that is a follow-up.
  - Browser passwords and history.
  - Email (Outlook's PST files).
- `checks.windows-import` covers the import on an `mkntfs`-formatted disk: found,
  mounted read-only, copied without replacing, bookmarks written. "Install alongside"
  has no VM test: it needs a real Windows on the disk.
