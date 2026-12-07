"""The AUR (ADR 0064): package information, PKGBUILD metadata, build order.

The resolver is pure: it gets the questions it needs answered (is this installed?
in Arch's repositories? what does the AUR say?) as functions, so the order in which
PKGBUILDs are built can be tested without the network.
"""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

from tulsi_i18n import _

AUR = os.environ.get("TULSI_HOME_AUR", "https://aur.archlinux.org")
# Arch's website answers "is NAME in the repositories?" without a home system set up.
ARCH_WEB = os.environ.get("TULSI_HOME_ARCH_WEB", "https://archlinux.org")
ARCH_REPOS = ("core", "extra", "multilib")


class ResolveError(Exception):
    pass


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "tulsi-home"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def arch_record(r: dict) -> dict:
    epoch = r.get("epoch") or 0
    version = (f"{epoch}:" if epoch else "") + f"{r['pkgver']}-{r['pkgrel']}"
    return {"name": r["pkgname"], "version": version, "description": r.get("pkgdesc") or "",
            "from": "arch", "repo": r.get("repo", "")}


def arch_info(name: str) -> dict | None:
    """Arch Linux's package `name` (an exact name), from its website."""
    query = urllib.parse.urlencode({"name": name})
    results = _get_json(f"{ARCH_WEB}/packages/search/json/?{query}").get("results", [])
    for r in results:
        if r.get("pkgname") == name and r.get("repo") in ARCH_REPOS:
            return arch_record(r)
    return None


def aur_record(r: dict) -> dict:
    return {"name": r["Name"], "version": r["Version"], "description": r.get("Description") or "",
            "from": "aur", "votes": r.get("NumVotes", 0), "popularity": r.get("Popularity", 0),
            "maintainer": r.get("Maintainer"), "outOfDate": bool(r.get("OutOfDate"))}


def find(names: list[str]) -> list[dict]:
    """What Arch Linux, else the AUR, has under exactly these names."""
    found: list[dict] = []
    rest = []
    for name in dict.fromkeys(names):
        rec = arch_info(name)
        if rec:
            found.append(rec)
        else:
            rest.append(name)
    if rest:
        records = info(rest)
        found += [aur_record(records[n]) for n in rest if n in records]
    return found


