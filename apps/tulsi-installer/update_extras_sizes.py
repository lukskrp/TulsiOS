#!/usr/bin/env python3
"""Bake each installer extra's download size into the Extra software page.

Reads render.EXTRAS (the ids), resolves each extra's closure against the
locked tulsipkgs (plus the TulsiOS overlay for gimp, allowUnfree for the
Microsoft fonts), leaves out what every installed system already has (the
paths shared by the ISO's reference installs, nix/hosts/iso/references.nix),
sums narinfo FileSize of the rest over the TulsiOS cache first and
cache.nixos.org second, and rewrites the `(download: about …)` marker in
installer/calamares/config/modules/packagechooser-extras.conf. So the size is
what ticking the extra really downloads, not its whole closure.

Run with network before cutting an ISO (docs/RELEASING.md). Exits 2 listing
store paths missing from BOTH caches: push them (extras-cache) and rerun,
so the sizes are complete and the online check will pass.

Usage: python3 apps/tulsi-installer/update_extras_sizes.py
"""

from __future__ import annotations

import concurrent.futures
import json
import pathlib
import re
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "tulsi-installer"))
from tulsi_installer import render  # noqa: E402

TULSI_CACHE = "https://cache.skarptech.org/tulsi"
NIXOS_CACHE = "https://cache.nixos.org"
CONF = ROOT / "installer/calamares/config/modules/packagechooser-extras.conf"

# Extra id -> nixpkgs attr of its closure root. vlc/msfonts are installer
# settings, but they still download (extras-cache.nix holds the same mapping).
ATTRS = {
    "libreoffice": "libreoffice",
    "bottles": "bottles",
    "lutris": "lutris-free",
    "vlc": "vlc",
    "lunduke-video": "lunduke-video",
    "msfonts": "corefonts",
    "xournal": "xournalpp",
    "gimp": "gimp",
    "solitaire": "aisleriot",
}
# gimp is overridden by the TulsiOS overlay (PhotoGIMP, ADR 0046): size it as
# upstream gimp plus the local photogimp data package, neither wrapper adds
# anything else.
OVERLAIN = {"gimp"}
UNFREE = {"msfonts"}


def locked_rev() -> str:
    lock = json.loads((ROOT / "flake.lock").read_text())
    return lock["nodes"]["nixpkgs"]["locked"]["rev"]


