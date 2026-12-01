# ADR 0057: Try a package before installing it

Status: accepted (2026-12-01).

## Context

- **Other distros can't do this cheaply:** to see what an app is like, you install it
  and remove it again. With Nix a package can be fetched into the store and run without
  being added to the system, a profile or anything a later rebuild keeps.
- **The Software Center had Install and Remove only.** tulsid's package index named
  packages, but not the program each one runs (`meta.mainProgram`).

## Decision

- **The index carries `mainProgram`** as a sixth field of each row (`""` if the package
  doesn't say). tulsid and its clients pass it on as `PackageInfo.mainProgram`. Older
  five-field indexes still load.
- **A Try button** sits beside Install on a package row when the package:
  - is free;
  - comes from nixpkgs (not a package made on this computer);
  - isn't installed;
  - names its program.

  Unfree packages keep their licence step: they are installed, never tried.
- **`tulsi-try ATTR PROGRAM`** (in the Software Center package) runs as the person, with
  no tulsid, polkit or rebuild involved:
  - It runs `nix build --no-link --print-out-paths nixpkgs#ATTR`. `nixpkgs` is the
    flake registry entry NixOS pins to the system's own source, so it is the same
    version Install would give, usually from the binary cache. Its progress lines show in
    a small window.
  - It then runs `PROGRAM` from that store path: directly for a package with a menu
    entry, otherwise in a terminal (GNOME Terminal, Konsole, st or xterm) that waits
    for Enter.
  - The window says it isn't installed and offers **Install**, which hands over to the
    Software Center's own install, with its confirmation.
- **Nothing is installed:** no GC root, no profile, no state.json change. Nix's usual
  clean-up removes the download later.
- **Try is not a sandbox,** and doesn't say it is: the program runs as the person, as an
  installed one would. It is offered for exactly the packages Install offers, from the
  same source.

## Consequences

- People can see an app before it becomes part of their system, and undoing a try is
  just closing it.
- Rows built from the curated lists (Featured, categories) get Try once their details
  come from tulsid; plain rows without details don't show it.
- A try needs the network or the binary cache, like installing; offline it fails with
  Nix's message.
- `checks.software-center` runs `tulsi-try` with a stand-in `nix` and checks that the
  program runs and state.json doesn't change.
