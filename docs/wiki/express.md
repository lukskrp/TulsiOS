# Express

Coding agents (Claude Code, Codex, Gemini CLI, …) and developer tools release new
versions all the time. TulsiOS packages them within hours to days. When you want a
release **right now**, use **Express**: it installs the newest version for you alone,
into the **Express** folder in your home, next to Documents and Downloads.

## Getting the newest agent

In the Software Center, open **AI Agents**. Under **Newest now, with Express**, choose
**Newest Now (Express)** next to the agent. That's it: open a terminal and run it
(`claude`, `codex`, `gemini`, …) as usual.

Express keeps it up to date by itself: every hour it looks for a new release and tells
you when it has installed one.

Agents whose makers' terms aren't free software (Claude Code, Copilot, Amp, Crush)
show their terms first; Express adds them once you accept.

## Other tools

Express can install any tool mise knows: languages (`node@22`, `go`, `python@3.13`),
command-line tools (`ripgrep`, `jq`), and npm or Python packages.

- In the Software Center: **Express → Add a Tool…**, then type a name or pick one.
- In a terminal: `tulsi-express add node@22`, `tulsi-express add npm:prettier`,
  `tulsi-express add pipx:httpie`.

A tool added with a version (`node@22`) stays at it. One added without a version follows
its newest release.

## Undo and history

Every change in Express is recorded.

- **Undo Last Change** (or `tulsi-express undo`) goes back one change, instantly and
  without the internet: the versions before stay installed for a while.
- **History** (or `tulsi-express history`) lists every change.

Express isn't part of TulsiOS's own [History](updating.html), because it is yours, not
the system's. [File History](file-history.html) snapshots include it.

## Good to know

- **Express comes first.** A program in Express is used instead of the one TulsiOS
  installed, in every terminal. Remove it from Express to go back.
- **Agents from Express still run under Starah**, with the level you chose for them
  (see [AI agents and Starah](ai-agents.html)). They can run what's in Express but
  never change it, so an agent can't replace itself.
- **Where things come from:** mise downloads the tools from their makers (npm, PyPI,
  GitHub). Node, Python, uv and Bun come from TulsiOS. Programs built for other
  distributions run in the same compatibility environment as Run Anyway (see
  [Programs from other Linux distributions](other-linux-programs.html)).
- **Don't edit `.mise` or `bin` in the Express folder by hand.** `tulsi-express` keeps
  them in step. `mise` itself works in a terminal and installs into Express too.

## Commands

| Command | Does |
| --- | --- |
| `tulsi-express add TOOL` | adds a tool (`npm:@openai/codex`, `node@22`, `pipx:aider-chat`) |
| `tulsi-express list` | what's in Express |
| `tulsi-express upgrade` | newest versions now (`--all` for every tool) |
| `tulsi-express remove TOOL` | takes a tool out |
| `tulsi-express undo` | back to before the last change |
| `tulsi-express history` | every change |
