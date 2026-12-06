"""Moved to tulsi_software.equivalents (ADR 0066), shared with SonicDE's Qt Software Center.
This name stays for existing imports: it is the same module."""

import sys

from tulsi_software import equivalents as _moved

sys.modules[__name__] = _moved
