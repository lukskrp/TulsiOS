"""Try a package without installing it (ADR 0057).

usage: tulsi-try ATTR PROGRAM

Nix fetches the package (from the binary cache, as installing would) into the
store, without adding it to the system or to any profile, and runs PROGRAM from
it; a program without a window runs in a terminal. Nothing changes on the
system, so there is nothing to undo: the download is removed by Nix's ordinary
clean-up later. Trying is not a sandbox: the program runs as you, as an installed
one would, so it is offered for the same packages Install is.

The package comes from the system's own nixpkgs (the `nixpkgs` flake registry
entry NixOS pins to the system's source), so it is the version Install would
give. `TULSI_TRY_NIX` replaces the `nix` command (tests).
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

# Terminals of the TulsiOS desktops (Ocimum, SonicDE, dwm), then the usual.
TERMINALS = (
    ("gnome-terminal", ["--"]),
    ("konsole", ["-e"]),
    ("st", ["-e"]),
    ("xterm", ["-e"]),
)


def build_command(attr: str, nix: str | None = None) -> list[str]:
    """Fetches (or builds) `attr` and prints its store path; links nothing."""
    nix = nix or os.environ.get("TULSI_TRY_NIX") or "nix"
    return [
        nix, "--extra-experimental-features", "nix-command flakes",
        "build", "--no-link", "--print-out-paths", f"nixpkgs#{attr}",
    ]


def store_path(output: str) -> Path | None:
    """The package's store path from `nix build --print-out-paths` (the first
    output, the one with the programs)."""
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("/nix/store/"):
            return Path(line)
    return None


def has_window(out: Path) -> bool:
    """A package with a menu entry is a desktop app; otherwise a terminal program."""
    apps = out / "share" / "applications"
    return apps.is_dir() and any(p.suffix == ".desktop" for p in apps.iterdir())


def run_command(out: Path, program: str, which=shutil.which) -> list[str] | None:
    """How to run it: directly, or in a terminal that waits for Enter at the end."""
    exe = out / "bin" / program
    if has_window(out):
        return [str(exe)]
    shell = f"{shlex.quote(str(exe))}; echo; read -r -p 'Press Enter to close. ' _"
    for terminal, args in TERMINALS:
        if which(terminal):
            return [terminal, *args, "bash", "-c", shell]
    return None


class TryWindow(Gtk.Window):
    def __init__(self, attr: str, program: str):
        super().__init__(title=f"Try {attr}", default_width=460)
        self.set_icon_name("system-software-install")
        self.attr, self.program = attr, program
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=18)
        self.label = Gtk.Label(xalign=0, wrap=True)
        self.label.set_markup(f"<b>Getting {GLib.markup_escape_text(attr)} to try…</b>\n"
                              "Nothing is installed.")
        self.detail = Gtk.Label(xalign=0, wrap=True, ellipsize=3)
        self.detail.get_style_context().add_class("dim-label")
        self.spinner = Gtk.Spinner()
        self.spinner.start()
        box.pack_start(self.label, False, False, 0)
        box.pack_start(self.spinner, False, False, 0)
        box.pack_start(self.detail, False, False, 0)
        self.buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        close = Gtk.Button(label="Close")
        close.connect("clicked", lambda _b: self.destroy())
        self.install = Gtk.Button(label="Install")
        self.install.get_style_context().add_class("suggested-action")
        self.install.connect("clicked", lambda _b: self._install())
        self.install.set_no_show_all(True)
        self.buttons.pack_start(close, False, False, 0)
        self.buttons.pack_start(self.install, False, False, 0)
        box.pack_start(self.buttons, False, False, 0)
        self.add(box)
        self.connect("destroy", lambda _w: Gtk.main_quit())
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self) -> None:
        try:
            proc = subprocess.Popen(build_command(self.attr), stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True)
        except OSError as e:
            GLib.idle_add(self._failed, str(e))
            return
        lines = []

        def read_err():
            for line in proc.stderr:
                lines.append(line.rstrip())
                GLib.idle_add(self.detail.set_text, line.strip()[:200])

        reader = threading.Thread(target=read_err, daemon=True)
        reader.start()
        out = proc.stdout.read()
        proc.wait()
        reader.join(timeout=2)
        path = store_path(out)
        if proc.returncode != 0 or path is None:
            GLib.idle_add(self._failed, "\n".join(lines[-3:]) or "Nix could not get it.")
            return
        GLib.idle_add(self._run, path)

    def _run(self, out: Path) -> bool:
        self.spinner.stop()
        self.spinner.hide()
        cmd = run_command(out, self.program)
        if cmd is None or not (out / "bin" / self.program).exists():
            return self._failed(f"{self.program} isn't in the package.")
        subprocess.Popen(cmd, start_new_session=True)
        name = GLib.markup_escape_text(self.attr)
        self.label.set_markup(
            f"<b>Trying {name}.</b>\nIt isn't installed: when you close it, it's gone "
            "(the download is cleaned up later). Like it? Install it.")
        self.detail.set_text("")
        self.install.show()
        return GLib.SOURCE_REMOVE

    def _failed(self, why: str) -> bool:
        self.spinner.stop()
        self.spinner.hide()
        self.label.set_markup(f"<b>{GLib.markup_escape_text(self.attr)} can't be tried.</b>")
        self.detail.set_text(why)
        return GLib.SOURCE_REMOVE

    def _install(self) -> None:
        # The Software Center's own install, with its confirmation (and licence);
        # started first if it was closed meanwhile.
        args = GLib.Variant("(sava{sv})", ("install", [GLib.Variant("s", self.attr)], {}))
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        for attempt in range(40):
            try:
                bus.call_sync("org.tulsi.SoftwareCenter", "/org/tulsi/SoftwareCenter", "org.gtk.Actions",
                              "Activate", args, None, Gio.DBusCallFlags.NO_AUTO_START, 5000)
                break
            except GLib.Error:
                if attempt == 0:
                    subprocess.Popen(["ocimum-software-center"], start_new_session=True)
                time.sleep(0.25)
        self.destroy()


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    TryWindow(sys.argv[1], sys.argv[2]).show_all()
    Gtk.main()
    return 0
