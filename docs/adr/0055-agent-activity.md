# ADR 0055: Agent Activity, what agents did with an Undo

Status: accepted (2026-12-01).

## Context

- **Starah decides what agents may do (ADR 0011), but people couldn't easily see what
  agents did.**
  - Starah's audit log (`/var/lib/starah/audit.jsonl`) had every check, request and
    session, but only `starah audit` read it.
  - tulsid's commits named the agent (`Tulsi-By: starah-<agent>`, ADR 0026), and any
    change could be undone (ADR 0015).
  - Nothing tied an agent's change to who approved it.
- **An agent in an interactive session works on the person's own files** (ADR 0052:
  their project folder, a drive folder, or their whole home). Those changes are outside
  NixOS generations, so `tulsi undo` can't take them back. File History (ADR 0027) only
  had hourly snapshots.
- **This is TulsiOS's strongest promise to people wary of AI on their computer:** every
  agent change can be seen and undone.

## Decision

- **tulsid records each agent change in Starah.**
  - After committing a change asked for by a `starah-*` account, tulsid calls a new
    root-only method, `org.starah.Broker1.Record(user, action, change, summary)`.
  - Starah writes a `change` entry to the audit log: the commit, and who let it through.
    That is either the person who approved the request (the latest approved request for
    that agent and action, while its approval could still be in use) or "the agent's
    level" / "your rules".
  - The agent never supplies this link itself, so it can't misstate it.
  - The call is best effort: without Starah there is simply no record.
- **Snapshots around agent sessions.**
  - Starah has a new option, `services.starah.homeSnapshots`, holding a snapper command.
    TulsiOS sets it whenever `tulsi.homeSnapshots` is on.
  - With it set, an interactive session on a folder under /home gets a `pre` snapshot
    before the agent starts and a `post` snapshot when the session ends. They are taken
    by `starahd --snapshot` as root, in a transient unit, because starahd itself can't
    see /home.
  - Both numbers go in the audit log (`snapshots` entry).
  - snapper keeps the newest 50 such snapshots (`NUMBER_LIMIT`).
  - Folders on drives (`/run/media`) get no snapshots.
- **The Agent Activity app** (`tulsi-agent-activity`, in the File History package)
  joins the audit log with tulsid's history. It shows, newest first:
  - **System changes by any agent.** These change everyone's computer. Each says who
    approved it and has an **Undo…** button, which hands over to the Software Center's
    new `undo-change` action: the same plan, confirmation and progress as its History
    page. Undone changes are shown struck through.
  - **Sessions the viewer started.** Expanding one lists the files it added, changed or
    removed in the viewer's home (`snapper status pre..post`). Each file has **Put
    Back**, which uses File History's `restore`: an added file goes to the trash; a
    changed or removed one comes back from the pre snapshot, after what is there now
    goes to the trash.
  - **Requests an agent was refused,** by its level, the rules or the person (read only).
  - `tulsi-agent-activity --list [--files]` prints the same as text.
- **Where to find it:** the main menu, the Welcome window, and an **Activity…** button
  in Starah's Agent Privileges window (shown when the app is installed).
- **Who sees what:** agents can't read the audit log, so they can't open the app. People
  see every agent's system changes, but only their own sessions and their own files.

## Consequences

- An agent's system changes and its changes to a person's files can both be seen and
  undone from one place, and each says who allowed it.
- Without home snapshots (/home not on btrfs, or the history off), sessions are listed
  but their files can't be. The app says so and points to File History.
- Snapshots are taken around a whole session, not per file, so **Put Back** returns a
  file to how it was before the session started.
- Follow-ups:
  - the system changes non-interactive agents make outside tulsid (e.g. `systemctl`
    through polkit) are listed only as audit entries, without an undo;
  - showing a diff of a changed text file.
