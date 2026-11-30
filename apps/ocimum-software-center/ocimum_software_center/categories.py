"""The category pages' lists (categories.json, ADR 0051), free of GTK for tests."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib import resources

from .featured import App

# The All Software list (ADR 0051): rows per page, and the jump buttons.
PAGE_SIZE = 50
LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)]


@dataclass
class Category:
    id: str
    title: str
    icon: str
    intro: str
    apps: list[App] = field(default_factory=list)

    @property
    def page(self) -> str:
        """The Software Center's page name (--page cat-ID)."""
        return f"cat-{self.id}"


def load(text: str | None = None) -> list[Category]:
    if text is None:
        text = resources.files(__package__).joinpath("categories.json").read_text()
    data = json.loads(text)
    return [
        Category(
            c["id"],
            c["title"],
            c.get("icon", "applications-other"),
            c.get("intro", ""),
            # Curated order: the best start first.
            [App(**a) for a in c["apps"]],
        )
        for c in data["categories"]
    ]


def attrs(categories: list[Category]) -> list[str]:
    return [a.attr for c in categories for a in c.apps]


def page_count(total: int, size: int = PAGE_SIZE) -> int:
    return max(1, -(-total // size))


def page_label(offset: int, total: int, size: int = PAGE_SIZE) -> str:
    """"Page 3 of 412" for the page starting at `offset`."""
    return f"Page {offset // size + 1} of {page_count(total, size)}"


def previous_offset(offset: int, size: int = PAGE_SIZE) -> int:
    # A letter jump can start mid-page; Previous goes back a whole page from there.
    return max(0, offset - size)


def next_offset(offset: int, total: int, size: int = PAGE_SIZE) -> int | None:
    """The next page's offset, or None on the last page."""
    return offset + size if offset + size < total else None
