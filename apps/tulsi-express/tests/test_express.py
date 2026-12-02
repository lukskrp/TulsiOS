"""Express (ADR 0061), with a stand-in for mise and for the compatibility environment."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tulsi_express import core, folder

HERE = Path(__file__).parent

AGENTS = [
    core.KnownAgent("claude", "Claude Code", "npm:@anthropic-ai/claude-code", ["claude"],
                    {"name": "Anthropic's terms", "url": "https://example.invalid/terms"}),
    core.KnownAgent("codex", "Codex CLI", "npm:@openai/codex", ["codex"], None),
]


@pytest.fixture
def express(tmp_path, monkeypatch):
    """~/Express in a temporary home, mise and the environment faked."""
    home = tmp_path / "home"
    home.mkdir()
    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    (bindir / "mise").write_text(f"#!/bin/sh\nexec {sys.executable} {HERE / 'fake_mise.py'} \"$@\"\n")
    (bindir / "mise").chmod(0o755)
    env_prog = tmp_path / "env-run"
    # The environment's stand-in: TULSI_EXPRESS_PATH first, then run it.
    env_prog.write_text('#!/bin/sh\n[ -n "$TULSI_EXPRESS_PATH" ] && PATH="$TULSI_EXPRESS_PATH:$PATH"\n'
                        f'PATH="{bindir}:$PATH"\nexport PATH\nexec "$@"\n')
    env_prog.chmod(0o755)
    monkeypatch.setattr(core, "ENV_PROGRAM", str(env_prog))
    monkeypatch.setattr(core, "SELF", "/run/current-system/sw/bin/tulsi-express")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("FAKE_MISE_LATEST", json.dumps({
        "npm:@openai/codex": "0.90.0", "npm:@anthropic-ai/claude-code": "2.4.1", "node": "24.1.0"}))
    monkeypatch.setenv("FAKE_MISE_BINS", json.dumps({"node": ["node", "npm", "npx"]}))
    monkeypatch.delenv("STARAH_AGENT", raising=False)
    monkeypatch.setattr(core, "agents", lambda path=None: AGENTS)
    return core.Paths.of(home=str(home))


def test_specs():
    assert core.split_spec("npm:@anthropic-ai/claude-code") == ("npm:@anthropic-ai/claude-code", None)
    assert core.split_spec("npm:@anthropic-ai/claude-code@2.4.1") == ("npm:@anthropic-ai/claude-code", "2.4.1")
    assert core.split_spec("node@22") == ("node", "22")
    assert core.split_spec("pipx:aider-chat@latest") == ("pipx:aider-chat", "latest")
    assert core.short_name("npm:@anthropic-ai/claude-code") == "claude-code"


def test_add_pins_the_newest_and_makes_shims(express):
    msg = core.add(express, "npm:@openai/codex", known=AGENTS)
    assert msg == "Express: add codex 0.90.0"
    assert core.tools(express) == {"npm:@openai/codex": "0.90.0"}
    assert core.load_track(express).latest == ["npm:@openai/codex"]
    shim = (express.bin / "codex").read_text()
    # An agent: under Starah in a terminal, with TULSI_AGENT otherwise; its own
    # account once Starah has one, terminal-agent's until then.
    assert "agent=codex" in shim and "|| agent=terminal-agent" in shim
    assert 'run --interactive --agent "$agent" --' in shim
    assert 'TULSI_AGENT="$agent" exec' in shim
    assert f"run --express {express.root} codex" in shim
    assert os.access(express.bin / "codex", os.X_OK)
    assert (express.bin / "mise").exists() and (express.root / "README.txt").exists()
    paths = json.loads(express.paths_file.read_text())
    assert paths["tools"] == {"npm:@openai/codex": ["codex"]}


def test_the_agent_shim_picks_its_starah_account(express, tmp_path, monkeypatch):
    starah_config = tmp_path / "starah.json"
    monkeypatch.setattr(core, "STARAH_CONFIG", str(starah_config))
    me = tmp_path / "tulsi-express"
    me.write_text('#!/bin/sh\necho "TULSI_AGENT=$TULSI_AGENT"\n')
    me.chmod(0o755)
    monkeypatch.setattr(core, "SELF", str(me))
    core.add(express, "npm:@openai/codex", known=AGENTS)
    shim = str(express.bin / "codex")
    # No terminal here: it runs with TULSI_AGENT. Starah doesn't know codex yet.
    out = subprocess.run([shim], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert out.stdout.strip() == "TULSI_AGENT=terminal-agent"
    starah_config.write_text(json.dumps({"agents": {"codex": {"level": 1}}}))
    out = subprocess.run([shim], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert out.stdout.strip() == "TULSI_AGENT=codex"
    assert core.declared("codex", str(starah_config))
    assert not core.declared("claude", str(starah_config))


def test_extra_agents_in_configuration():
    base = "{ config, lib, pkgs, ... }:\n{\n  services.foo.enable = true;\n}\n"
    one = core.with_extra_agents(base, ["codex"])
    assert 'tulsi.agentGating.extraAgents = [ "codex" ];' in one
    two = core.with_extra_agents(one, ["claude", "codex"])
    assert two.count("tulsi.agentGating.extraAgents") == 1
    assert 'tulsi.agentGating.extraAgents = [ "codex" "claude" ];' in two
    assert core.with_extra_agents("", ["codex"]).startswith("{ config, lib, pkgs, ... }:")


def test_ordinary_tools_run_as_the_person(express):
    core.add(express, "node@24.1.0", known=AGENTS)
    shim = (express.bin / "node").read_text()
    assert "starah" not in shim and shim.rstrip().endswith('node "$@"')
    assert core.load_track(express).latest == []     # an exact version doesn't follow
    assert {"node", "npm", "npx"} <= set(json.loads(express.paths_file.read_text())["programs"])


def test_run_uses_the_tools_folders_and_reads_only_express(express):
    core.add(express, "npm:@openai/codex", known=AGENTS)
    os.chmod(express.root, 0o555)                    # read-only, as in a Starah session
    try:
        argv, env = core.run_argv(express, "codex", ["--help"])
        out = subprocess.run(argv, env=env, capture_output=True, text=True)
    finally:
        os.chmod(express.root, 0o755)
    assert out.stdout.strip() == "codex 0.90.0 --help"
    assert env["DISABLE_AUTOUPDATER"] == "1"
    with pytest.raises(core.ExpressError):
        core.run_argv(express, "nope", [])


def test_unfree_agents_need_the_licence_and_the_person(express, monkeypatch):
    with pytest.raises(core.ExpressError, match="unfree"):
        core.add(express, "npm:@anthropic-ai/claude-code", known=AGENTS)
    monkeypatch.setenv("STARAH_AGENT", "claude")
    with pytest.raises(core.ExpressError, match="the person"):
        core.add(express, "npm:@anthropic-ai/claude-code", accept_licence=True, known=AGENTS)
    monkeypatch.delenv("STARAH_AGENT")
    core.add(express, "npm:@anthropic-ai/claude-code", accept_licence=True, known=AGENTS)
    assert "npm:@anthropic-ai/claude-code" in core.load_track(express).accepted


def test_upgrade_is_one_commit_and_undo_goes_back_offline(express, monkeypatch):
    core.add(express, "npm:@openai/codex", known=AGENTS)
    monkeypatch.setenv("FAKE_MISE_LATEST", json.dumps({"npm:@openai/codex": "0.91.0"}))
    done = core.upgrade(express)
    assert [(d.old, d.new) for d in done] == [("0.90.0", "0.91.0")]
    assert core.history(express)[0].summary == "Express: codex 0.90.0 → 0.91.0"
    argv, env = core.run_argv(express, "codex", [])
    assert subprocess.run(argv, env=env, capture_output=True, text=True).stdout.strip() == "codex 0.91.0"
    # Nothing new: no commit.
    assert core.upgrade(express) == []
    # Undo: back to 0.90.0, still installed (no download).
    monkeypatch.setenv("FAKE_MISE_LATEST", "{}")
    assert core.undo(express) == "Undid: codex 0.90.0 → 0.91.0"
    assert core.tools(express) == {"npm:@openai/codex": "0.90.0"}
    argv, env = core.run_argv(express, "codex", [])
    assert subprocess.run(argv, env=env, capture_output=True, text=True).stdout.strip() == "codex 0.90.0"
    assert core.history(express)[0].summary.startswith("Express: undo codex")


def test_remove_takes_the_shims_away(express):
    core.add(express, "npm:@openai/codex", known=AGENTS)
    core.remove(express, "codex")
    assert core.tools(express) == {}
    assert not (express.bin / "codex").exists()
    assert (express.bin / "mise").exists()
    with pytest.raises(core.ExpressError):
        core.remove(express, "codex")


def test_prune_keeps_recent_versions(express, monkeypatch):
    core.add(express, "npm:@openai/codex", known=AGENTS)
    for v in ("0.91.0", "0.92.0", "0.93.0"):
        monkeypatch.setenv("FAKE_MISE_LATEST", json.dumps({"npm:@openai/codex": v}))
        core.upgrade(express)
    installed = sorted(d.name for d in (express.data / "installs" / "npm-openai-codex").iterdir())
    assert installed == ["0.91.0", "0.92.0", "0.93.0"]


def test_mise_env_keeps_express_apart(tmp_path):
    p = core.Paths.of(home=str(tmp_path))
    env = core.mise_env(p, {"HOME": "/var/lib/starah-agents/claude/home/alice"})
    assert env["MISE_DATA_DIR"] == str(tmp_path / "Express" / ".mise")
    assert env["MISE_GLOBAL_CONFIG_FILE"] == str(tmp_path / "Express" / "mise.toml")
    # Its cache and state go to whoever runs it (an agent writes to its own home).
    assert env["MISE_STATE_DIR"].startswith("/var/lib/starah-agents/claude/home/alice/")
    assert env["MISE_NOT_FOUND_AUTO_INSTALL"] == "0"
    # Newest now: no cached version lists.
    assert env["NPM_CONFIG_PREFER_ONLINE"] == "true"


def test_bookmarks():
    path = Path("/home/alice/Express")
    assert folder.gtk_bookmarks("", path) == "file:///home/alice/Express Express\n"
    added = folder.gtk_bookmarks("file:///home/alice/Projects\n", path)
    assert added.splitlines() == ["file:///home/alice/Projects", "file:///home/alice/Express Express"]
    assert folder.gtk_bookmarks(added, path) is None
    xbel = '<?xml version="1.0"?>\n<xbel>\n</xbel>\n'
    out = folder.kde_places(xbel, path)
    assert 'href="file:///home/alice/Express"' in out and out.count("</xbel>") == 1
    assert folder.kde_places(out, path) is None


def test_bookmark_once(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    folder.bookmark(Path("/home/alice/Express"))
    gtk = tmp_path / "config" / "gtk-3.0" / "bookmarks"
    assert "Express" in gtk.read_text()
    gtk.write_text("")                               # the person removed it
    folder.bookmark(Path("/home/alice/Express"))
    assert gtk.read_text() == ""
