# ADR 0061: Express

Status: accepted (2026-12-02). Amends ADR 0012 (how agent CLIs are updated) and
ADR 0023 (AI onboarding: "TulsiOS can't use mise").

## Context

- **Agent CLIs release several times a week.** tulsipkgs' fast track (ADR 0012) runs
  every 6 hours, but a pull request still needs a human merge and a build in the cache:
  hours, sometimes days. Some people want a release the moment it's out.
- **ADR 0012 turned mise down for agents.** It rejected it as the system's way to
  install them, for three reasons:
  - no History and no Undo;
  - unpinned binaries;
  - an agent could replace its own binary.

  That stays true for the system. This ADR gives each person a lane of their own
  that answers those three points.
- **What TulsiOS had:**
  - **Home is the person's**; imperative there is fine (ADR 0042, 0049).
  - **The Nix store** is shared by everyone.
  - **Run Anyway's compatibility environment** (ADR 0049) runs programs built for
    other distributions.
  - **nix-ld is deliberately off.**
  - **Agent gating** (ADR 0026, 0028) only wraps agents installed the TulsiOS way.
  - **Starah's sandbox** hides the home folder from agents.

## Decision

- **`~/Express`**, a default folder next to Documents and Downloads:
  - made at login (`tulsi-express-folder`, a user unit), with a README;
  - bookmarked in the file managers (GTK bookmarks, KDE places). Bookmarked once: if
    the person removes it, it stays removed.
- **`tulsi-express`** has **mise** install **any mise tool** there: npm and pipx
  packages, language versions, prebuilt programs.
  - Commands: `add`, `remove`, `upgrade`, `list`, `history`, `undo`, `registry`, plus
    `mise …` for mise itself.
  - It is the person's: Starah agents can't add to it.
- **The runtimes come from the Nix store.** `tulsi-express-env` is Run Anyway's
  buildFHSEnv plus mise, Node, Python, uv, Bun, git and CA certificates. mise works
  inside it and so does everything it installs.
  - mise only adds the tools themselves, and prebuilt programs start without nix-ld.
  - Inside it, `/usr/bin` comes first, so TulsiOS's npm and pip install shims
    (ADR 0013) don't intercept mise.
- **Pinned, with History and Undo:**
  - **Pinned:** `~/Express/mise.toml` holds exact versions. A tool added without a
    version, or `@latest`, *follows its newest release* (`.express.json`); one added
    with a version stays at it.
  - **History:** `~/Express` is a small git repository of those two files. Every add,
    remove, upgrade and undo is a commit, so `tulsi-express history` lists them.
  - **Undo:** `tulsi-express undo` reverts the last commit. The versions of the last 3
    states stay installed, so Undo is instant and works offline. Older ones are pruned.
  - **Snapshots:** home snapshots (ADR 0027) cover Express too.
- **Shims, not mise, at run time:**
  - `~/Express/bin` holds one shim per program (from `mise bin-paths`). It comes first
    on PATH (`environment.extraInit`, once it exists), so an Express tool is the one
    used.
  - **A shim runs the program's own file** in the environment, with the tools' folders
    first on PATH (`bin/.paths.json`). Nothing calls mise or writes to `~/Express`
    when a program starts.
- **Agents from Express still start under Starah:**
  - **The shim:** a program named in `data/agent-clis.json` gets agent-gating's
    wrapper. In a terminal that is `starah run --interactive --agent NAME -- tulsi-express run …`;
    otherwise it runs with `TULSI_AGENT=NAME`.
  - **An agent's own Starah account is declared when the person adds it.**
    - `tulsi-express add` asks TulsiOS (`tulsi config`: the administrator's password,
      a change in History) to add it to `tulsi.agentGating.extraAgents`.
    - Until then, and if that is declined, the shim starts it as `terminal-agent`, the
      account for agents Starah doesn't know. It still runs under Starah.
    - Declaring every possible Express agent up front would fill Starah Setup with
      agents the person never installed. That was tried, and `checks.starah-setup`
      showed it.
  - **Starah gained `services.starah.readOnlyHomePaths`.** TulsiOS sets it to
    `Express`, so sessions see `~/Express` read-only (`BindReadOnlyPaths`).
  - **The agent can run its Express install but can't change it:** neither its own
    binary nor anything else there.
  - **Auto-updaters are off** (`DISABLE_AUTOUPDATER=1`, …): Express updates the
    agents.
- **Unfree agents** (Claude Code, Crush, Copilot, Amp):
  - Their licence (`licence` in agent-clis.json) is shown once before they're added.
  - `--accept-licence` records it in `.express.json`.
  - An agent can't accept one (ADR 0054's rule).
- **Fast:**
  - A user timer (`tulsi.express.updateInterval`, hourly by default) moves tools that
    follow their newest release to it, one commit each, with a notification.
  - `tulsi-express upgrade` runs at once.
- **Where people meet it:**
  - **The AI Agents page:** "Newest now, with Express", one row per agent with an
    Express spec: Newest Now (Express), Update, Remove.
  - **The Express page** in the Software Center: each tool with its version and
    programs, Update All, Undo Last Change, History, and Add a Tool…, which searches
    mise's registry.
  - **The wiki** has an "Express" page.
- **Specs live in one place:** the `express` field of `data/agent-clis.json`. The
  Software Center, `tulsi-express` and the gating module all read that table.

## Consequences

- **The newest agent is a click or one command away,** minutes after its release,
  for the person who wants it. Everyone else keeps the packaged, cached version.
- **Express is outside the system's History and Undo.** It has its own: its git
  history, kept versions and home snapshots.
- **Express tools come first on PATH.** Someone who adds `node@22` gets that Node in
  every terminal. The README and the Express page say so.
- **Not reproducible like the system:** a mise tool is whatever its registry serves.
  The exact versions are written down, so a state can be restored as long as the
  registry still serves them.
- **Space:** npm packages and prebuilt programs take room in the home folder, and
  in its snapshots.
- **The environment** (Run Anyway's libraries plus the runtimes) is one more
  closure, about 500 MB. It is only on desktops (x86-64), and shared by everyone.

## Verification

- **Unit tests,** with stand-ins for mise and the environment
  (`apps/tulsi-express/tests`):
  - specs, add, pinning and following the newest;
  - shims (the agent route through Starah, ordinary tools as the person);
  - run reads only `~/Express`;
  - unfree licences, which only the person can accept;
  - upgrade as one commit, undo offline, pruning;
  - mise's environment, and the bookmarks.
- **Starah:** `read_only_binds` (only real folders inside the home, no links out)
  and the `BindReadOnlyPaths` property.
- **The Software Center:** Express specs from agent-clis.json, and each one on the AI
  Agents page.
- **`checks.express`,** offline, with a local npm registry. Its stand-in agent runs a
  prebuilt, non-Nix ELF. It checks:
  - `~/Express`, the README, the bookmark, PATH and the timer at login;
  - `add` through mise with Node from Nix;
  - the foreign program runs in the environment;
  - in a terminal the agent starts as `starah-codex` in the project, sees `~/Express`
    read-only and not `~/private`;
  - upgrade, and undo with the registry stopped;
  - an agent can't add.
- **By hand (internet):** Claude Code and Codex (a native binary) from Express, run
  through Starah in a project, then upgrade and undo.
