# ADR 0059: Weekly upkeep, run locally

Status: accepted (2026-12-01).

## Context

- **AI agents, inference engines and models change every few weeks.** TulsiOS is
  maintained by one person.
- **tulsipkgs already automates part of it:**
  - `tulsi-sync` merges nixpkgs daily;
  - `tulsi-agents` fast-tracks six agent CLIs;
  - `tulsi-build` fills the cache.
- **Three things fell behind:**
  - **TulsiOS's `flake.lock` drifts.** It pinned tulsipkgs at e69d084 while
    `tulsi-unstable` moved daily, so each bump became a large rebuild on someone's
    machine.
  - **The engines TulsiOS packages itself** (Strata, Basalt, Radiance, Iron-Jarvis,
    pdf-inspector, ADR 0053) had no update scripts. Their CUDA and ROCm builds are too
    big for GitHub's hosted runners.
  - **Nothing said when a catalogue was out of date.** The Software Center ships its
    model examples, agent list, categories, Featured and Windows equivalents as data.
- **The maintainer chose local scripts** over a self-hosted runner or more GitHub
  workflows.

## Decision

- **Engines:**
  - each gets `passthru.updateScript` (nix-update; Iron-Jarvis also updates its
    dashboard's and add-on's pnpm hashes);
  - each gets `passthru.tests.smoke`, which needs no GPU (Iron-Jarvis's is its health
    test);
  - they are listed in tulsipkgs' `ci/tulsi/engines.txt`;
  - `ci/tulsi/agent-update.sh --test-attr` updates, builds and runs `tests.smoke`, or
    the build alone. The agent workflow is unchanged.
- **`scripts/upkeep.sh`**, run weekly in WSL (optionally from a systemd user timer):
  - updates the engines on a tulsipkgs worktree branch, `upkeep/DATE`, one commit each;
  - builds TulsiOS's closures and a quick VM set against it;
  - lists overdue catalogues and the pull requests and issues waiting on GitHub;
  - writes a report ending with the publish commands;
  - never runs `git push`, and pushes to the cache only with `--push-cache` after
    everything passes.
- **Catalogues** carry `reviewed` and `review_every_days`: 60 days for models and
  agents, 180 for the rest. `checks.ai-agents-index` checks that the fields are
  well formed; the script judges which are overdue, since a Nix build can't know the
  date.
- **`docs/MAINTAINING.md`:**
  - the routine;
  - what's automatic and what isn't;
  - criteria for adding a package (maintained, licence, works, wanted) and for removing
    one.

## Consequences

- One command a week keeps engines, the pin and the cache current. The maintainer
  reviews and publishes.
- Builds happen only when the machine is on; a missed week is caught up the next.
- The script tests TulsiOS's committed `HEAD`, not uncommitted work.
- The engines in `engines.txt` must be on `tulsi-unstable` for the script to update
  them, so they need committing and pushing first.
- Sending the engines to nixpkgs would hand their updates to `tulsi-sync`; that is a
  separate decision.
