# ADR 0052: Open With Starah

Status: accepted (2026-11-30).

## Context

- **Agents installed through TulsiOS already run under Starah** when started in a
  terminal (ADRs 0026, 0028): `claude` in a project folder becomes
  `starah run --interactive --agent claude -- claude`.
- **To start one, a person must know to do that:** open a terminal, `cd` to the project
  and type the agent's command. Nothing in the desktop pointed there.
- A person testing 0.2.0 asked for an "Open With Starah" entry in the file manager that
  opens a Starah window to pick an installed agent.
- **An agent's level is one setting for that agent.** Changing it asks for the
  administrator password (`SetPolicy`), so a per-launch level isn't available.
- **dwm has no file manager.**

## Decision

- **`starah-session --launch [FOLDER]`** (Starah) opens the **Open With Starah** window
  in the running session instance. A second process hands the folder over through the
  `launch` action.
  - **The window shows:**
    - the folder, with **Choose Another Folder…**;
    - the installed agents, each with its description and current level ("Level 1 ·
      Propose: …");
    - **Change Levels…**, which opens Agent Privileges, the existing window that asks
      for the password;
    - **Open**.
  - **The level isn't chosen here** (the person's decision): the agent runs at the level
    already set for it.
  - **Open** runs `starah run --interactive --agent NAME -- COMMAND` in that folder, in
    the desktop's terminal (`tulsi-terminal` on TulsiOS). If the agent fails to start,
    the terminal stays open with its message.
  - **The folder rule is checked before anything starts,** with the broker's own rule
    and wording: a project folder inside your home, not the home itself (unless that
    agent may use your whole home), and not inside snapshots. Open stays disabled and
    the window says why, and what would let it start there: the setting to turn on in
    Change Levels…, also as the disabled Open button's tooltip. The broker checks again.
  - With no folder given, the window asks for one first.
- **Which agents:** Starah agents gain an optional `command` (`services.starah.agents.<name>.command`,
  passed through `GetPolicy`). The window offers agents whose command is installed.
  - TulsiOS sets it for every gated agent to its CLI's main program (`claude`,
    `codex`, `gemini`, …), in `nix/modules/agent-gating.nix`.
  - The `terminal-agent` fallback has none, so it isn't offered.
- **Where it appears:**
  - **Nemo:** right-clicking a folder (`starah-open-folder.nemo_action`, `%F`) or a
    folder's background (`starah-open-here.nemo_action`, `%P`). Both are hidden if
    `starah-session` is missing.
  - **SonicDE's file manager** (KIO): a service menu on folders (`starah-open.desktop`).
  - **Every desktop, dwm included:** the Agent Privileges menu entry's action **Open an
    Agent in a Folder…**.
  - The starah-session package installs all of these; `tulsi.fileActions` already links
    `share/nemo` and `share/kio`.

### USB sticks and external drives

Added after the first version, at the user's request: drives get their own permission,
apart from whole-home access.

- **The setting:** **May use USB sticks and external drives**, under each agent in Agent
  Privileges (`SetDriveAccess`, `starah drives AGENT on|off`).
  - It is set for each agent and each person, and is off by default.
  - It asks for the administrator password, and the change is audited (`drive-access`).
  - Whole-home access doesn't include it, and it doesn't include whole-home access.
- **Which folders:** a drive folder is `/run/media/PERSON/DRIVE` or a folder in it, where
  udisks2 mounts removable media for Nemo and Sonic alike.
  - `/run/media/PERSON` itself (all the drives at once) is refused.
  - Other folders outside the home are still refused: `/mnt`, a second internal disk,
    the system.
- **What the agent sees:** only that folder, through the same idmapped bind mount as a
  project folder, and with its own home and logins even when it may use the whole home.
  - The unit gets `TemporaryFileSystem=/run/media`, so the person's other drives are
    hidden and the agent's user can reach the shared one.
- **Drive formats:** idmapped mounts need the filesystem's support. FAT (most sticks),
  ext4, btrfs and xfs have it. If a drive's format doesn't (possibly exFAT or NTFS), the
  agent isn't started, and the message names the format and suggests copying the project
  into the home.

## Consequences

- An agent can be started where the files are, without a terminal command, and the
  person sees its level before it starts.
- **New strings** are in Starah's `po/starah.pot`. Its 78 translations show them in
  English until they're translated.
- The level stays a setting for each agent, as before; Change Levels… is one click away.

## Testing

- **Starah unit tests** (`tests/test_model.py`):
  - which agents are offered (has a command, and it's installed);
  - the folder rule: the project, the home with and without whole-home access, outside
    the home, a sibling with the same prefix, snapshots, missing folders;
  - the terminal command;
  - drives: refused until allowed, whole-home access isn't enough, never all of
    `/run/media/PERSON`, never someone else's.
- **Starah's `checks.agents`** (a FAT disk mounted as udisks2 would):
  - a session on the stick is refused until `starah drives tester on`, even with
    whole-home access;
  - once allowed, the agent works in the stick and in a folder on it;
  - it sees only that drive, none of the home, and its files stay alice's.
- **`checks.starah-open`** (Ocimum, with a stand-in `claude`):
  - the Nemo and KIO entries are installed;
  - `--launch /home/alice` refuses before anything starts, and names the whole-home
    setting;
  - `--launch` on a USB stick refuses and names the drives setting. Once that setting is
    on, launching the same folder updates the same window, and Open starts the agent on
    the stick;
  - `--launch ~/proj` and Open start the agent as `starah-claude` in `/home/alice/proj`,
    and the file it writes stays alice's;
  - screenshots of both windows.
