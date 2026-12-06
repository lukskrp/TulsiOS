"""Moved to tulsi_software.links (ADR 0066), shared with SonicDE's Qt Software Center.
This name stays for existing imports: it is the same module."""

import sys

from tulsi_software import links as _moved

sys.modules[__name__] = _moved
