# ADR 0064: The home system

Status: accepted (2026-12-04). Amends ADR 0013 (other systems' install commands) and
ADR 0018 ("installing system-wide is still the only scope").

## Context

- **TulsiOS's system is declarative; the home is the person's** (ADR 0042, 0049, 0061).
  Imperative installs belong in the home, but until now they had nowhere proper to go:
  - Run Anyway (ADR 0049) starts one loose program; nothing installs its libraries,
    keeps track of it, updates it or removes it.
  - Recipes and the Assistant (ADR 0018) package software *for the system*.
  - Express (ADR 0061) is for mise's tools: agents, runtimes, developer tools.
- **Linux software is published for package managers**, not as loose programs. Of
  their formats, Arch's PKGBUILD reaches furthest:
  - the AUR has a PKGBUILD for nearly everything Linux, including most software only
    published as a .deb or .rpm (the `-bin` packages repackage those);
  - a PKGBUILD is a short shell script with a fixed layout (`makepkg`), and its
    dependencies are Arch's packages, which pacman installs.
- **Considered for the dependencies:**
  - Nix-provided libraries (Run Anyway's FHS set) plus a map of Arch names: light, but
    many AUR packages need libraries or versions TulsiOS doesn't have; rejected.
  - A container (distrobox, Podman): another runtime and a daemon-like layer for what
    bubblewrap does directly; rejected.
  - **A real Arch userland, managed by pacman, in the home**: what JuNest does. Chosen.

## Decision

- **`~/.local/system` is a Linux file hierarchy** (`usr/`, `etc/`, `opt/`, `var/`):
  an Arch Linux root, the person's alone. Next to it, in the XDG folders:
  - `~/.local/state/tulsi-home/`: `state.json` (AUR packages, exports), `generations/`,
    and the keyring makepkg checks signed sources with (`gnupg/`);
  - `~/.cache/tulsi-home/`: pacman's package cache and the build folders (not backed up).
- **`tulsi home …`** (`tulsi-home`, `apps/tulsi-home`):
  - `install NAME…`: from Arch's repositories, else from the **AUR**. AUR dependencies
    are resolved through the AUR's RPC and built first. Each AUR PKGBUILD is **shown
    before it is built** (`--noconfirm` skips that).
  - `install FOLDER`: a PKGBUILD of the person's own.
  - `remove`, `update` (Arch's way: everything at once, `pacman -Syu`, then AUR packages
    with a newer version), `search`, `list`, `run`, `shell`, `export`, `generations`,
    `rollback [N]`, `reset`, `info`.
- **Set up on first use** from Arch's bootstrap tarball, pinned with its sha256 in
  `nix/packages/tulsi-home.nix` (bump it now and then), then brought up to date.
  About 600 MB; building a PKGBUILD the first time adds `base-devel` and `git` (about
  700 MB more), installed as dependencies.
- **Rootless bubblewrap**, two modes, no setuid and no daemon:
  - **user**: the root's `/usr`, `/etc`, `/opt` (read-only) and `/var` over the host's;
    the host's homes, `/run`, `/tmp`, devices, `/nix` (read-only), and its `passwd`,
    `group`, `hosts`, `resolv.conf`, `localtime`, `machine-id`. Programs and `makepkg`
    run as the person. Host settings that would load Nix libraries into Arch's
    (`LD_LIBRARY_PATH`, `GIO_EXTRA_MODULES`, `QT_PLUGIN_PATH`, …) are dropped; PATH is
    Arch's, then the host's.
  - **admin**: the root as `/`, uid 0 mapped to the person (JuNest's fake root):
    pacman installs. pacman.conf drops `CheckSpace`, `DownloadUser` and its sandbox
    (one uid is all there is), and systemd's hooks that need a booted system are
    masked (`/dev/null` links in `/etc/pacman.d/hooks`).
  - Packages that make folders only root may enter get `u+rwx` after each change:
    every file is the person's, and their backups and copies must be able to read it.
- **Exports:**
  - a package's `.desktop` files go to `~/.local/share/applications` as
    `tulsi-home-NAME.desktop`, with `Exec=tulsi-home run -- …` and icons pointing into
    the root; `TryExec` and `DBusActivatable` are dropped;
  - its commands get scripts in `~/.local/bin`, **unless TulsiOS already has one of
    that name** (the system's stays the one used; `tulsi home run NAME` runs the home
    system's). `tulsi.homeSystem` puts `~/.local/bin` on PATH once it exists, after
    `~/Express/bin`.
- **Every change is a generation.** Before it, the root is snapshotted: a btrfs
  subvolume snapshot (the root is made a subvolume when the home is on btrfs, as on an
  installed TulsiOS), else a reflink copy; 5 are kept. If a change fails part-way, the
  root is put back. `rollback` keeps the present as a generation too, so it can be
  undone. On a disk without either, there are no generations, and `generations` says so.
  The root, as a nested subvolume, is not in snapper's `/home` snapshots (ADR 0027): its
  own generations cover it.
- **Fonts and graphics:** the host's font folders (from its fontconfig) are added to
  Arch's fontconfig. Mesa from Arch drives AMD and Intel. On NVIDIA, the userspace
  driver has to match the kernel's exactly: `tulsi home` installs the host's version
  from archive.archlinux.org once a package brings `libglvnd`, and pins it (IgnorePkg).
- **Agents may use it, not change it**, like `~/Express`: changing commands refuse
  under Starah (`STARAH_AGENT`); `tulsi home run` works for them. In Starah's usual
  sandbox agents don't see the person's home at all. Starah's `readOnlyHomePaths`
  takes no hidden folders, so an agent the person gave their **whole home folder**
  (ADR 0028) could still write into `~/.local/system` directly; letting that list
  take `.local/system` is a Starah change for later.
- **Other systems' install commands** (ADR 0013) also point to it:
  `pacman -S neofetch` suggests `tulsi home install neofetch`; apt, dnf and the others
  suggest it with a note that Arch's names can differ. They still exit 1.
- `tulsi.homeSystem.enable` is on with any TulsiOS desktop on x86-64, except the live
  installer.

### Milestone 2: in the Software Center (2026-12-04)

- **The My Home System page:** what's installed there and where from (Arch Linux, the
  AUR, the person's PKGBUILD), Remove, **Install…** (Arch and the AUR searched as one
  types), **Update All**, **Undo Last Change** and **Earlier States** (each generation,
  "Go Back to This").
- **Search:** under TulsiOS's results, "Just for you, from Arch Linux and the AUR",
  marked *not checked by TulsiOS*, with "Install in My Home"; also when TulsiOS has
  nothing for the words. Arch's results come first (signed by Arch), then the AUR's by
  popularity, with votes and an out-of-date flag.
- **The install wizard** ("Install the TulsiOS Way", ADR 0018) looks the name up in
  Arch and the AUR beside TulsiOS's own match (`tulsi-home find`: exact names, through
  archlinux.org and the AUR's RPC, so nothing needs setting up first). Its "How"
  step offers a third way, **Just for me, from Arch Linux (in my home system)**, and
  `home` is a choice to remember (`whenNoPackage`; also in Starah's window). For a
  download, it says that Arch's package is installed, not the file.
- **Look before building, then build exactly that.** Windows don't pass
  `--noconfirm`:
  - `tulsi-home plan … --json` resolves, clones, and returns each PKGBUILD with its
    AUR commit;
  - the **Look before building** dialog shows each one (a tab each, dependencies
    marked) under the warning, with *Build and Install* as a destructive action;
  - `install … --reviewed=BASE@COMMIT,…` then refuses if a PKGBUILD changed in the AUR
    since (or one wasn't shown). `plan --update` and `update --reviewed` do the same
    for updates. Arch's own packages are signed and need no look.
- **Stopping** a change in its window sends Ctrl+C's signal, so tulsi-home puts the
  home system back as it was.
- **Update notices:** `tulsi-home check` looks for updates with a sync database of its
  own (the home system's stays as it is) and in the AUR; a weekly user timer
  (`tulsi.homeSystem.checkInterval`), only once someone has a home system, says so in a
  notification. It installs nothing: Arch updates all at once, and AUR PKGBUILDs are
  looked at first. (ADR 0059's weekly upkeep is the maintainer's; this is the person's.)

### Milestone 3: .deb and .rpm files (2026-12-04)

A program published only as a .deb (Debian, Ubuntu) or .rpm (Fedora, openSUSE) goes in
the home system as it is: `tulsi home install ~/Downloads/app_1.0_amd64.deb`. It is
made an Arch package the way the AUR's `-bin` PKGBUILDs do it, and then built and
installed like any PKGBUILD folder (one transaction, a generation before it).

- **Reading the file** (`tulsi_home/foreign.py`): by its contents, not its name. A
  .deb's `control` (through bsdtar, so .xz and .zst work alike), an .rpm's header
  (parsed in Python, as `tulsi-inspect` does in Rust). Files for other architectures
  are refused.
- **What it needs comes from Arch Linux.** Its files are unpacked to a scratch folder
  and every ELF file's `DT_NEEDED` read (32-bit ones look in `/usr/lib32`), minus the
  libraries it brings itself. Each soname is then:
  1. already in the home system: the package that owns it (`pacman -Qo`), so removing
     that package later can't break it;
  2. else a package providing it (`libfoo.so=1-64`, which makepkg adds to Arch's
     library packages);
  3. else whichever package `pacman -F` finds the file in (the files databases are
     downloaded the first time one is needed).

  The file's own dependency names count only where Arch has a package of exactly that
  name (`figlet`, `xdg-utils`); Debian's and Fedora's library package names aren't
  guessed at. What isn't found is listed in the PKGBUILD, said in the terminal, and
  asked about in the Software Center ("Install Anyway"): the program may still work,
  for example when it's a plugin's library.
- **The PKGBUILD** (in `~/.cache/tulsi-home/import/NAME`, deleted once installed):
  `source=` is a copy of the file (checked by its sha256), `package()` unpacks it
  and lays it out as Arch does (`/bin`, `/sbin`, `/lib`, `/lib64`, `/usr/sbin`,
  `/usr/lib64` moved into `/usr`), and drops Electron's setuid `chrome-sandbox`,
  which can't be setuid there. The version keeps its epoch (`1:2.0-3` → `epoch=1`,
  `pkgver=2.0_3`).
- **Its name is NAME-deb or NAME-rpm,** with `provides=(NAME)`, so it is never taken
  for Arch's or the AUR's package of the same name: `pacman -Syu` can't "update" it to
  something else, and `update` doesn't look for it in the AUR. A newer version is
  installed the same way, from the newer file. `tulsi home list` shows it as "a .deb
  file".
- **Not done: its install scripts** (`postinst`, `%post`). They expect a booted
  Debian or Fedora system with root; programs rarely need them, and what they set up
  (services, groups, setuid helpers) can't work in the home system anyway.
- **In the Software Center:** for a downloaded .deb or .rpm, the wizard's third
  choice becomes **Just for me, in my home system** (no lookup needed: the file
  itself is installed), and the My Home System page has **Install a File…**. The
  file is the person's choice, so no PKGBUILD review is shown: TulsiOS wrote the
  PKGBUILD. In a terminal, `apt install ./x.deb` and `dnf install ./x.rpm` print the
  `tulsi home install` line for it.

## Consequences

- **Most Linux software can be installed by a person without touching TulsiOS:**
  anything in Arch's repositories or the AUR, and any PKGBUILD. The system stays
  declarative and reproducible; the home system is the person's, like their files.
- **TulsiOS doesn't check what is installed there.** AUR packages are written by
  anyone, and the PKGBUILD runs as the person while it is built. The CLI says so before
  each build, as the wiki page does.
- **It is a second package source to update.** `tulsi home update` brings it up to
  date; Arch is rolling and doesn't support partial upgrades, so every install also
  brings the rest up to date (`pacman -Syu`).
- **Disk:** about 600 MB to start, 1.3 GB with the build tools, plus what is installed.
  Generations are cheap on btrfs; `reset` removes everything.
- **What can't work in it:** services that need a booted system or real root
  (systemd units, setuid programs, kernel modules). It is for programs.
- **Search reaches the internet:** with the home system available, Software Center
  searches of three letters or more also ask the AUR, and the wizard asks
  archlinux.org and the AUR for the name being installed.
- **.deb and .rpm files work without anyone writing a PKGBUILD,** when their
  libraries are in Arch Linux (almost always for programs built on an older,
  stable distribution). Their install scripts don't run.

## Verification

- `checks.tulsi-home`: unit tests (vercmp, pacman.conf, the namespaces' arguments,
  .SRCINFO, the AUR build order, exports, generations and rollback, agents refused).
- `checks.home-system`: offline, with the pinned bootstrap, a local mirror of real,
  signed Arch packages, a PKGBUILD of the person's own, and `~/.local` on btrfs:
  install, run, exports on PATH and in the menu, agents refused, rollback and its undo,
  remove, reset. Milestone 2 adds a stand-in AUR (its RPC answer and a git repository
  served over HTTP): `plan`, no build without a look, a PKGBUILD changed after the look
  refused, the reviewed one built; `check` finding an AUR update, `plan --update`.
  Milestone 3 adds a .deb built in Nix (a program linked to libyaml, a plugin needing
  a library Arch doesn't have, a menu entry, Debian dependency names) and Arch's
  libyaml in the mirror: `plan` finds libyaml with `pacman -F` and figlet by name, and
  lists the missing library; the program runs with Arch's libyaml; it's listed as a
  .deb, its folder is gone, and `check` doesn't look for it in the AUR.
- `checks.tulsi-home` adds: .deb and .rpm reading (synthetic files), the ELF reader,
  sonames resolved (stubbed pacman), version and name mapping, and the generated
  PKGBUILD sourced by bash, its `package()` run on a .deb with `/lib`, `/sbin` and
  `/usr/lib64`.
- `checks.ocimum-software-center`: `home_model` (lists, search order, the reviewed
  command, the summary, a .deb's plan and missing libraries) and the wizard's home
  choice, also for a .deb; `home_ui` and `wizard` import.
- Hand test in WSL with the internet: Arch's figlet, neofetch from the AUR (its
  signing key fetched), xeyes on X11, a local PKGBUILD, remove.

## Addendum: `tulsi home yay` (2026-12-08)

- **Why:** `tulsi home install` handles Arch repositories and the AUR cleanly with
  built-in PKGBUILD review, but users who need urgent or niche AUR software sometimes
  want `yay`'s full interactive CLI (diff menus, clean builds, VCS `-git` tracking,
  split-package flags).
- **How (`tulsi_home/sudo_bridge.py`):** `yay` runs in rootless `user` mode (where
  `makepkg` requires non-root and `/usr` is read-only) with `--sudo` pointed at a
  per-run host Unix socket bridge (`$XDG_RUNTIME_DIR/tulsi-home-sudo-*/sudo.sock`,
  mode `0600`) passing TTY file descriptors over `SCM_RIGHTS`.
  - The host bridge **allowlists `pacman` only**, automatically bind-mounts local
    `pacman -U` package directories read-only into `admin` mode, and runs canonical
    `core.admin_argv`.
  - `yay-bin` is installed lazily into `~/.local/system` on first `tulsi home yay`
    invocation (linking natively against Arch's `libalpm` without pulling a Go
    toolchain).
  - Mutating `yay` calls take a pre-change Btrfs snapshot (`before: yay …`) and
    reconcile `normalise_modes`, `state.json`, and `.desktop`/`~/.local/bin` exports
    on exit. Read-only queries (`-Ss`, `-Si`, `-Q*`, `-h`, `-V`) skip snapshots.
  - `tulsi home shell` runs with the same bridge and a `yay` shell function so `yay`
    works interactively inside the home shell as well.
