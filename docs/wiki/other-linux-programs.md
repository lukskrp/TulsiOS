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

## 32-bit programs

Older programs (and some games) are 32-bit. They run too, once the system has
the 32-bit libraries: open the Drivers app and turn on **32-bit graphics
libraries**. Without them, `tulsi-run` tells you where to turn them on instead
of failing with a bare "No such file or directory".

## Always run them this way

If you run such programs often, you can skip the question every time: then a
downloaded program just starts, as if it ran natively. Turn it on in any of
these places (they're all the same switch, yours alone, no administrator):

- in the **Install the TulsiOS Way** window: tick **Always run them this way**
  when you press Run Anyway;
- in the Software Center: open the menu in its header bar and flip
  **Run programs from other distributions automatically**;
- in a terminal: `tulsi-run --automatic on` (`off` to go back, `status` to ask).

It never applies to anyone else on the computer, and assistants running as
agents may not turn it on for you — it's your choice to make. To turn it off
again, use any of the same three places.

Some programs still won't run this way: ones that need administrator rights, a
driver, or a library the environment doesn't have. For those, and for programs you
use every day, install it the TulsiOS way: ask the Assistant to package it. Or, just
for you, install it in your [home system](home-system.html) from Arch Linux or the
AUR (`tulsi home install NAME`), or install the .deb or .rpm itself there
(`tulsi home install FILE`); either way the libraries it needs come from Arch Linux.

Windows programs are different: they run with Bottles (see
[Windows programs](windows-programs.html)).
