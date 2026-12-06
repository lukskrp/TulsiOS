"""Moved to tulsi_software.categories (ADR 0066), shared with SonicDE's Qt Software Center.
This name stays for existing imports: it is the same module."""

import sys

from tulsi_software import categories as _moved

sys.modules[__name__] = _moved
