# Windows Box

Some Windows programs don't work with Bottles: Microsoft Office with its add-ins, some
tax, banking and design programs, tools for devices that need Windows drivers.
**Windows Box** runs a real Windows in a virtual machine on your computer, and its
programs open as ordinary windows on your desktop, with their own entries in the menu.

Try [Bottles](windows-programs.html) first: it starts faster and uses far less memory.

## What you need

- **Virtualisation turned on** in your computer's firmware settings (Intel VT-x, or
  AMD-V/SVM). Windows Box checks it.
- **At least 8 GB of memory** (16 GB is comfortable): Windows gets 4 to 8 GB of it
  while it runs.
- **About 75 GB of free disk space** for Windows' disk and the download.
- **A Windows licence.** Windows Box downloads Windows from Microsoft on your computer;
  TulsiOS doesn't include it and isn't affiliated with Microsoft. Enter your product
  key in Windows (Settings → System → Activation). Without one, Windows still works,
  with a reminder to activate it and some personal settings locked.

## Setting it up

1. Open **Windows Box** from the menu (or choose **Run in Windows Box** when you open a
   `.exe`).
2. **Turn On Windows Box…** adds what it needs to TulsiOS (about 300 MB). It asks for
   an administrator's password, and [History](updating.html) can undo it.
3. Choose **which Windows**: Windows 11 Pro, Windows 10 Pro, or one of their smaller
   LTSC editions. You can also use **your own Windows ISO**.
4. Read the licence notice and tick it, then **Download and Install Windows**.

Installing takes about 20 to 40 minutes and needs no help: you can close the window and
keep working. **Watch the Installation** shows Windows' screen while it installs.

## Using it

- **Install programs** the Windows way: **Show the Windows Screen** opens the whole
  Windows desktop in a window. Or open a downloaded `.exe` or `.msi` from the file
  manager and choose **Run in Windows Box**: it runs in place.
- **Find Programs** puts the programs in Windows' Start menu in TulsiOS's menu. Each
  has a switch in Windows Box to take it out again.
- **Open them like any program.** Windows starts by itself the first time (that takes a
  minute) and shuts down by itself 30 minutes after you close the last Windows program.
- **Your files:** while a Windows program is open, the folders you share are in
  Windows' File Explorer under This PC (*Documents on …*, *Downloads on …*). Save there
  to see the file in TulsiOS.

## Choosing what Windows sees

Windows sees only the folders you share. To start with, that's **Documents, Downloads,
Pictures and Desktop**; your other folders, hidden settings and keys stay out of reach.
Change it during setup, or later with **Shared Folders…** in Windows Box:

- Tick or untick folders: move with the **arrow keys** and press **Space**, or click.
- **Add Folder…** shares any other folder.
- **My whole home folder** shares everything in it, hidden files too.
- **Save** (or Enter). It takes effect the next time a Windows program opens.

A program you open from a folder Windows can't see (or from a USB stick) is copied to
**Downloads › Windows Box** first. Windows always sees that folder.

⚠ Windows programs in the box can read and change the folders you share while they
run. Install only programs you trust.

## What it can't do

- **Games:** there's no graphics acceleration, and games with anti-cheat refuse to run
  in a virtual machine. Use Steam, Lutris or Bottles for games.
- **Several monitors:** Windows programs work best on one screen.
- **Store apps** don't appear in Find Programs; open them from Show the Windows Screen.

## Removing it

**Remove Windows Box…** in the app deletes Windows, everything installed in it and every
file saved inside it (files in your home folder stay), and takes its programs out of the
menu. To also remove Podman and FreeRDP, undo "Turn on Windows Box" in
[History](updating.html), or set `tulsi.windowsBox.enable = false;` with `tulsi config`.

## For the curious

Windows Box runs [dockur/windows](https://github.com/dockur/windows) (QEMU in a
container) under rootless Podman, as you, and shows programs through FreeRDP's
RemoteApp. Windows' remote desktop only listens on this computer (127.0.0.1). The
design is in ADR 0060.
