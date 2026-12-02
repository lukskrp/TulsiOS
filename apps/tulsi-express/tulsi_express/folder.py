"""~/Express in the file managers' side bars, next to Documents and Downloads:
GTK's bookmarks (Nemo on Ocimum, the file manager on dwm) and KDE's places
(Dolphin on SonicDE). Added once; if the person removes it, it stays removed."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape


def _config() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"))


def _data() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"))


def uri(path: Path) -> str:
    return "file://" + quote(str(path))


def gtk_bookmarks(text: str, path: Path) -> str | None:
    """The GTK bookmarks file with Express added, or None if it's there already."""
    line = f"{uri(path)} Express"
    if any(entry.split(" ", 1)[0] == uri(path) for entry in text.splitlines()):
        return None
    return (text.rstrip("\n") + "\n" if text.strip() else "") + line + "\n"


def kde_places(text: str, path: Path) -> str | None:
    """KDE's user-places.xbel with Express added, or None if it's there (or the file
    isn't one we understand)."""
    if uri(path) in text or "</xbel>" not in text:
        return None
    entry = (
        f' <bookmark href="{escape(uri(path))}">\n'
        "  <title>Express</title>\n"
        "  <info>\n"
        '   <metadata owner="http://freedesktop.org">\n'
        '    <bookmark:icon name="folder-favorites"/>\n'
        "   </metadata>\n"
        "  </info>\n"
        " </bookmark>\n"
    )
    return text.replace("</xbel>", entry + "</xbel>", 1)


def bookmark(path: Path) -> None:
    """Once per kind: a bookmark the person removed stays removed."""
    done = _config() / "tulsi"
    done.mkdir(parents=True, exist_ok=True)
    if not (done / "express-bookmark-gtk").exists():
        gtk = _config() / "gtk-3.0" / "bookmarks"
        gtk.parent.mkdir(parents=True, exist_ok=True)
        new = gtk_bookmarks(gtk.read_text() if gtk.exists() else "", path)
        if new is not None:
            gtk.write_text(new)
        (done / "express-bookmark-gtk").touch()
    places = _data() / "user-places.xbel"
    # Until Dolphin has made its places file, try again at the next login.
    if not (done / "express-bookmark-kde").exists() and places.exists():
        new = kde_places(places.read_text(), path)
        if new is not None:
            places.write_text(new)
        (done / "express-bookmark-kde").touch()
