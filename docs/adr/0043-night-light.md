# ADR 0043: Night Light with brightness and gamma

Status: accepted (2026-11-27).

## Context

People want a blue-light filter and gamma control like KDE's Night Light, without
the problems they had with Redshift: screenshots that looked tinted, and programs
fighting over the screen's colours.

- **How a night light changes colours on X.** On XLibre, as on any X server, a night
  light loads a gamma ramp into each display's CRTC colour table (XRandR
  `XRRSetCrtcGamma`; the modesetting driver hands it to the kernel). KDE's Night
  Light on Wayland does the same through KMS. The ramp is applied after the picture
  is composed, on its way to the monitor. Screenshot and recording tools read the
  composed picture, so they keep its true colours. Tinted screenshots come from
  filters that draw a translucent window over the screen or tint in a compositor
  shader, which TulsiOS doesn't use.
- **What Ocimum had.** Cinnamon's Night Light: the settings daemon's colour plugin
  (`csd-color`) with sunset-to-sunrise, custom-hours and always-on schedules, its
  settings page, and an on/off applet that wasn't on the panel. There was no
  brightness or gamma control. Each display has one ramp, so a second program that
  sets it (Redshift, gammastep, a brightness applet) overwrites the night light and
  is overwritten in turn.

## Decision

- **One owner builds the whole ramp:** `cinnamon-settings-daemon`, patched in
  tulsipkgs (`ocimum-gamma.patch`, 6.8.1-ocimum.1). Its colour plugin computes each
  entry as `curve(in)^(1/gamma) × white point(temperature) × brightness`. The curve is
  the display's colour profile when it has one, linear otherwise.
  - **`display-adjustments`** `a{s(dd)}`: brightness (0.3–1.0) and gamma (0.5–2.0) by
    output name. They apply whether or not the night light is on.
  - **`night-light-paused-until`** (unix time): the night light acts as off until
    then, then fades back in.
- **Ocimum's Night Light applet** (`nightlight@cinnamon.org`, same uuid) is now on the
  default panel. Clicking it opens:
  - the on/off switch;
  - a warmth slider (1700–6500 K, previewed at once);
  - the schedule;
  - "Pause for an hour";
  - for each connected display, brightness and gamma sliders with Reset.

  The Night Light settings page has the same per-display sliders. Both only change
  settings. Against an unpatched daemon, the applet shows just the plain controls.
- **Not added:** Redshift, gammastep and the Spices brightness applets. They would
  fight the daemon over the ramp. The applet isn't published to Cinnamon Spices:
  it needs Ocimum's patched daemon.

## Consequences

- Screenshots, screen recordings and screen sharing keep true colours while the
  screen is warm or dimmed. `checks.night-light` proves it:
  - it compares an X screenshot of the wallpaper pixel for pixel before and after;
  - while it does, the ramp X sends to the monitor (`xrandr --verbose`) shows the
    warmth, the 0.7 brightness and the gamma;
  - it also checks the pause and the applet's menu (with a screenshot).
- Brightness below 1.0 is a software dimming of the ramp, useful below a display's
  lowest backlight level. It doesn't save power the way the backlight does.
- Displays whose driver has no gamma table show no change, like any X night light.
  The settings are still kept. QEMU's virtual display is one: the VM test checks the
  ramp X holds, not the picture.
