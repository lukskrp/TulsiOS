# Programs from other Linux distributions

Some programs are downloaded as a ready-made program file or an AppImage, built for
Ubuntu, Fedora and the like. TulsiOS can't start those directly: it keeps its
programs differently. When you open one, the **Install the TulsiOS Way** window
offers what fits:

- **the Software Center's package**, if TulsiOS has the program: the best choice,
  installed and kept up to date;
- **packaging it** with a Recipe or the Assistant, so it's installed properly;
- **Run Anyway**, to just run it now.

## Run Anyway

**Run Anyway** starts the program once, as it is, in a compatibility environment
that looks like a usual Linux system. Nothing is installed and nothing on your
system changes. Use it for a quick job, or to try something before deciding.

- It runs as you, with access to your files, like any program you start. Run only
  programs you trust, from where their makers publish them.
- It isn't kept up to date, and isn't in the Software Center's History.
- A downloaded file doesn't need to be made executable first.

In a terminal:

```sh
tulsi-run ./some-program --its-options
tulsi-run ~/Downloads/Something.AppImage
```

Running such a program directly in a terminal prints the same hint.

Some programs still won't run this way: ones that need administrator rights, a
driver, or a library the environment doesn't have. For those, and for programs you
use every day, install it the TulsiOS way: ask the Assistant to package it.

Windows programs are different: they run with Bottles (see
[Windows programs](windows-programs.html)).
