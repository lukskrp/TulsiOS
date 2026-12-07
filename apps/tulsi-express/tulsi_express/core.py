"""Express's work: mise in TulsiOS's compatibility environment, ~/Express's history,
and the shims on PATH.

~/Express/
  README.txt
  mise.toml        the tools and their exact versions (mise's global config here)
  .express.json    which tools follow their newest release; accepted licences
  .git/            every change to the two files above: History and Undo
  .mise/           what mise installed (MISE_DATA_DIR)
  bin/             one shim per program, first on PATH; bin/.paths.json maps
                   each program to its file and lists the tools' bin folders

Nothing runs mise when a program starts: a shim runs the program's own file in the
environment, with the tools' folders first on PATH. So a program from Express runs
the same in a Starah session, where ~/Express is read-only.
"""

from __future__ import annotations

import datetime
import getpass
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import tomllib
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from tulsi_i18n import _

ENV_PROGRAM = os.environ.get("TULSI_EXPRESS_ENV", "tulsi-express-env")
SELF = os.environ.get("TULSI_EXPRESS_SELF", "/run/current-system/sw/bin/tulsi-express")
STARAH = os.environ.get("TULSI_EXPRESS_STARAH", "/run/current-system/sw/bin/starah")
AGENT_CLIS = os.environ.get("TULSI_AGENT_CLIS", "/etc/tulsi/agent-clis.json")
STARAH_CONFIG = os.environ.get("TULSI_EXPRESS_STARAH_CONFIG", "/etc/starah/config.json")
FALLBACK_AGENT = "terminal-agent"   # Starah's account for agents it doesn't know (ADR 0026)
SHIM_MARK = "# Express (TulsiOS, ADR 0061)"
KEEP_VERSIONS = 3      # the current one and two before it stay installed (instant Undo)


class ExpressError(Exception):
    pass


@dataclass
class Paths:
    root: Path

    @classmethod
    def of(cls, home: str | None = None, root: str | None = None) -> "Paths":
        if root:
            return cls(Path(root))
        return cls(Path(home or os.path.expanduser("~")) / "Express")

    @property
    def config(self) -> Path:
        return self.root / "mise.toml"

    @property
    def track(self) -> Path:
        return self.root / ".express.json"

    @property
    def data(self) -> Path:
        return self.root / ".mise"

    @property
    def bin(self) -> Path:
        return self.root / "bin"

    @property
    def paths_file(self) -> Path:
        return self.bin / ".paths.json"


# The environment ------------------------------------------------------------

def mise_env(p: Paths, base: dict | None = None) -> dict:
    """mise's settings for Express: its data and config in ~/Express, its cache
    and state in the caller's own home, no other config read, nothing installed
    behind the person's back."""
    env = dict(os.environ if base is None else base)
    home = env.get("HOME", os.path.expanduser("~"))
    env.update({
        "MISE_DATA_DIR": str(p.data),
        "MISE_GLOBAL_CONFIG_FILE": str(p.config),
        "MISE_CONFIG_DIR": str(p.data / "config"),
        "MISE_CACHE_DIR": os.path.join(home, ".cache", "tulsi-express"),
        "MISE_STATE_DIR": os.path.join(home, ".local", "state", "tulsi-express"),
        "MISE_TRUSTED_CONFIG_PATHS": str(p.root),
        "MISE_YES": "1",
        "MISE_NOT_FOUND_AUTO_INSTALL": "0",
        "MISE_EXEC_AUTO_INSTALL": "0",
        "MISE_PIPX_UVX": "1",
        # mise comes from TulsiOS; Express updates it with TulsiOS, not by itself.
        "MISE_HIDE_UPDATE_WARNING": "1",
        # "Newest now": npm asks the registry rather than its cached metadata (mise's
        # own cache of versions is cleared before each lookup: fresh()).
        "NPM_CONFIG_PREFER_ONLINE": "true",
        # Express updates the tools; their own updaters would write into ~/Express.
        "DISABLE_AUTOUPDATER": "1",
    })
    return env


def inside(args: list[str], env: dict, path_first: list[str] | None = None) -> list[str]:
    """The command line that runs ARGS in the compatibility environment."""
    if path_first:
        env["TULSI_EXPRESS_PATH"] = ":".join(path_first)
    return [ENV_PROGRAM, *args]


