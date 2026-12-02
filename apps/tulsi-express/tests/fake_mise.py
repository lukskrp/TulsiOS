#!/usr/bin/env python3
"""A stand-in for mise in tests: the newest versions come from $FAKE_MISE_LATEST
(JSON: tool → version); `use` writes mise.toml and "installs" a bin folder with
one program named after the tool (or $FAKE_MISE_BINS: tool → [programs])."""

import json
import os
import sys
import tomllib
from pathlib import Path

data = Path(os.environ["MISE_DATA_DIR"])
config = Path(os.environ["MISE_GLOBAL_CONFIG_FILE"])
latest = json.loads(os.environ.get("FAKE_MISE_LATEST", "{}"))
bins = json.loads(os.environ.get("FAKE_MISE_BINS", "{}"))


def read():
    try:
        return dict(tomllib.loads(config.read_text()).get("tools", {}))
    except (OSError, ValueError):
        return {}


def write(tools):
    lines = ["[tools]"] + [f'"{k}" = "{v}"' for k, v in tools.items()]
    config.write_text("\n".join(lines) + "\n")


def slug(tool):
    return tool.replace(":", "-").replace("/", "-").replace("@", "")


def install(tool, version):
    d = data / "installs" / slug(tool) / version / "bin"
    d.mkdir(parents=True, exist_ok=True)
    for name in bins.get(tool, [tool.split(":")[-1].split("/")[-1]]):
        f = d / name
        f.write_text(f"#!/bin/sh\necho {name} {version} \"$@\"\n")
        f.chmod(0o755)


args = sys.argv[1:]
cmd = args[0] if args else ""
rest = [a for a in args[1:] if not a.startswith("--")]
tools = read()
if cmd == "latest":
    v = latest.get(rest[0])
    if not v:
        sys.exit(1)
    print(v)
elif cmd == "use":
    tool, _, version = rest[0].rpartition("@")
    install(tool, version)
    tools[tool] = version
    write(tools)
elif cmd == "unuse":
    tools.pop(rest[0], None)
    write(tools)
elif cmd == "install":
    for tool, version in tools.items():
        install(tool, version)
elif cmd == "bin-paths":
    for tool, version in tools.items():
        print(data / "installs" / slug(tool) / version / "bin")
elif cmd == "where":
    print(data / "installs" / slug(rest[0]) / tools.get(rest[0], ""))
elif cmd == "ls":
    out = {}
    root = data / "installs"
    for tool in list(tools) + [t for t in latest if t not in tools]:
        d = root / slug(tool)
        if d.exists():
            out[tool] = [{"version": v.name} for v in sorted(d.iterdir())]
    print(json.dumps(out))
elif cmd == "uninstall":
    tool, _, version = rest[0].rpartition("@")
    import shutil
    shutil.rmtree(data / "installs" / slug(tool) / version, ignore_errors=True)
else:
    sys.exit(2)
