"""The person's own adopt settings (ADR 0049), shared by both Software Centers.

"Run automatically": with the marker present, TulsiOS's loader stub hands programs
from other distributions straight to tulsi-run. A plain file in their home, so the
static stub can check it; no administrator, nothing system-wide.
"""

from __future__ import annotations

import os
import shutil

from tulsi_i18n import _

AUTOMATIC_LABEL = _("Run programs from other distributions automatically")
AUTOMATIC_EXPLANATION = _(
    "Programs made for other Linux distributions start right away in a compatibility "
    "environment, without asking. They run as you and aren't installed or kept up to date."
)


def run_anyway_program() -> str | None:
    """tulsi-run (ADR 0049), if it is installed."""
    found = shutil.which("tulsi-run")
    if found:
        return found
    system = "/run/current-system/sw/bin/tulsi-run"
    return system if os.path.exists(system) else None


def automatic_marker() -> str:
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "tulsi", "run-anyway-automatically")


def automatic_enabled() -> bool:
    return os.path.exists(automatic_marker())


def set_automatic(on: bool) -> None:
    marker = automatic_marker()
    if on:
        os.makedirs(os.path.dirname(marker), exist_ok=True)
        with open(marker, "a", encoding="utf-8"):
            pass
    else:
        try:
            os.remove(marker)
        except FileNotFoundError:
            pass