def mise(p: Paths, *args: str, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    env = mise_env(p)
    out = subprocess.run(inside(["mise", *args], env), env=env, text=True,
                         capture_output=capture)
    if check and out.returncode != 0:
        raise ExpressError((out.stderr or out.stdout
                            or _("mise {command} failed").format(command=" ".join(args))).strip())
    return out


# The folder and its history -----------------------------------------------------

def setup_folder(p: Paths) -> None:
    """~/Express with its README and the `mise` shim (at login; safe to repeat)."""
    p.root.mkdir(mode=0o755, exist_ok=True)
    readme = p.root / "README.txt"
    if not readme.exists():
        readme.write_text(resources.files(__package__).joinpath("README.txt").read_text())
    p.bin.mkdir(exist_ok=True)
    _write_shim(p.bin / "mise", f'exec {shlex.quote(SELF)} mise "$@"')


def git(p: Paths, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_AUTHOR_NAME="Express", GIT_AUTHOR_EMAIL="express@tulsios.invalid",
               GIT_COMMITTER_NAME="Express", GIT_COMMITTER_EMAIL="express@tulsios.invalid")
    out = subprocess.run(["git", "-C", str(p.root), *args], env=env, text=True, capture_output=True)
    if check and out.returncode != 0:
        raise ExpressError(out.stderr.strip() or _("git {command} failed").format(command=" ".join(args)))
    return out


def ensure_repo(p: Paths) -> None:
    setup_folder(p)
    if not (p.root / ".git").exists():
        git(p, "init", "-q")
        (p.root / ".gitignore").write_text("*\n!mise.toml\n!.express.json\n!.gitignore\n")
        if not p.config.exists():
            p.config.write_text("[tools]\n")
        save_track(p, Track())
        git(p, "add", "-A")
        git(p, "commit", "-q", "-m", "Express: started")


def commit(p: Paths, message: str) -> bool:
    git(p, "add", "-A")
    if git(p, "diff", "--cached", "--quiet", check=False).returncode == 0:
        return False
    git(p, "commit", "-q", "-m", message)
    return True


@dataclass
class Change:
    rev: str
    date: str
    summary: str


def history(p: Paths, limit: int = 50) -> list[Change]:
    if not (p.root / ".git").exists():
        return []
    out = git(p, "log", f"-{limit}", "--format=%h%x09%cI%x09%s").stdout
    return [Change(*line.split("\t", 2)) for line in out.splitlines() if line.count("\t") == 2]


# Tools ----------------------------------------------------------------------

@dataclass
class Track:
    latest: list[str] = field(default_factory=list)       # tools that follow their newest release
    accepted: dict[str, str] = field(default_factory=dict)  # tool → date its licence was accepted


def load_track(p: Paths) -> Track:
    try:
        data = json.loads(p.track.read_text())
    except (OSError, ValueError):
        return Track()
    return Track(list(data.get("latest", [])), dict(data.get("accepted", {})))


def save_track(p: Paths, t: Track) -> None:
    p.track.write_text(json.dumps({"latest": sorted(set(t.latest)), "accepted": t.accepted},
                                  indent=2) + "\n")


def tools(p: Paths) -> dict[str, str]:
    """mise.toml's [tools]: tool → exact version."""
    try:
        data = tomllib.loads(p.config.read_text())
    except (OSError, ValueError):
        return {}
    out = {}
    for name, value in data.get("tools", {}).items():
        if isinstance(value, dict):
            value = value.get("version", "")
        if isinstance(value, list):
            value = value[0] if value else ""
        out[name] = str(value)
    return out


def split_spec(spec: str) -> tuple[str, str | None]:
    """`npm:@scope/pkg@1.2` → (`npm:@scope/pkg`, `1.2`); a leading @ is a scope."""
    head, sep, version = spec.rpartition("@")
    if not sep or not head or head.endswith(":"):
        return spec, None
    return head, version or None


def short_name(tool: str) -> str:
    """What people call it: `npm:@anthropic-ai/claude-code` → `claude-code`."""
    return tool.split(":", 1)[-1].rsplit("/", 1)[-1]


# Agents and licences ---------------------------------------------------------

@dataclass
class KnownAgent:
    name: str            # Starah's agent name
    title: str
    express: str         # its mise spec
    bins: list[str]
    licence: dict | None


def agents(path: str | None = None) -> list[KnownAgent]:
    try:
        data = json.loads(Path(path or AGENT_CLIS).read_text())
    except (OSError, ValueError):
        return []
    out = []
    for a in data.get("agents", []):
        out.append(KnownAgent(a["name"], a.get("title", a["name"]), a.get("express", ""),
                              a.get("bins", [a["name"]]), a.get("licence")))
    return out


def agent_for_program(program: str, known: list[KnownAgent]) -> KnownAgent | None:
    return next((a for a in known if program in a.bins), None)


def agent_for_tool(tool: str, known: list[KnownAgent]) -> KnownAgent | None:
    return next((a for a in known if a.express and split_spec(a.express)[0] == tool), None)


def may_accept_licences() -> bool:
    """Only the person: never an agent's account, never inside a Starah session."""
    return not (getpass.getuser().startswith("starah-") or os.environ.get("STARAH_AGENT"))


# Changes ----------------------------------------------------------------------

def fresh(p: Paths) -> None:
    """Forget mise's cached lists of versions: "newest now" asks the registries."""
    mise(p, "cache", "clear", check=False)


def latest(p: Paths, tool: str) -> str:
    v = mise(p, "latest", tool).stdout.strip()
    if not v:
        raise ExpressError(_("mise found no release of {tool}").format(tool=tool))
    return v


def add(p: Paths, spec: str, accept_licence: bool = False, known: list[KnownAgent] | None = None) -> str:
    """Installs SPEC (pinned to an exact version; `@latest` or no version means
    "follow its newest release"). Returns the commit message."""
    if not may_accept_licences():
        raise ExpressError(_("Express is the person's: an agent can't add to it."))
    ensure_repo(p)
    tool, version = split_spec(spec)
    t = load_track(p)
    known = agents() if known is None else known
    agent = agent_for_tool(tool, known)
    if agent and agent.licence and tool not in t.accepted:
        if not accept_licence:
            raise ExpressError(
                _("{title} is unfree: {licence} ({url}). Read it, then add it again with --accept-licence.").format(
                    title=agent.title, licence=agent.licence.get("name", _("its licence")),
                    url=agent.licence.get("url", "")))
        if not may_accept_licences():
            raise ExpressError(_("Only the person can accept a licence, not an agent."))
        t.accepted[tool] = datetime.date.today().isoformat()
    follow = version in (None, "latest")
    if follow:
        fresh(p)
    exact = latest(p, tool) if follow else version
    mise(p, "use", "--global", f"{tool}@{exact}", capture=True)
    if follow:
        t.latest = sorted(set(t.latest) | {tool})
    else:
        t.latest = [x for x in t.latest if x != tool]
    save_track(p, t)
    found = sync_shims(p, known=known)
    message = f"Express: add {short_name(tool)} {exact}"
    commit(p, message)
    # An agent among its programs gets its own Starah account (asked once).
    note = declare_agents(found, known)
    return message + (f"\n{note}" if note else "")


def remove(p: Paths, name: str) -> str:
    ensure_repo(p)
    tool = resolve(p, name)
    mise(p, "unuse", "--global", tool)
    t = load_track(p)
    t.latest = [x for x in t.latest if x != tool]
    save_track(p, t)
    sync_shims(p)
    message = f"Express: remove {short_name(tool)}"
    commit(p, message)
    return message


def resolve(p: Paths, name: str) -> str:
    """A tool in mise.toml by its full name or its short one (`codex`)."""
    have = tools(p)
    if name in have:
        return name
    matches = [t for t in have if short_name(t) == name or split_spec(t)[0] == name]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ExpressError(_("{name} isn't in Express").format(name=name))
    raise ExpressError(_("{name} is ambiguous: {matches}").format(name=name, matches=matches))


@dataclass
class Upgrade:
    tool: str
    old: str
    new: str


def upgrade(p: Paths, only: str | None = None, all_tools: bool = False) -> list[Upgrade]:
    """Moves tools that follow their newest release (or ONLY, or all of them) to
    it, one commit each so each can be undone alone."""
    ensure_repo(p)
    have = tools(p)
    t = load_track(p)
    names = [resolve(p, only)] if only else (list(have) if all_tools else [x for x in t.latest if x in have])
    if names:
        fresh(p)
    done = []
    for tool in names:
        new = latest(p, tool)
        old = have.get(tool, "")
        if new and new != old:
            mise(p, "use", "--global", f"{tool}@{new}")
            sync_shims(p)
            commit(p, f"Express: {short_name(tool)} {old} → {new}")
            done.append(Upgrade(tool, old, new))
    if done:
        prune(p)
    return done


def undo(p: Paths) -> str:
    """Takes back the last change (a new commit, so Undo can be undone too). The
    versions it goes back to are still installed: instant, and offline."""
    changes = history(p, 2)
    if len(changes) < 2:
        raise ExpressError(_("Nothing to undo."))
    git(p, "revert", "--no-edit", "HEAD")
    subject = changes[0].summary.removeprefix("Express: ")
    git(p, "commit", "--amend", "-q", "-m", f"Express: undo {subject}")
    mise(p, "install")
    sync_shims(p)
    return _("Undid: {subject}").format(subject=subject)


def prune(p: Paths) -> None:
    """Uninstalls versions no recent state of mise.toml uses (the last
    KEEP_VERSIONS commits stay installed)."""
    keep: dict[str, set[str]] = {}
    for i in range(KEEP_VERSIONS):
        shown = git(p, "show", f"HEAD~{i}:mise.toml", check=False)
        if shown.returncode != 0:
            break
        try:
            data = tomllib.loads(shown.stdout).get("tools", {})
        except ValueError:
            continue
        for tool, v in data.items():
            keep.setdefault(tool, set()).add(str(v))
    out = mise(p, "ls", "--installed", "--json", check=False)
    try:
        installed = json.loads(out.stdout or "{}")
    except ValueError:
        return
    for tool, versions in installed.items():
        for entry in versions:
            v = str(entry.get("version", ""))
            if v and v not in keep.get(tool, set()):
                mise(p, "uninstall", f"{tool}@{v}", check=False)


# Shims ------------------------------------------------------------------------

def _write_shim(path: Path, body: str) -> None:
    path.write_text(f"#!/bin/sh\n{SHIM_MARK}: made by tulsi-express; don't edit.\n{body}\n")
    path.chmod(0o755)


def shim_body(p: Paths, program: str, agent: KnownAgent | None) -> str:
    run = f"{shlex.quote(SELF)} run --express {shlex.quote(str(p.root))} {shlex.quote(program)}"
    if agent is None:
        return f'exec {run} "$@"'
    # As agent-gating.nix wraps packaged agents (ADR 0026, 0028): in a terminal it
    # starts under Starah; elsewhere it runs as the person, and its system changes
    # still go through Starah (TULSI_AGENT). Its own account if Starah has one yet
    # (declare_agents), else terminal-agent's.
    name = shlex.quote(agent.name)
    return "\n".join([
        f"# {agent.title}: started under Starah, like the packaged one.",
        'if [ -n "${STARAH_AGENT:-}" ]; then',
        f'  exec {run} "$@"',
        "fi",
        f"agent={name}",
        f"grep -q '\"{agent.name}\":' {shlex.quote(STARAH_CONFIG)} 2>/dev/null || agent={FALLBACK_AGENT}",
        f'if [ -x {shlex.quote(STARAH)} ] && [ -t 0 ] && [ -t 1 ]; then',
        f'  exec {shlex.quote(STARAH)} run --interactive --agent "$agent" -- {run} "$@"',
        "fi",
        f'TULSI_AGENT="$agent" exec {run} "$@"',
    ])


# Starah accounts --------------------------------------------------------------

EXTRA_AGENTS = "tulsi.agentGating.extraAgents"


def declared(name: str, path: str | None = None) -> bool:
    try:
        data = json.loads(Path(path or STARAH_CONFIG).read_text())
    except (OSError, ValueError):
        return False
    return name in data.get("agents", {})


def with_extra_agents(config: str, names: list[str]) -> str:
    """configuration.nix with NAMES added to tulsi.agentGating.extraAgents (one
    line, added before the final `}` if it isn't there)."""
    pattern = re.compile(rf"^(\s*){re.escape(EXTRA_AGENTS)}\s*=\s*\[([^\]]*)\]\s*;", re.M)
    m = pattern.search(config)
    have = re.findall(r'"([^"]+)"', m.group(2)) if m else []
    merged = have + [n for n in names if n not in have]
    line = f"{EXTRA_AGENTS} = [ " + " ".join(f'"{n}"' for n in merged) + " ];"
    if m:
        return config[:m.start()] + m.group(1) + line + config[m.end():]
    if not config.strip():
        return "{ config, lib, pkgs, ... }:\n{\n  " + line + "\n}\n"
    end = config.rstrip().rfind("}")
    if end < 0:
        raise ExpressError(_("configuration.nix has no closing brace"))
    head = config[:end].rstrip("\n")
    return (head + "\n\n  # Starah accounts for agents added to Express (ADR 0061).\n  "
            + line + "\n" + config[end:].rstrip() + "\n")


def declare_agents(found: dict[str, str], known: list[KnownAgent]) -> str | None:
    """Asks TulsiOS (`tulsi config`, the administrator's password, History) for a
    Starah account for each agent among FOUND's programs that has none yet. Returns
    what to tell the person, or None if nothing was needed."""
    names = sorted({a.name for prog in found if (a := agent_for_program(prog, known))
                    and not declared(a.name)})
    if not names or not shutil.which("tulsi"):
        return None
    titles = ", ".join(next(a.title for a in known if a.name == n) for n in names)
    show = subprocess.run(["tulsi", "config", "show"], capture_output=True, text=True)
    if show.returncode != 0:
        return _("{titles} runs as Starah's terminal-agent for now (tulsi config show failed).").format(titles=titles)
    cache = Path(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")) / "tulsi"
    cache.mkdir(parents=True, exist_ok=True)
    draft = cache / "express-configuration.nix"
    draft.write_text(with_extra_agents(show.stdout, names))
    applied = subprocess.run(["tulsi", "-q", "config", "apply", str(draft),
                              "--summary", f"Starah accounts for {titles} (Express)"],
                             capture_output=True, text=True)
    if applied.returncode != 0:
        return _("{titles} runs as Starah's terminal-agent until it has its own account "
                 "(it wasn't added: {error}).").format(
            titles=titles, error=(applied.stderr or applied.stdout).strip()[:200])
    return _("{titles} now has its own Starah account; choose its level in Agent Privileges.").format(titles=titles)


def programs_in(dirs: list[str]) -> dict[str, str]:
    """Program name → file, from the tools' bin folders (the first one wins)."""
    found: dict[str, str] = {}
    for d in dirs:
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            continue
        for e in entries:
            if e.name.startswith(".") or e.name in found:
                continue
            try:
                mode = os.stat(e.path).st_mode
            except OSError:
                continue
            if stat.S_ISREG(mode) and mode & 0o111:
                found[e.name] = e.path
    return found


def tool_of(program_path: str, installs: dict[str, str]) -> str | None:
    """Which tool a program's file belongs to (its install folder holds it)."""
    best = None
    for tool, where in installs.items():
        if where and (program_path == where or program_path.startswith(where.rstrip("/") + "/")):
            if best is None or len(where) > len(installs[best]):
                best = tool
    return best


def sync_shims(p: Paths, dirs: list[str] | None = None, known: list[KnownAgent] | None = None,
               installs: dict[str, str] | None = None) -> dict[str, str]:
    """bin/ in step with mise.toml: a shim per program, none left over."""
    if dirs is None:
        out = mise(p, "bin-paths", check=False)
        dirs = [d for d in out.stdout.splitlines() if d.strip()]
    if installs is None:
        installs = {}
        for tool in tools(p):
            where = mise(p, "where", tool, check=False).stdout.strip()
            if where:
                installs[tool] = os.path.realpath(where)
    found = programs_in(dirs)
    known = agents() if known is None else known
    p.bin.mkdir(parents=True, exist_ok=True)
    for old in p.bin.iterdir():
        if old.name in ("mise", ".paths.json") or old.name in found:
            continue
        try:
            if SHIM_MARK in old.read_text(errors="replace")[:200]:
                old.unlink()
        except OSError:
            pass
    for program in found:
        _write_shim(p.bin / program, shim_body(p, program, agent_for_program(program, known)))
    by_tool: dict[str, list[str]] = {}
    for program, path in found.items():
        tool = tool_of(os.path.realpath(path), installs) or tool_of(path, installs)
        if tool:
            by_tool.setdefault(tool, []).append(program)
    p.paths_file.write_text(json.dumps({"dirs": dirs, "programs": found, "tools": by_tool},
                                       indent=2) + "\n")
    return found


def run_argv(p: Paths, program: str, args: list[str]) -> tuple[list[str], dict]:
    """What `tulsi-express run PROGRAM` executes: the program's own file in the
    environment, the tools' folders first on PATH. Reads only ~/Express."""
    try:
        data = json.loads(p.paths_file.read_text())
    except (OSError, ValueError):
        raise ExpressError(_("Express has no programs yet: tulsi-express add TOOL")) from None
    target = data.get("programs", {}).get(program)
    if not target:
        raise ExpressError(_("{program} isn't in Express (tulsi-express list)").format(program=program))
    env = dict(os.environ)
    env["DISABLE_AUTOUPDATER"] = "1"
    return inside([target, *args], env, data.get("dirs", [])), env


def environment_ok() -> bool:
    return shutil.which(ENV_PROGRAM) is not None or os.path.isabs(ENV_PROGRAM)
