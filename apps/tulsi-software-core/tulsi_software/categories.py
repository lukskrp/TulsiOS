"""The category pages' lists (categories.json, ADR 0051), free of GTK for tests."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib import resources

from tulsi_i18n import _

# The All Software list (ADR 0051): rows per page, and the jump buttons.
PAGE_SIZE = 50
LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)]

# The graphics a variant is for (ADR 0053), as ai_check.gpu_kind() names them.
GPU_KINDS = ("nvidia", "amd", "other-gpu")


@dataclass
class App:
    attr: str
    name: str
    blurb: str
    # What it needs to run, shown on its card ("An NVIDIA RTX 50-series graphics card").
    needs: str = ""
    # The package to install instead on a computer with that graphics (ADR 0053).
    variants: dict[str, str] = field(default_factory=dict)

    def attr_for(self, gpu: str) -> str:
        """The package for this computer's graphics (ai_check.gpu_kind())."""
        return self.variants.get(gpu, self.attr)


@dataclass
class Category:
    id: str
    title: str
    icon: str
    intro: str
    apps: list[App] = field(default_factory=list)
    # The Unfree section (ADR 0054): only proprietary software, each with a licence
    # to accept; every other category is free software only.
    unfree: bool = False

    @property
    def page(self) -> str:
        """The Software Center's page name (--page cat-ID)."""
        return f"cat-{self.id}"


def load(text: str | None = None) -> list[Category]:
    if text is None:
        text = resources.files(__package__).joinpath("categories.json").read_text()
    data = json.loads(text)
    categories = [
        Category(
            c["id"],
            c["title"],
            c.get("icon", "applications-other"),
            c.get("intro", ""),
            # Curated order: the best start first.
            [App(**a) for a in c["apps"]],
            bool(c.get("unfree")),
        )
        for c in data["categories"]
    ]
    for category in categories:
        for app in category.apps:
            unknown = set(app.variants) - set(GPU_KINDS)
            if unknown:
                raise ValueError(f"{app.attr}: unknown graphics {sorted(unknown)}")
    return categories


def attrs(categories: list[Category]) -> list[str]:
    """Every package the category pages can install, variants included."""
    return [attr for c in categories for a in c.apps for attr in (a.attr, *a.variants.values())]


def page_count(total: int, size: int = PAGE_SIZE) -> int:
    return max(1, -(-total // size))


def page_label(offset: int, total: int, size: int = PAGE_SIZE) -> str:
    """"Page 3 of 412" for the page starting at `offset`."""
    return _("Page {number} of {total}").format(number=offset // size + 1, total=page_count(total, size))


def previous_offset(offset: int, size: int = PAGE_SIZE) -> int:
    # A letter jump can start mid-page; Previous goes back a whole page from there.
    return max(0, offset - size)


def next_offset(offset: int, total: int, size: int = PAGE_SIZE) -> int | None:
    """The next page's offset, or None on the last page."""
    return offset + size if offset + size < total else None
