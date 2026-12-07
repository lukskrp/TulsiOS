# AI agents and Starah

TulsiOS lets AI coding agents (Claude Code, Codex, Gemini CLI, OpenCode, Antigravity,
Aider, …) work on your computer without handing them your whole account. **Starah**
decides what each agent may do. You set it in **Agent Privileges** (in the app menu, or
`starah-session --show`).

## What an agent may change on the system

Every agent has a **level**, chosen by you. In Agent Privileges, each agent has a slider
running from cool blue (Observe, at the bottom) to warm red (Delegate, at the top). Drag
the knob up for more privilege, or down for less, and let go on a level. The arrow keys
work too. Delegate has a yellow warning sign beside it: an agent there changes almost
everything without asking, so choose it only for an agent you fully trust.

| Level | What the agent does on its own |
| --- | --- |
| 0 Observe | Looks, changes nothing |
| 1 Propose | Nothing: you approve every change (the default for coding agents) |
| 2 Routine | Changes a restart into the previous system undoes: installing software, turning features on or off |
| 3 Administer | Also edits the system configuration and manages services |
| 4 Delegate | Everything an administrator can, except Starah, accounts and passwords |

When a change needs you, the **Agent Request** window opens: it shows what will change.
Reject is the default. Every change, approved or not, can be undone in the Software
Center's History.

## What an agent may see of your files

Agents installed through TulsiOS (the Software Center's **AI Agents** page, or
`tulsi install`) start as **their own account**, not as you, when you run them in a
terminal:

- They see **only the folder you start them in**. Start them in your project:
  `cd ~/code/my-project && claude`. They can't be started in your home folder
  itself.
- What they write there stays **yours**: same owner, same permissions.
- They have **their own home**, with their own logins and settings, separate for every
  person on the computer. The first time, each agent asks you to log in.
- Only your terminal's look and language settings and model API keys
  (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, …) are passed on to them.
- When you close the terminal, the agent stops.

Because they are not you, they **can't**:

