# ADR 0044: fresh-o, TulsiOS's hard fork of Fresh

Status: accepted (2026-11-27). Amends ADR 0031 (Fresh as EDITOR).

## Context

Fresh is TulsiOS's terminal editor (ADR 0031): EDITOR and VISUAL for everyone, and
in the app menu. It is capable, but it isn't at 1.0. TulsiOS needs fixes on its own
schedule, and upstream moves slowly on what TulsiOS needs. Fresh also checks
upstream's releases at startup and sends anonymous telemetry to upstream's server
by default. TulsiOS turned that off with a wrapper flag, but a fork shouldn't send
its users' data to another project at all.

## Decision

- **Hard fork:** [`lukskrp/fresh-o`](https://github.com/lukskrp/fresh-o), a
  standalone public repository (not a GitHub fork), with Fresh's full history and
  taken at **v0.5.9**, the release TulsiOS shipped.
  - GPL-3.0-or-later, as Fresh. Fresh's credit and copyright notices are kept.
  - `FORK.md` lists what differs and how upstream is followed: Fresh is only a git
    remote to read and cherry-pick from. fresh-o doesn't depend on it, and may
    diverge.
  - Releases are tagged `v<Fresh base>-o<n>`, starting with `v0.5.9-o1`.
- **The command stays `fresh`,** whether or not fresh-o is the default editor. It
  works in any terminal, and habits and scripts keep working.
- **First fork changes:** the update check with its telemetry, and self-update, are
  off by default. The repository metadata and the README say what fresh-o is.
- **tulsipkgs:** a new package, `fresh-o` (0.5.9-o1, from the tag). nixpkgs'
  `fresh-editor` (upstream Fresh) stays next to it untouched, so merges from nixpkgs
  don't conflict. The wrapper still passes `--no-upgrade-check`, so a person's own
  config can't turn the check on against upstream's servers.
- **TulsiOS:** `tulsi.editor.package` defaults to `pkgs.fresh-o`.

## Consequences

- TulsiOS fixes the editor itself. Changes go to fresh-o and reach TulsiOS by
  bumping the tag in tulsipkgs, as for Ocimum.
- Upstream's later work isn't picked up automatically. Someone looks at
  `git log v0.5.9..upstream/master` now and then and takes what fits.
- Bug reports from TulsiOS users go to fresh-o, which the wiki says.
- `checks.editor` covers the switch: `fresh` is the editor, and nano is gone.
