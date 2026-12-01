# Maintaining TulsiOS

AI agents, inference engines and models change every few weeks. TulsiOS keeps up by
automating what can be automated and leaving people the decisions. This page is the
routine; [RELEASING.md](RELEASING.md) is how a release is cut.

## What happens on its own (GitHub, tulsipkgs)

| Workflow | When | What |
| --- | --- | --- |
| `tulsi-sync` | daily | merges upstream nixos-unstable into `tulsi-unstable`, if it builds; a conflict opens an issue |
| `tulsi-agents` | every 6 hours | a new release of an agent CLI in `ci/tulsi/agents.txt` becomes a pull request (built and smoke-tested), or an issue if it breaks |
| `tulsi-build` | on push | builds what changed and pushes it to the TulsiOS cache |

Packages nixpkgs maintains (Ollama, llama.cpp, vLLM, most of the system) arrive through
`tulsi-sync`. The best way to have less to maintain is to get a TulsiOS package into
nixpkgs: its updates then come the same way.

## Every week: `scripts/upkeep.sh` (in WSL)

What GitHub's runners can't do (CUDA and ROCm builds, and building the system after
the tulsipkgs pin moves) runs on the maintainer's machine:

```sh
scripts/upkeep.sh                 # everything; the report is in ~/upkeep/DATE.md
scripts/upkeep.sh --dry-run       # catalogues and GitHub only, a minute
scripts/upkeep.sh --install-timer # run it every Sunday at 03:00 while the machine is on
```

1. **Engines** (`ci/tulsi/engines.txt` in tulsipkgs: Strata, Basalt, Radiance,
   Iron-Jarvis, pdf-inspector). Each package's update script finds the newest release;
   it's then built and smoke-tested without a GPU (`passthru.tests.smoke`), and
   committed on `upkeep/DATE` in `~/tp-upkeep`. A failure leaves that package as it
   was and is in the report.
2. **TulsiOS against that tulsipkgs** (`~/tulsi-upkeep`): the system closures and a
   quick set of VM checks. `--sonic` also builds SonicDE's cache (hours on a new Sonic
   release); `--checks "…"` picks the checks.
3. **Catalogues**: each JSON file the Software Center ships has `reviewed` and
   `review_every_days`. The report lists those due, with what to look at.
   `checks.ai-agents-index` makes sure every file has both.
4. **GitHub**: agent pull requests and update issues waiting (read-only, with `gh`).

It never pushes to git. The report ends with the commands to publish: push the engine
commits, move TulsiOS's `flake.lock` to that tulsipkgs, and push the built closures to
the cache (or run it with `--push-cache`). Then merge the agent pull requests after a
look at their changelogs.

## Adding a package

Before TulsiOS packages something new, check that it:
- **is maintained:** releases in the last months, and issues get answers;
- **has a licence that allows it:** free licences go in free categories; anything else
  goes on `tulsi.daemon.unfreeApps` with its licence;
- **works:** build it and run it. Stars and news coverage are not evidence. nvdriver
  looked ready and built only a diagnostic module;
- **is something people ask for**, or fills a gap the Software Center has.

Then:
- give it a `passthru.updateScript` and a `passthru.tests.smoke` that runs without a
  GPU;
- add it to `engines.txt` (or `agents.txt` for a free agent CLI with `--version`);
- consider sending it to nixpkgs.

## Removing one

A package with no release for a year, an archived repository, or a licence that
changed is removed:
- take it off the catalogues and the lists above;
- keep it in tulsipkgs for one release, with a warning, so installed systems keep
  building;
- then remove it.