def rpc(path: str, params: dict | None = None) -> dict:
    query = urllib.parse.urlencode(params or {}, doseq=True)
    url = f"{AUR}/rpc/v5/{path}" + (f"?{query}" if query else "")
    req = urllib.request.Request(url, headers={"User-Agent": "tulsi-home"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("type") == "error":
        raise ResolveError(_("the AUR says: {error}").format(error=data.get("error")))
    return data


def info(names: list[str]) -> dict[str, dict]:
    """The AUR's records for `names` (those it has), by name."""
    out: dict[str, dict] = {}
    names = list(dict.fromkeys(names))
    for i in range(0, len(names), 100):
        for r in rpc("info", {"arg[]": names[i:i + 100]}).get("results", []):
            out[r["Name"]] = r
    return out


def search(term: str, by: str = "name-desc") -> list[dict]:
    results = rpc(f"search/{urllib.parse.quote(term, safe='')}", {"by": by}).get("results", [])
    return sorted(results, key=lambda r: (-(r.get("Popularity") or 0), r["Name"]))


def providers(dep: str) -> list[dict]:
    """AUR packages that provide `dep` (by name or `provides=`)."""
    try:
        return search(dep, by="provides")
    except ResolveError:
        return []


def clone_url(base: str) -> str:
    return f"{AUR}/{urllib.parse.quote(base, safe='')}.git"


def dep_name(spec: str) -> str:
    """`foo>=1.2` → `foo`."""
    return re.split(r"[<>=]", spec, maxsplit=1)[0].strip()


def parse_srcinfo(text: str, arch: str = "x86_64") -> dict:
    """makepkg --printsrcinfo's output, as AUR-RPC-like records: one per pkgname."""
    base: dict[str, list[str]] = {}
    pkgs: list[tuple[str, dict[str, list[str]]]] = []
    current = base
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or " = " not in line:
            continue
        key, value = line.split(" = ", 1)
        if key == "pkgname":
            current = {}
            pkgs.append((value, current))
            continue
        if key.endswith(f"_{arch}"):
            key = key[: -len(arch) - 1]
        elif "_" in key and key.split("_")[0] in ("depends", "makedepends", "checkdepends",
                                                   "optdepends", "provides", "conflicts", "source"):
            continue  # another architecture's
        current.setdefault(key, []).append(value)

    def one(d: dict, key: str, default: str = "") -> str:
        return (d.get(key) or base.get(key) or [default])[0]

    epoch = one(base, "epoch")
    version = (f"{epoch}:" if epoch else "") + f"{one(base, 'pkgver')}-{one(base, 'pkgrel')}"
    records = {}
    for name, own in pkgs:
        records[name] = {
            "Name": name,
            "PackageBase": one(base, "pkgbase", name),
            "Version": version,
            "Depends": own.get("depends", base.get("depends", [])),
            "MakeDepends": base.get("makedepends", []),
            "Provides": own.get("provides", base.get("provides", [])),
        }
    return records


@dataclass
class Build:
    """One PKGBUILD to build: from the AUR (`source` None) or a folder."""
    base: str
    source: str | None
    packages: list[str] = field(default_factory=list)   # to install from it, in order
    explicit: list[str] = field(default_factory=list)   # asked for (not --asdeps)
    version: str = ""


@dataclass
class Plan:
    repo: list[str] = field(default_factory=list)       # from Arch's repositories (--asdeps)
    builds: list[Build] = field(default_factory=list)   # in build order


def resolve(roots: list[dict], *,
            unsatisfied: Callable[[str], bool],
            in_repos: Callable[[str], bool],
            aur_info: Callable[[list[str]], dict[str, dict]],
            aur_providers: Callable[[str], list[dict]] = lambda dep: [],
            sources: dict[str, str] | None = None) -> Plan:
    """The build order for `roots` (AUR or .SRCINFO records the person asked for):
    their dependencies from Arch's repositories, and from the AUR, depth first."""
    sources = sources or {}
    records: dict[str, dict] = {r["Name"]: r for r in roots}
    explicit = [r["Name"] for r in roots]
    order: list[str] = []
    repo: list[str] = []
    visiting: list[str] = []
    done: set[str] = set()
    satisfied_cache: dict[str, bool] = {}

    def needed(spec: str) -> bool:
        if spec not in satisfied_cache:
            satisfied_cache[spec] = unsatisfied(spec)
        return satisfied_cache[spec]

    def planned_provider(name: str) -> str | None:
        """A package already planned (not one still being visited: that's a cycle)."""
        for n in order:
            r = records[n]
            if n == name or name in (dep_name(p) for p in r.get("Provides") or []):
                return n
        return None

    def record_for(name: str, wanted_by: str, spec: str) -> dict:
        if name not in records:
            records.update(aur_info([name]))
        if name in records:
            return records[name]
        found = aur_providers(name)
        if found:
            pick = found[0]
            records.setdefault(pick["Name"], aur_info([pick["Name"]]).get(pick["Name"], pick))
            return records[pick["Name"]]
        raise ResolveError(_("{wanted_by} needs {spec}, which is in neither Arch Linux's "
                             "repositories nor the AUR").format(wanted_by=wanted_by, spec=spec))

    def visit(name: str) -> None:
        if name in done:
            return
        if name in visiting:
            raise ResolveError(_("these AUR packages need each other: {cycle}").format(cycle=" → ".join(visiting + [name])))
        visiting.append(name)
        r = records[name]
        for spec in (r.get("Depends") or []) + (r.get("MakeDepends") or []):
            dep = dep_name(spec)
            if planned_provider(dep) or not needed(spec):
                continue
            if in_repos(spec):
                if spec not in repo:
                    repo.append(spec)
                continue
            visit(record_for(dep, name, spec)["Name"])
        visiting.pop()
        done.add(name)
        order.append(name)

    for name in explicit:
        visit(name)

    plan = Plan(repo=repo)
    by_base: dict[str, Build] = {}
    for name in order:
        r = records[name]
        base = r.get("PackageBase") or name
        b = by_base.get(base)
        if b is None:
            b = by_base[base] = Build(base, sources.get(base), version=r.get("Version", ""))
            plan.builds.append(b)
        b.packages.append(name)
        if name in explicit:
            b.explicit.append(name)
    return plan
