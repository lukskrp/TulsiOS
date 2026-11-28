# ADR 0049: Run Anyway — a foreign program, once, in a compatibility environment

Status: accepted (2026-11-28). Amends ADR 0013 (install the TulsiOS way) and 0018.

## Context

A program built for another Linux distribution (a downloaded binary, an AppImage)
can't start on NixOS: it expects `/lib64/ld-linux-x86-64.so.2` and its libraries
in `/usr/lib`. TulsiOS's adopt flow catches this (its loader stub prints an
explanation and opens the "Install the TulsiOS Way" window). That window offers the
Software Center's package, a Recipe or the Assistant: all ways to *install* it.

There was no way to just *run* it once: a tool for a quick job, something to try
before deciding, a program for which there is no time to package. People hit by
this distro-hop, or give up on TulsiOS for one program. Your home is yours (only
the system is declarative), so running something there in a pinch should work.

Options:

| | |
| --- | --- |
| `nix-ld` system-wide | Makes most binaries start, but changes the whole system's loader, turns off the adopt flow's explanation, and still needs the right libraries listed. |
| `steam-run` | Works, but brings Steam's unfree runtime. |
| **An FHS environment, per run** | Nothing changes for the rest of the system; free; the library set is nixpkgs' own (the one appimage-run uses). **Chosen.** |

## Decision

- **`tulsi-run PROGRAM [ARGUMENTS…]`** (`nix/packages/tulsi-run.nix`): a
  `buildFHSEnv` with `appimageTools.defaultFhsEnvArgs`. That's the common libraries
  from the Steam chroot, all free: GTK, X11, Mesa, sound, NSS, OpenSSL and so on.
  - It runs the program as the person, unprivileged (bubblewrap), with their home as
    it is.
  - A file without the executable bit starts through the environment's loader, so a
    fresh download needs no `chmod`.
  - AppImages (by their magic bytes or name) go to nixpkgs' `appimage-run`.
  - Nothing is installed and nothing outside the run changes.
- **`tulsi.adopt.runAnyway`** (on, x86-64) installs `tulsi-run` and `appimage-run`.
- **Where people meet it:**
  - **Run Anyway** in the Install the TulsiOS Way window, for foreign programs and
    AppImages. It's in the button bar on every step, beside Cancel; the TulsiOS way
    stays the suggested action. A one-line warning says it runs as you with your
    files, isn't installed or updated, and to use it only for programs you trust.
  - **The terminal message** from the loader stub ends with
    `To run it once anyway, in a compatibility environment: tulsi-run PROGRAM`.
  - **The tulsios agent skill:** `tulsi-run` for one-off runs, a Recipe to keep it.

## Consequences

- Most desktop programs and command-line tools from other distributions run.
- **What it can't do:**
  - programs that need root, kernel modules or system services;
  - libraries outside the set: for those, a Recipe or the Assistant;
  - 32-bit programs (the environment is 64-bit).
- The program isn't tracked, updated or in History. It's the person's own, like
  anything in their home. The window says so.
- **Run Anyway from the window shows no terminal:** right for desktop programs.
  Command-line tools are run with `tulsi-run` in a terminal, as the message says.
- `checks.adopt` covers it:
  - a program built for another distribution (patched `hello`) fails on its own and
    the message names `tulsi-run`;
  - Run Anyway in the window starts it and closes;
  - `tulsi-run` prints its greeting, also from a non-executable download;
  - the program still can't start on its own afterwards (nothing was installed).
