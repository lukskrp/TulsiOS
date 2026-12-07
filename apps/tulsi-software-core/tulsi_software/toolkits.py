"""Marks for apps made with the toolkit the desktop doesn't use (ADR 0065), free
of GTK for tests.

/etc/tulsi/toolkit.json (tulsi.toolkit) says the desktop's family ("gtk" on Ocimum
Desktop and dwm, "qt" on SonicDE), whether this computer keeps to it (`only`, the
installer's "Toolkit" page; GTK desktops only, as SonicDE uses both toolkits, ADR
0067), and where the toolkit index is: attribute name to
"gtk", "qt" or "both". Apps of the other family, or both, get a mark, so people can
avoid a second toolkit's disk space and memory on purpose.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from tulsi_i18n import _

CONFIG = "/etc/tulsi/toolkit.json"
NAMES = {"gtk": "GTK", "qt": "Qt"}


@dataclass
class Toolkits:
    family: str = "gtk"
    only: bool = False
    index: dict[str, str] = field(default_factory=dict)

    def mark(self, attr: str) -> tuple[str, str] | None:
        """(label, tooltip) for an app that brings in the other toolkit, else None."""
        kind = self.index.get(attr)
        other = "qt" if self.family == "gtk" else "gtk"
        if kind not in (other, "both"):
            return None
        ours, theirs = NAMES[self.family], NAMES[other]
        made = _("Made with {name}").format(name=theirs) if kind == other else _("Made with both GTK and Qt")
        if self.only:
            why = _("This computer keeps to {ours} software (chosen when TulsiOS was "
                    "installed): installing it brings in {theirs} as well, which takes "
                    "more disk space and memory.").format(ours=ours, theirs=theirs)
        else:
            why = _("Your desktop uses {ours}: {theirs} apps bring their own libraries "
                    "along, which take more disk space and memory unless another app "
                    "already has them.").format(ours=ours, theirs=theirs)
        return theirs, f"{made}. {why}"


def load(path: str | None = None) -> Toolkits:
    """The machine's settings, or no marks at all when there are none."""
    path = path or os.environ.get("TULSI_TOOLKIT_CONFIG") or CONFIG
    try:
        with open(path) as f:
            conf = json.load(f)
        index = {}
        if conf.get("index"):
            with open(conf["index"]) as f:
                index = json.load(f)
        family = conf.get("family") if conf.get("family") in NAMES else "gtk"
        return Toolkits(family, bool(conf.get("only")), index)
    except (OSError, ValueError):
        return Toolkits()


_loaded: Toolkits | None = None


def current() -> Toolkits:
    """load(), once per run."""
    global _loaded
    if _loaded is None:
        _loaded = load()
    return _loaded
