# Coming from Windows

TulsiOS runs well on computers that can't run Windows 11, and on older ones: its
desktops use X11 (XLibre), which keeps working with older graphics cards, including
older NVIDIA ones. This page is about what changes and how to bring your things along.

## Before you start: shut Windows down fully

Windows 10 and 11 have **Fast Startup** on by default. Shutting down then only
half-hibernates Windows and leaves its disk marked as in use. Linux treats a disk in that
state carefully: the installer won't shrink it for **Install alongside**, and **Bring Your
Things** can't open it.

So, in Windows, before you install TulsiOS or bring your things over, either:

- hold **Shift** while you click **Shut down** (once, for a full shutdown), or
- turn Fast Startup off: **Control Panel › Power Options › Choose what the power buttons
  do › Change settings that are currently unavailable**, untick **Turn on fast startup**,
  and save. Then shut down.

Windows Updates can turn it back on; if Bring Your Things says Windows didn't really shut
down, do this again.

## Dark or light

The installer starts dark. **Light mode**, at the bottom of its sidebar, switches it
to light, and back. Whatever it shows when you finish is how your desktop starts:
dark or light. You can change it later in the desktop's settings or the Themes app;
the installer's choice is one line in `/etc/nixos/configuration.nix`,
`tulsi.appearance = "dark";` (or `"light"`).

## Keeping Windows, or not

- **Alongside Windows:** the installer offers **Install alongside** when it finds
  Windows on the disk. It shrinks Windows' partition to make room (choose how much), and
  the boot menu then lists both. Back up first: shrinking a partition can go wrong.
- **Replacing Windows:** **Erase disk** removes Windows and everything on that disk.
  Bring your files over first (below, or copy them to a USB stick).
- **BitLocker:** if Windows' disk is encrypted with BitLocker, turn BitLocker off in
  Windows first (or save its recovery key). Otherwise neither the installer nor Bring
  Your Things can see your files.
- **Secure Boot:** turn it off in the firmware to install. Afterwards Drivers can turn
  it on again with your computer's own keys, and Windows keeps starting
  ([Secure Boot](secure-boot.html)).

## Bring your things over

When Windows is still on the computer, the Welcome window has a **From Windows** page.
**Bring Your Things** (also in the menu) copies a Windows user's Desktop, Documents,
Pictures, Music, Videos and Downloads into the same folders here:

- Files are **copied**, never moved: Windows keeps everything.
- Nothing here is replaced: a file already here is skipped.
- **Bookmarks** from Edge, Chrome, Brave and Firefox go into one file, *Bookmarks from
  Windows.html*, in your Documents. In your browser choose **Import bookmarks** and
  pick that file.

What can't come along:

- **Wi-Fi passwords.** Windows locks them with a key only that Windows can use. Join
  your networks again from the network icon in the panel.
- **Programs.** Install them again: the Software Center has most programs, and many
  Windows programs run with Bottles (see [Windows programs](windows-programs.html)).

From a terminal: `tulsi-windows-import --list` shows the Windows users it finds, and
`tulsi-windows-import --copy NAME --bookmarks` copies one user's things.

## What to use instead

Search the Software Center for the Windows program you know: searching
*Photoshop*, *Office* or *Notepad++* shows free programs that do the same job first.

| On Windows | On TulsiOS |
| --- | --- |
| Microsoft Office | LibreOffice (already installed if you chose it), ONLYOFFICE |
| Photoshop, Paint.NET | GIMP, Krita, Pinta |
| Outlook | Thunderbird |
| Adobe Reader | the document viewer (opens PDFs already) |
| Notepad++ | Geany, Kate, or the text editor |
| WinRAR, 7-Zip | Archive Manager (Unfold), 7-Zip (p7zip) |
| Windows Media Player, iTunes | VLC, Rhythmbox |
| TeamViewer, AnyDesk | RustDesk, Remmina (AnyDesk itself: Unfree) |
| WhatsApp | Karere (an unofficial client; WhatsApp has no Linux app) |
| Microsoft Teams | Teams for Linux (unofficial; Microsoft has no Linux app) |
| Zoom, Discord | Zoom and Discord themselves, in the Software Center's Unfree section |
| A .exe program | Bottles; if it doesn't work there, [Windows Box](windows-box.html) |

## Where things are

| On Windows | On TulsiOS |
| --- | --- |
| Start menu | the menu at the bottom left (the TulsiOS logo) |
| File Explorer | Files |
| Control Panel, Settings | System Settings |
| Microsoft Store | Software Center |
| Windows Update | Update Manager: updates are tried at the next restart and kept only if everything still works |
| System Restore | every change can be undone: Software Center › History, or older versions in the boot menu |
| File History, Previous Versions | right-click a file › **Previous Versions…** ([Your files' history](file-history.html)) |
| Disk Management | GParted and Disks (Ocimum, dwm), KDE Partition Manager (SonicDE): see [Disk space](disk-space.html) |
