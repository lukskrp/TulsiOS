"""Evaluates toolkits.nix over every attribute of the package index, in chunks.

A few packages fail to evaluate in a way builtins.tryEval can't catch (a missing
attribute, for one). A chunk that fails is split in half until the package that
fails is alone, and that one is left out.

usage: classify.py TOOLKITS_NIX NIXPKGS PACKAGE_INDEX EXTRA_JSON OUT
"""

import json
import os
import subprocess
import sys
import tempfile

CHUNK = 5000

expr_file, nixpkgs, index, extra_file, out = sys.argv[1:6]
attrs = [row[0] for row in json.load(open(index))]
result: dict[str, str] = {}
skipped: list[str] = []


def evaluate(chunk: list[str]) -> dict | None:
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w") as f:
        json.dump(chunk, f)
    done = subprocess.run(
        ["nix-instantiate", "--eval", "--strict", "--json", "--option", "experimental-features", "",
         "--expr", f"import {expr_file} {{ nixpkgsSrc = {nixpkgs}; attrsFile = {path}; }}"],
        capture_output=True, text=True)
    os.unlink(path)
    return json.loads(done.stdout) if done.returncode == 0 else None


def classify(chunk: list[str]) -> None:
    found = evaluate(chunk)
    if found is not None:
        result.update(found)
    elif len(chunk) == 1:
        skipped.append(chunk[0])
    else:
        half = len(chunk) // 2
        classify(chunk[:half])
        classify(chunk[half:])


for start in range(0, len(attrs), CHUNK):
    classify(attrs[start:start + CHUNK])

# Wrappers whose toolkit the inputs don't show (an FHS environment, for one).
known = set(attrs)
result.update({a: k for a, k in json.load(open(extra_file)).items() if a in known})
with open(out, "w") as f:
    json.dump(result, f, sort_keys=True, separators=(",", ":"))
kinds = {k: sum(1 for v in result.values() if v == k) for k in ("gtk", "qt", "both")}
print(f"{len(attrs)} packages: {kinds}; not evaluated: {', '.join(skipped) or 'none'}")