- push with git or sign commits (your SSH keys and `~/.gitconfig` aren't there);
- read your other projects, browser data, documents or passwords.

### Opening an agent from the file manager

You don't need to type a command to start one:

1. **Open the window.** In the Files app, right-click your project folder (or an empty
   spot inside it) and choose **Open With Starah…**. On dwm, or from any menu, use
   **Agent Privileges › Open an Agent in a Folder…** and choose the folder.
2. **Pick the agent.** The window lists the agents you installed, each with the level
   it runs at. **Change Levels…** opens Agent Privileges if you want to change that
   first.
3. **Press Open.** The agent starts in a terminal, in that folder, as its own account,
   exactly as if you had typed its command there.

Where an agent can start:

| Folder | Allowed? |
|---|---|
| A folder inside your home, such as `~/Projects/app` | Yes |
| Your home folder itself | Only with **May use my whole home folder** |
| A USB stick or external drive, or a folder on one | Only with **May use USB sticks and external drives** |
| Anywhere else (system folders, `/mnt`, a second internal disk) | No |

If the folder isn't allowed, **Open** stays greyed out. The window, and the tooltip on
**Open**, say which setting would allow it. Both settings are in **Change Levels…**,
under each agent.

On a drive, the agent sees only the folder you started it in, never your other drives
or your home, and it keeps its own logins. Most USB sticks work. A drive formatted as
exFAT or NTFS may not; the terminal then tells you to copy the project into your home.

### Letting an agent use your whole home

If you trust an agent, Agent Privileges has, under each agent, **May use my whole home
folder**. Turning it on asks for your password. The agent then works with your whole
home folder: your logins and settings, your SSH keys (it can `git push`), your other
projects. Its changes to the system still follow its level. Turn it off at any time;
it applies from the agent's next start. In a terminal: `starah home claude on`
(or `off`).

USB sticks and external drives are a separate setting, **May use USB sticks and
external drives**. It also asks for your password, and in a terminal it is
`starah drives claude on` (or `off`). Whole-home access doesn't include drives.

## Remembering your answers (optional)

If you'd rather answer once than every time, Starah can remember. Turn on **Remember my
answers** in Agent Privileges (it asks for the administrator password). From then on, an
agent's request has two more buttons: **Allow Always** and **Deny Always**. **“Always”
means** lets you choose how far the answer reaches:

- only for exactly this, such as one service or one package;
- whenever this agent asks for this permission;
- for every permission of this kind. Sensitive permissions are only ever remembered
  one at a time.

Starah then stops asking about it. Like a personal firewall, the rules grow from your
answers. **Learned Rules…** in Agent Privileges shows them, with how often each was used.
**Forget** one, or all of an agent's, and the agent is asked again. Turned off, every
answer is for that time only (the rules are kept, unused). From a terminal:
`starah learned`, `starah learned forget 3`, `starah approve 12 --always detail`.

Nothing you remember can let an agent change Starah, accounts, or polkit and sudo rules.

## Your own rules

The levels are the same for everyone. If you want something more precise, such as
"Codex may install packages on its own, but nothing else" or "no agent changes the
system at night", write your own **rules**. They are a short script in
[Rhai](https://rhai.rs), a simple scripting language.

- **Open them:** Agent Privileges › **Edit Rules…**, or `starah rules edit` in a
  terminal. Your rules open in your editor (Fresh).
- **Save and close:** Starah checks them first. If something is wrong, it says which
  line and lets you fix it. Nothing broken is ever used. Then it asks for the
  administrator password, and your rules apply to the next thing an agent does. No
  restart is needed.
- **The file:** it is `/etc/starah/rules.rhai`, so you can also edit it with
  `sudoedit /etc/starah/rules.rhai`. If the edited file has an error, the rules before
  it stay in use and Agent Privileges says so.
- **Undo:** `starah rules undo`.
- **Test without risk:** `starah rules test claude org.tulsi.apply --change "+ package vlc"`
  shows what would be decided.

An example:

```rhai
fn decide(req) {
    // Codex may install packages on its own, but nothing else without asking.
    if req.agent == "codex" && req.action == "org.tulsi.apply"
        && req.changes.len() > 0
        && req.changes.all(|c| c.starts_with("+ package")) {
        return "allow";
    }
    // No system administration by any agent at night.
    if req.class == "admin" && (req.hour >= 22 || req.hour < 7) {
        return "deny";
    }
    "default"   // otherwise the agent's level decides
}
```

`decide` answers `"allow"`, `"ask"` (you approve, as usual), `"deny"` or `"default"`.

`req` tells it:
- `agent`, and its `level`;
- the `action` and its `class` (`routine`, `admin`, `sensitive`);
- what a cooperating agent says it wants: `title` and `changes`, for example
  `"+ package vlc"`;
- the time: `hour` and `weekday`.

Whatever your rules say, no agent may change Starah itself, user accounts, or polkit
and sudo rules. A rule that fails asks you rather than allowing.

## ⚠ Agents installed outside TulsiOS

Starah starts an agent under its own account only if TulsiOS installed it. An agent you
installed some other way **runs as you**, with access to all your files:

- with `npm install -g`, `pip`, `curl … | sh`, or a downloaded program;
- run with `npx`, from an editor plugin, or by its full path;
- an agent that is not in the Software Center's list.

TulsiOS still recognises many agents when they try to change the system (Claude Code,
Codex, Gemini CLI, Qwen Code, Crush, Goose, and any agent that follows TulsiOS' agent
instructions), so those changes still go through Starah. But **nothing stops such an
agent from reading or changing your files**.

To be safe, install agents from the Software Center's **AI Agents** page. To check how
an agent runs, ask it to run `id -un`: under Starah the answer is `starah-NAME`, not
your user name.

## Iron-Jarvis

**Iron-Jarvis** (on the AI Agents page, under **Agent apps**) is an agent with a
dashboard in your browser. It is especially good at browser workflows, and also runs
coding agents, tools and scheduled automations.

- **Installing it:** it is source-available, not free software (Apache 2.0 with the
  Commons Clause), so the Software Center shows its licence and asks you to accept it
  first.
- **Starting it:** run `iron-jarvis` in a terminal, in a project folder, or use
  **Open With Starah…** on the folder. Like other agents, it runs as its own account,
  `starah-iron-jarvis`, and sees only that folder. The dashboard opens at
  `http://localhost:3000`.
- **Its models:** add a provider's API key or sign in to Claude Code or Codex in its
  settings, or point it at a local model (Ollama, vLLM).
- **Its browser add-on:** this is what lets it work in your tabs. In Chromium, Chrome or
  Edge, open the extensions page, turn on Developer mode, choose **Load unpacked**, and
  pick the folder `iron-jarvis` prints when it starts.

⚠ **The add-on works in your own browser,** where you're signed in to your accounts.
Starah keeps the agent away from your files, but not from the tabs you let the add-on
use. Load it only if you trust Iron-Jarvis with them.

## Running models on this computer

The Software Center's **Local AI** category lists engines that run models here,
privately, offline once a model is downloaded. Install picks the build for your graphics
card.

| Engine | Good for | Needs |
| --- | --- | --- |
| Ollama | the easiest start: `ollama run MODEL` | enough memory for a model |
| llama.cpp | the engine under many others | a GGUF model file |
| Strata | very large mixture-of-experts models on a gaming PC | an NVIDIA RTX 20-series or newer card, or an AMD RX 7000 or 9000 card, and plenty of memory |
| Basalt | Strata tuned for NVIDIA's newest cards | an NVIDIA RTX 50-series card |
| Radiance | AMD's newest cards, several models at once | an AMD RX 9000 card for full speed (it also runs on the processor) |
| vLLM, mistral.rs | servers for apps and many requests | a graphics card helps |

Jan, KoboldCpp and Unsloth Studio are desktop apps with an engine built in. Open WebUI, a
chat in your browser for any of the engines, and LM Studio are in the **Unfree** section:
their licences aren't free. Not sure what fits? **AI Agents › Check What My Computer Can
Run…**

## Also good to know

- Agents can reach the internet: they need it for their models.
- An agent you run without a terminal (from a script or an editor) runs as you; its
  system changes still go through Starah.
- Starah keeps a record of what agents did: `starah audit`.
- Local models (Ollama, llama.cpp) and what your computer can run: the Software Center's
  AI Agents page, **Check What My Computer Can Run**.
