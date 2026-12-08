# TulsiOS translation glossary

The brief for everyone who translates `po/<code>.po` (people and machine
drafts alike). Read it before the first batch, and follow it exactly.

## Keep these untranslated (product and project names)

TulsiOS, Ocimum, Ocimum Desktop, SonicDE, XLibre, Starah, Express, Nix, NixOS,
Arch Linux, AUR, Linux Mint, Calamares, Flatpak, Fresh, Lanzaboote, Ollama,
Claude, Codex, OpenCode, Gemini, MCP, A2A, Rhai, Git, btrfs, rsync, Tailscale,
Firefox, Brave, Steam, Heroic, Lutris, Bottles, Telegram, WhatsApp, Discord,
Zoom, Microsoft Teams, RustDesk, LocalSend, VLC, Ladybird, Zed, Windows, Karere,
Iron-Jarvis, dwm, Wayland, X11, USB, GTK, Qt, PDF, AI.

Keep "AI" as it is. Keep a product name in its own script, even where the
language transliterates it elsewhere.

## Terms to keep the same across the whole catalogue

| English | Use |
|---|---|
| Software Center | the app the person installs software from |
| Agent | an AI agent running on the computer |
| Agent Request | Starah's window asking a person to allow something |
| Agent Privileges | the Starah settings page |
| Level, Observe | Starah's privilege levels; Observe is the lowest |
| Rule, Learned Rules | a rule Starah learned from a person's answers |
| Recipe | an installable piece of software in the Software Center |
| Snapshot | a saved copy of the system or home folder, used to undo |
| Undo | take back the last change |
| Backup | a copy of the files and software list, on a USB drive |
| Home System | the separate userland installed for one person |
| Express | the folder of newest tools and agents |
| Firewall, Home, Public | the network profiles |
| Windows Box | the Windows virtual machine |
| Drivers | hardware drivers, as in the Drivers app |

Use the same translation for a term every time it appears.

## Rules that must hold

- Placeholders stay exactly as written: `{name}`, `{count}`, `%s`, `%d`. Do
  not translate what is inside the braces, and do not add or remove one.
- Markup stays as written: `<b>...</b>`, `<big>`, `<tt>`. Keep the tags, and
  translate only the text between them.
- A string that starts with `\n` keeps the newline at the start.
- Keep punctuation that matters to the layout: a trailing colon, an ellipsis
  (`…`), the em dash `—`, and the final period when the English has one.
- Keep the length near the English: a button or menu label stays short. A
  tooltip or a sentence can be longer, but not much longer.
- Plurals: translate every form asked for by the catalogue's header. Use the
  number forms the language needs, with `{count}` kept in every one.
- Do not translate commands (`tulsi install`, `nix build`), file paths, option
  names (`--home`), or the text of a `$ ` example.
- Where the English is ambiguous or a string is only a word (for example
  "Back"), choose the sense from the `comment` field and the `source` file.
- Use the register that software in the language normally uses for buttons
  and messages: polite form, and infinitive or noun for button labels, as the
  language does.

## Drafts

Every machine-made entry is imported with the `fuzzy` flag, so the build
ignores it until a native reviewer removes the flag. Do not remove the flag
yourself. If you are not confident in a translation, leave the entry out of
the batch rather than guess: an untranslated string falls back to English,
and a wrong one misleads the person.
