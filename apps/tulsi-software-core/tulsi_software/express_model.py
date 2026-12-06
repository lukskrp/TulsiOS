"""Express (ADR 0061) for the Software Center, free of GTK for tests: which agents
have an Express spec, what's in ~/Express, and the tulsi-express commands."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

AGENT_CLIS = os.environ.get("TULSI_AGENT_CLIS", "/etc/tulsi/agent-clis.json")


@dataclass
class ExpressAgent:
    name: str           # Starah's agent name
    title: str
    attr: str           # the packaged version's attr (the AI Agents page's rows)
    spec: str           # its mise spec in Express
    licence: dict | None


@dataclass
class Tool:
    tool: str
    name: str
    version: str
    follows_newest: bool
    agent: str | None
    programs: list[str]


def program() -> str | None:
    found = shutil.which("tulsi-express")
    if found:
        return found
    system = "/run/current-system/sw/bin/tulsi-express"
    return system if os.path.exists(system) else None


def agents(text: str | None = None) -> list[ExpressAgent]:
    if text is None:
        try:
            text = Path(AGENT_CLIS).read_text()
        except OSError:
            return []
    out = []
    for a in json.loads(text).get("agents", []):
        if a.get("express"):
            out.append(ExpressAgent(a["name"], a.get("title", a["name"]), a.get("attr", ""),
                                    a["express"], a.get("licence")))
    return out


def by_attr(found: list[ExpressAgent]) -> dict[str, ExpressAgent]:
    return {a.attr: a for a in found if a.attr}


def parse_list(text: str) -> list[Tool]:
    data = json.loads(text or "{}")
    return [Tool(t["tool"], t["name"], t["version"], bool(t.get("follows_newest")),
                 t.get("agent"), list(t.get("programs", []))) for t in data.get("tools", [])]


def installed(prog: str | None = None) -> list[Tool]:
    prog = prog or program()
    if not prog:
        return []
    out = subprocess.run([prog, "list", "--json"], capture_output=True, text=True)
    if out.returncode != 0:
        return []
    try:
        return parse_list(out.stdout)
    except (ValueError, KeyError):
        return []


def tool_for(spec: str, tools: list[Tool]) -> Tool | None:
    """The Express tool an agent's spec installed (specs here carry no version)."""
    return next((t for t in tools if t.tool == spec), None)


def command(action: str, arg: str | None = None, accept_licence: bool = False,
            prog: str | None = None) -> list[str]:
    """The tulsi-express command line for a button: add, remove, upgrade, undo."""
    prog = prog or program() or "tulsi-express"
    argv = [prog, action]
    if arg:
        argv.append(arg)
    if action == "add" and accept_licence:
        argv.append("--accept-licence")
    return argv


def run(argv: list[str]) -> tuple[bool, str]:
    out = subprocess.run(argv, capture_output=True, text=True)
    return out.returncode == 0, (out.stdout + out.stderr).strip()


def registry(prog: str | None = None) -> list[tuple[str, str]]:
    """mise's registry (short name, its backends), to search when adding a tool."""
    prog = prog or program()
    if not prog:
        return []
    out = subprocess.run([prog, "registry"], capture_output=True, text=True)
    rows = []
    for line in out.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            rows.append((parts[0], parts[1].strip()))
    return rows
