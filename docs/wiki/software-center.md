# The Software Center

The Software Center installs and removes software. It asks before every change,
and every change can be undone.

On SonicDE the Software Center is made with Qt and Kirigami, like the rest of that
desktop, and does the same things in the same places: the pages, Try, and the
“Install the TulsiOS Way” window. Its keys are the same too.

## Finding software

The column on the left has several ways to look around:

- **Featured:** a short list of good software to start with.
- **Categories:** Internet, Office, Graphics & Photos, Audio & Video, Games,
  Education, Development, Local AI, System & Utilities, Accessibility and Science. Each
  is a hand-picked list of free desktop apps, best first.
  - **Local AI** has engines and apps that run AI models on this computer. Each says
    what it needs: some need a particular graphics card. Install picks the build for
    your graphics card (NVIDIA, AMD or other).
- **Unfree:** proprietary software, such as Google Chrome, Spotify, Discord, Zoom,
  Visual Studio Code and LM Studio. Its code can't be seen or changed by others.
  Installing one shows its licence and asks you to accept it first. Everything else in
  the Software Center is free software.
- **All Software:** everything TulsiOS can install, A to Z, 50 at a time.
  - **Previous** and **Next** turn the pages.
  - The letters at the top jump straight to a letter.
  - Libraries and language packages (such as `python3Packages.requests`) are hidden.
    Turn on **Show libraries and language packages** to list them too.

To find something by name or by what it does, use **Search**, e.g. “video player”
or “gimp”.

A small **Qt** beside an app's name (on SonicDE: **GTK**) means it is made with the
toolkit your desktop doesn't use, so it brings that toolkit's libraries along: more
disk space and memory. Point at it for details. See
[One toolkit family only](media-and-files.html#one-toolkit-family-only).

**Ladybird (alpha)**, on the Featured page, is a new browser with its own engine.
It is early: keep Brave Origin, the browser TulsiOS comes with, for your bank and the
sites you rely on.

**AI Agents** lists coding agents and local AI models (see
[AI agents and Starah](ai-agents.html)).

## Installing and removing

- **Install** or **Remove** on any row shows what will change and asks you to confirm.
- The change takes a little while: TulsiOS builds the new system and switches to it.
  The progress shows at the bottom of the window.
- **Undo** in the message afterwards takes it back. **History** lists every change,
  and any of them can be undone.
- **Installed** lists what you added, **Extensions** your browser extensions, and
  **Updates** new TulsiOS releases (see [Updating](updating.html)).

## Software that isn't listed

**Install from a File or Link…** (on the Search page) handles a downloaded program or
a link, step by step. See
[Programs from other Linux distributions](other-linux-programs.html) and
[Windows programs](windows-programs.html).

You can also open a page directly from a terminal, for example
`ocimum-software-center --page cat-games` or `--page all`.
