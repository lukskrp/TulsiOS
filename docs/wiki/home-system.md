# Your home system: software just for you

TulsiOS installs its software for the whole computer, the TulsiOS way: every change is
recorded and can be undone, and nothing breaks the system. Sometimes you want something
TulsiOS doesn't have, just for yourself. For that there is your **home system**: a
small Arch Linux in your home folder (`~/.local/system`), laid out like any Linux
system (`usr`, `etc`, `opt`, `var`), and yours alone.

It can install:

- anything in **Arch Linux's repositories** (tens of thousands of programs);
- anything in the **AUR**, the Arch User Repository, where people share recipes
  (PKGBUILDs) for nearly every Linux program, including ones only published as a
  .deb or .rpm (look for the `-bin` packages);
- a **PKGBUILD of your own**;
- a **.deb or .rpm file** you downloaded, made into an Arch package; what it needs
  comes from Arch Linux.

## Installing

In the **Software Center**:

- **Search** as usual. Under TulsiOS's own results, **Just for you, from Arch Linux and
  the AUR** lists what they have; press **Install in My Home**.
- Or open **My Home System** in the sidebar and press **Install…**.
- When you open a download or type `apt install something`, the **Install the TulsiOS
  Way** window also offers **Just for me, from Arch Linux** when Arch or the AUR has
  it. Tick *Remember my choice* to go straight there next time (change it in Starah's
  window).

Before anything from the AUR is built, the **Look before building** window shows its
PKGBUILD. Only what you looked at is built: if it changes in the AUR in the meantime,
TulsiOS stops and asks you to look again.

Or in a terminal:

```sh
tulsi home search obsidian         # what Arch and the AUR have
tulsi home install obsidian        # install it
tulsi home install ./my-pkgbuild   # a folder with a PKGBUILD in it
tulsi home install ~/Downloads/app_1.0_amd64.deb   # a .deb or .rpm file
```

### .deb and .rpm files

Open the downloaded file and choose **Just for me, in my home system**, or press
**Install a File…** on the My Home System page. TulsiOS turns it into an Arch package
called *NAME-deb* (or *-rpm*): it looks at which libraries its programs use and
installs Arch Linux's packages of them. If Arch doesn't have one, you're told which,
and can install it anyway: part of the program may not work. The file's own install
scripts aren't run; programs rarely need them. To update it, install the newer file
the same way.

The first time, TulsiOS sets up your home system: it downloads Arch Linux (about
200 MB; it takes about 600 MB on disk). The first time something is **built** from a
PKGBUILD, it adds Arch's build tools (about 700 MB more).

Installed programs appear in your app menu, and their commands work in the terminal,
unless TulsiOS already has a command of the same name: then TulsiOS's stays the one
you get, and `tulsi home run NAME` runs the one from your home system.

## Be careful with the AUR

AUR packages are written by anyone, and TulsiOS doesn't check them. A PKGBUILD runs as
you while it is built, so it can do anything you can. Before building one, `tulsi home`
shows it to you: look at where it downloads from (`source=`) and what it runs. Popular
packages with many votes (`tulsi home search` shows them) are a safer bet.

Packages from Arch Linux's own repositories are signed by Arch and checked.

## Keeping it up to date

```sh
tulsi home update
```

updates everything in your home system at once, Arch's way (partial updates aren't
supported in Arch Linux); so does **Update All** on the My Home System page. Installing
something new also updates the rest.

Once a week TulsiOS looks for updates and tells you in a notification. It doesn't
install them by itself: updates from the AUR are shown to you first.

## Undoing a change

Before every change, TulsiOS keeps a copy of your home system as it was (instant, on
TulsiOS's usual btrfs disk; the last 5 are kept). If a change fails part-way, it is
put back by itself.

```sh
tulsi home generations     # the kept states
tulsi home rollback        # back to before the last change
tulsi home rollback 3      # back to before change 3
```

A rollback can be rolled back too. On the My Home System page: **Undo Last Change**, or
**Earlier States** and **Go Back to This**.

## Other commands

```sh
tulsi home list            # what you installed
tulsi home remove obsidian # and what it alone needed
tulsi home run PROGRAM     # run something from it
tulsi home shell           # a shell inside it (exit to leave)
tulsi home info
tulsi home reset           # delete your home system (TulsiOS is unchanged)
```

When you type `pacman -S something`, `apt install something` or the like, TulsiOS
suggests both ways: its own package if it has one, and `tulsi home install`.

## What doesn't work there

Your home system is for programs. Things that need a booted system or administrator
rights don't work in it: services (systemd units), drivers and kernel modules, and
programs that must run as root. For those, install the TulsiOS way (the Software
Center, or ask the Assistant to package it).

Coding agents may use what's in your home system (`tulsi home run`), but they can't
install or remove anything there: only you can.

## Graphics cards

Programs from your home system use your graphics card. With NVIDIA's driver, TulsiOS
installs the same driver version in your home system and keeps it matching.

See also: [Programs from other Linux distributions](other-linux-programs.html) for
downloaded programs and AppImages, and [Express](express.html) for the newest coding
agents and developer tools.
