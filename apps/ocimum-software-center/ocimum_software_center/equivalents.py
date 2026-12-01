"""Free equivalents of Windows programs, for search (ADR 0058)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources


@dataclass
class Equivalent:
    title: str
    names: list[str]
    attrs: list[str]


def load(text: str | None = None) -> list[Equivalent]:
    if text is None:
        text = resources.files(__package__).joinpath("windows-equivalents.json").read_text("utf-8")
    return [Equivalent(p["title"], [n.lower() for n in p["names"]], p["attrs"])
            for p in json.loads(text)["programs"]]


def attrs(entries: list[Equivalent]) -> list[str]:
    return sorted({a for e in entries for a in e.attrs})


def match(query: str, entries: list[Equivalent] | None = None) -> Equivalent | None:
    """The Windows program a search names (the whole query, ignoring case)."""
    q = " ".join(query.lower().split())
    for e in entries if entries is not None else load():
        if q in e.names:
            return e
    return None