def eval_outpath(rev: str, attr: str, unfree: bool, overlain: bool) -> str:
    tpkgs = f"github:lukskrp/tulsipkgs/{rev}"
    if overlain:
        overlay = (ROOT / "nix/overlays/default.nix").as_posix()
        expr = (
            f"(let t = builtins.getFlake \"{tpkgs}\";"
            f" pkgs = t.legacyPackages.x86_64-linux.extend"
            f" (import {overlay} {{ nixpkgs-src = t.outPath; }});"
            f" in pkgs.{attr}.outPath)"
        )
    elif unfree:
        expr = (
            f"(let t = builtins.getFlake \"{tpkgs}\";"
            f" in (import t.outPath {{ system = \"x86_64-linux\";"
            f" config.allowUnfree = true; }}).{attr}.outPath)"
        )
    else:
        expr = (
            f"(builtins.getFlake \"{tpkgs}\")"
            f".legacyPackages.x86_64-linux.{attr}.outPath"
        )
    return subprocess.run(
        ["nix", "eval", "--impure", "--raw", "--expr", expr],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def closure_paths(root: str) -> list[str]:
    last: subprocess.CalledProcessError | None = None
    for store in (TULSI_CACHE, NIXOS_CACHE):
        try:
            out = subprocess.run(
                # No negative narinfo cache: rerunning right after a push
                # (as RELEASING.md says to) must see the new paths.
                ["nix", "path-info", "--option", "narinfo-cache-negative-ttl", "0",
                 "--store", store, "--recursive", root],
                capture_output=True, text=True, check=True,
            ).stdout
            return [line.strip() for line in out.splitlines() if line.strip()]
        except subprocess.CalledProcessError as e:
            last = e
    raise last  # type: ignore[misc]


def installed_paths() -> set[str]:
    """Store paths every installed TulsiOS has: those shared by the closures of
    the ISO's reference installs (one per desktop on the ISO). Builds them if
    they are not in the local store yet (they are after checks.iso-boot)."""
    out = subprocess.run(
        ["nix", "eval", "--json", ".#nixosConfigurations.tulsi-iso.config"
         ".tulsi.installer.offlineSystems", "--apply", "map (s: s.drvPath)"],
        capture_output=True, text=True, check=True, cwd=ROOT,
    ).stdout
    tops = subprocess.run(
        ["nix", "build", "--no-link", "--print-out-paths",
         *(f"{drv}^out" for drv in json.loads(out))],
        capture_output=True, text=True, check=True, cwd=ROOT,
    ).stdout.split()
    shared: set[str] | None = None
    for top in tops:
        closure = set(
            subprocess.run(
                ["nix", "path-info", "--recursive", top],
                capture_output=True, text=True, check=True,
            ).stdout.split()
        )
        shared = closure if shared is None else shared & closure
    return shared or set()


def narinfo_size(cache: str, path: str, key: str) -> int | None:
    """A size field from the narinfo, via a plain GET (small): FileSize (the
    compressed NAR) or NarSize (uncompressed; Attic compresses per chunk and
    lists no FileSize)."""
    digest = pathlib.PurePath(path).name.split("-", 1)[0]
    try:
        with urllib.request.urlopen(
            urllib.request.Request(
                f"{cache}/{digest}.narinfo",
                headers={"User-Agent": "tulsios-size-check"},
            ),
            timeout=30,
        ) as reply:
            fields = dict(
                line.split(": ", 1)
                for line in reply.read().decode().splitlines()
                if ": " in line
            )
            if fields.get(key, "").strip().isdigit():
                return int(fields[key])
    except Exception:
        return None
    return None


def path_size(path: str) -> tuple[str, int | None, bool]:
    """(path, bytes, from_tulsi_cache). None when missing from both caches."""
    # Installs take upstream paths from cache.nixos.org (compressed FileSize);
    # only paths it lacks come from the TulsiOS cache, sized by NarSize there
    # (an upper bound: Attic gives no compressed size).
    for cache, key in (
        (NIXOS_CACHE, "FileSize"),
        (TULSI_CACHE, "FileSize"),
        (TULSI_CACHE, "NarSize"),
    ):
        size = narinfo_size(cache, path, key)
        if size is not None:
            return path, size, cache == TULSI_CACHE
    return path, None, False


def du(path: str) -> int:
    """On-disk size, for just-built local paths with no narinfo yet."""
    total = 0
    for base, _dirs, files in __import__("os").walk(path):
        for name in files:
            try:
                total += pathlib.Path(base, name).lstat().st_size
            except OSError:
                pass
    return total


def human(n: int) -> str:
    if n >= 1_000_000_000:
        gb = n / 1_000_000_000
        return f"{gb:.0f} GB" if gb.is_integer() else f"{gb:.1f} GB"
    return f"{round(n / 1_000_000):d} MB"


def main() -> int:
    ids = list(render.EXTRAS)
    assert set(ids) == set(ATTRS), (set(ids) ^ set(ATTRS))
    rev = locked_rev()
    print(f"tulsipkgs {rev}")
    installed = installed_paths()
    print(f"an installed system already has {len(installed)} paths")

    all_missing: dict[str, list[str]] = {}
    results: dict[str, str] = {}
    for extra in ids:
        attr = ATTRS[extra]
        root = eval_outpath(rev, attr, extra in UNFREE, extra in OVERLAIN)
        print(f"{extra}: root {root}")
        try:
            paths = closure_paths(root)
        except subprocess.CalledProcessError:
            if extra in OVERLAIN:
                paths = []  # sized below from its uncached parts
            else:
                # Neither cache has the whole closure: that is missing, not "0 MB".
                all_missing[extra] = [root]
                print(f"{extra}: closure not complete in either cache")
                continue
        extra_paths = list(paths)
        if extra == "gimp":
            # The PhotoGIMP override is not in any cache until it is pushed:
            # size upstream gimp plus the local photogimp data package.
            upstream = eval_outpath(rev, "gimp", False, False)
            photo = subprocess.run(
                ["nix", "build", "--print-out-paths", "--no-link", ".#photogimp"],
                capture_output=True, text=True, check=True, cwd=ROOT,
            ).stdout.strip().splitlines()[-1]
            print(f"{extra}: override not cached; sizing {upstream} + {photo}")
            try:
                paths = closure_paths(upstream)
            except subprocess.CalledProcessError:
                all_missing[extra] = [upstream]
                print(f"{extra}: closure not complete in either cache")
                continue
            extra_paths = list(paths) + [photo]
        extra_paths = [p for p in extra_paths if p not in installed]
        total = 0
        missing: list[str] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
            for path, size, _ in pool.map(path_size, extra_paths):
                if size is None:
                    # Just-built local paths (photogimp) have no narinfo yet:
                    # count their on-disk size instead.
                    if pathlib.Path(path).exists():
                        total += du(path)
                    else:
                        missing.append(path)
                else:
                    total += size
        if missing:
            all_missing[extra] = missing
            print(f"{extra}: {len(missing)}/{len(extra_paths)} paths missing from both caches")
        else:
            results[extra] = human(total)
            print(f"{extra}: {len(extra_paths)} paths, about {results[extra]}")

    if all_missing:
        print("\nMissing from BOTH caches (push extras-cache first, then rerun):")
        for extra, paths in all_missing.items():
            print(f"  {extra}: {len(paths)} paths, e.g. {paths[0]}")
        # Still bake the sizes that ARE complete; the missing ones keep
        # their hand-written text until the push.
    if not results:
        print("no complete sizes to bake")
        return 2

    text = CONF.read_text()
    blocks = re.split(r"(?m)^(?=    - id: )", text)
    head, rest = blocks[0], blocks[1:]
    seen = []
    out = [head]
    for block in rest:
        extra = re.match(r"    - id: ([\w-]+)", block).group(1)
        if extra in results:
            block, n = re.subn(
                r"\(download: about [^),]*", f"(download: about {results[extra]}", block,
            )
            assert n == 1, f"no size marker in {extra} block"
        else:
            print(f"{extra}: keeping hand-written size (not all paths cached)")
        seen.append(extra)
        out.append(block)
    assert set(seen) == set(ids), (set(seen) ^ set(ids))
    CONF.write_text("".join(out))
    print(f"\nwrote {CONF}")
    return 2 if all_missing else 0


if __name__ == "__main__":
    sys.exit(main())
