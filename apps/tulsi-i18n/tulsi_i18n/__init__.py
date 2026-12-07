"""TulsiOS' translation helper (ADR 0024).

Every user-visible string in a TulsiOS Python app goes through ``_()``. Strings
are looked up in the ``tulsios`` catalogue, installed under ``share/locale``; with
no catalogue, or no translation, the English is shown, so a missing translation
never breaks an app.

    from tulsi_i18n import _, ngettext
    _("Back Up Now")
    _("Restore {name}?").format(name=path.name)     # named placeholders only
    ngettext("{count} package", "{count} packages", n).format(count=n)

Rules: see po/README.md ("Marking strings").
"""

from __future__ import annotations

import gettext
import os

DOMAIN = "tulsios"

# NixOS links every installed package's share/ here.
LOCALEDIR = os.environ.get("TULSIOS_LOCALEDIR", "/run/current-system/sw/share/locale")

_catalogue = gettext.translation(DOMAIN, localedir=LOCALEDIR, fallback=True)

_ = _catalogue.gettext
ngettext = _catalogue.ngettext
pgettext = _catalogue.pgettext


def N_(message: str) -> str:
    """Marks a module-level string for extraction; translate it where it is shown."""
    return message
