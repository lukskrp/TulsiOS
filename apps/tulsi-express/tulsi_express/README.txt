Express
=======

This folder holds programs you want as soon as they're released: the newest
coding agents (Claude Code, Codex, Gemini CLI, …) and developer tools, installed
for you alone by mise, without waiting for TulsiOS to package them.

  tulsi-express add npm:@openai/codex      add a tool (any mise tool)
  tulsi-express list                       what's here, and which versions
  tulsi-express upgrade                    newest versions now
  tulsi-express undo                       back to how it was before the last change
  tulsi-express history                    every change
  tulsi-express remove codex               take a tool out

Or use the Software Center: AI Agents → "Newest now (Express)", and the Express page.

Good to know:
- Express is yours: it isn't part of TulsiOS's History, but has its own Undo,
  and File History's snapshots of your home include it.
- Tools here come first on your PATH, before the ones TulsiOS installed.
- Coding agents from here still start under Starah, with the level you chose for
  them. They can run what's in this folder but never change it.
- Node, Python, uv and Bun come from TulsiOS (the Nix store); mise only adds the
  tools themselves. Programs built for other distributions run in the same
  compatibility environment as Run Anyway.

Don't edit .mise/ or bin/ by hand; tulsi-express keeps them in step with mise.toml.
More: the TulsiOS Wiki's "Express" page (tulsi-wiki express).
