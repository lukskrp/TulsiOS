# ADR 0054: An Unfree section in the Software Center

Status: accepted (2026-12-01).

## Context

- **Unfree software was offered for AI agents only.** tulsid lets a person install an
  unfree package once they accept its licence. The package has to be on
  `tulsi.daemon.unfreeAgents`, which only held agent CLIs (ADR 0023).
- **People ask for proprietary apps.** Chrome, Spotify, Discord, Zoom, VS Code, LM Studio
  and Iron-Jarvis were found only by searching. Installing them failed, because they
  weren't allowed.
- **Featured and the categories offer free software only** (ADRs 0034, 0051).

## Decision

- **A new option, `tulsi.daemon.unfreeApps`**, lists unfree desktop apps. tulsid gets
  `unfreeAgents ++ unfreeApps`, each with the licence from the package's metadata, so
  the licence flow is unchanged:
  - the Software Center shows the licence and asks before installing;
  - an accepted licence is recorded in state.json (`acceptedLicenses`) and allows exactly
    that package;
  - an agent can't accept a licence.
- **An "Unfree" category,** last in the sidebar (`"unfree": true` in `categories.json`):
  - **Its intro** says it is proprietary software, that each app asks for its licence to
    be accepted, and that everything else is free software.
  - **Its rows** are marked "unfree".
  - **The starting list:**
    - browsers: Google Chrome, Microsoft Edge;
    - entertainment and chat: Spotify, Discord, Slack, Zoom;
    - tools: Obsidian, Visual Studio Code, Postman, AnyDesk, Dropbox;
    - AI: LM Studio, Open WebUI, Iron-Jarvis.
- **Steam is not in the list.** It needs the `programs.steam` system module (32-bit
  libraries and udev rules), not just a package. Offering it is a follow-up.
- **`checks.ai-agents-index`** enforces both directions:
  - free categories hold only free software;
  - the Unfree category holds only unfree software, each allowed by
    `unfreeAgents`/`unfreeApps`.

## Consequences

- **Free and unfree software stay apart.** The default pages don't change; proprietary
  apps are one click away, labelled, and need a person's consent.
- **Each list has its own job.** `unfreeApps` decides what can be installed;
  `categories.json` decides what is shown. The check keeps them in step.
- **A downstream system can trim `unfreeApps`** to allow less.

## Testing

- **`tests/test_categories.py`:** the `unfree` flag is loaded, and Unfree is the last
  category and the only unfree one.
- **`checks.ai-agents-index`:** both rules, and a deliberately misplaced entry tried
  once to see it fail.
- **`checks.software-center`:** the Unfree page, with a screenshot.
