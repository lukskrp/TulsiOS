# Applets, desklets and extensions

Ocimum Desktop is based on Cinnamon, so it uses Cinnamon's add-ons ("spices"):

- **Applets** sit in the panel: a weather forecast, a system monitor, a timer, …
- **Desklets** sit on the desktop: a clock, notes, a calendar.
- **Extensions** change how the desktop behaves: transparent panels, window tiling.

## Adding one

Right-click the panel and choose **Applets** (or open **System Settings →
Applets**). The **Manage** tab lists the applets you have; the **Download** tab
lists the ones from [Cinnamon Spices](https://cinnamon-spices.linuxmint.com), the
same collection Linux Mint uses. Click one's download button, then **+** to add it
to the panel. Desklets and Extensions have their own pages in System Settings and
work the same way.

Applets you download are kept in your home folder (`~/.local/share/cinnamon`), so
they are yours alone and come back with your home's snapshots. Updates show in the
same window.

## What works

Spices are written for Linux Mint. TulsiOS gives them what they expect from it:
`/usr/bin/python3` for their scripts, Cinnamon's files under `/usr/share/cinnamon`,
the system libraries the popular ones use (system and hardware monitors, the
weather's location) and the small tools they call (`notify-send`, `xclip`,
`playerctl`, `sensors`, `xdotool`, `play`).

Some spices still won't work:

- ones that install their own packages with `apt` or `dnf` (TulsiOS opens the
  Software Center or the Assistant instead);
- ones made for an older Cinnamon that no longer loads them (System Settings marks
  them as out of date; the same happens on Mint);
- ones that need a program TulsiOS doesn't have: install it from the Software
  Center, then restart Cinnamon (**Ctrl+Alt+Esc**).

When a downloaded applet doesn't load, the **Applets** window shows a note above
the list saying so, with two buttons:

- **Ask the Assistant** hands the Assistant the applet's name and what it is meant
  to do, and asks it to make it work the TulsiOS way. It can install what the
  applet needs with Nix (through the Software Center or `tulsi config`, never apt
  or dnf), or write you an applet of your own that does the same. It tells you what
  it will change first.
- **AI Agents…** opens the Software Center's page for coding agents (Claude Code
  and others), if you'd rather build it with one of them.

To see the exact error yourself, press **Super+L** (Looking Glass) and open the
**Log** tab.

## Night Light, brightness and gamma

The moon icon in the panel is **Night Light**. Click it for:

- **Night Light** on or off, and how **warm** the screen gets: drag right for
  warmer. You see the change at once, even in daytime.
- **Schedule:** from sunset to sunrise where you are, custom hours, or always on.
- **Pause for an hour,** for colour-accurate work such as editing photos. It comes
  back on by itself; click again to resume earlier.
- **Brightness** and **gamma** for each display. Brightness dims below the
  display's lowest backlight setting; gamma makes dark parts lighter or darker.
  **Reset** puts a display back to normal.

The same settings are in **System Settings → Night Light**.

**Screenshots keep their true colours.** Night Light, brightness and gamma change
the colours on their way to the monitor, not the picture itself. So screenshots,
screen recordings and screen sharing look as they would without them.

Don't install Redshift or gammastep as well. They change the same colours and would
fight with Night Light.

## Turning it off

The Mint compatibility (the `/usr/bin/python3` and `/usr/share/cinnamon` links, the
libraries and tools) is on with Ocimum Desktop. To leave it out, add this with
`tulsi config`:

```nix
ocimum.desktop.spices.enable = false;
```
