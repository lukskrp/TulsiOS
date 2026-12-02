"""Express on the AI Agents page (ADR 0061): specs from agent-clis.json, tulsi-express's list."""

import json
import os
from pathlib import Path

from ocimum_software_center import ai_agents, express_model as em

# The package's check sets it (its source is only this app); in the repo, the file.
TABLE = Path(os.environ.get("TULSI_AGENT_CLIS")
             or Path(__file__).resolve().parents[3] / "data" / "agent-clis.json")


def test_agents_with_an_express_spec():
    found = em.agents(TABLE.read_text())
    names = {a.name for a in found}
    assert {"claude", "codex", "gemini", "opencode", "aider"} <= names
    claude = next(a for a in found if a.name == "claude")
    assert claude.spec == "npm:@anthropic-ai/claude-code" and claude.licence
    codex = next(a for a in found if a.name == "codex")
    assert codex.licence is None


def test_each_express_agent_is_on_the_ai_agents_page():
    page = set(ai_agents.attrs(ai_agents.load()))
    for a in em.agents(TABLE.read_text()):
        assert a.attr in page, a.attr


def test_list_and_commands():
    text = json.dumps({"tools": [{"tool": "npm:@openai/codex", "name": "Codex CLI", "version": "0.90.0",
                                  "follows_newest": True, "agent": "codex", "programs": ["codex"]}]})
    tools = em.parse_list(text)
    assert em.tool_for("npm:@openai/codex", tools).version == "0.90.0"
    assert em.tool_for("npm:@google/gemini-cli", tools) is None
    assert em.command("add", "npm:@anthropic-ai/claude-code", True, prog="/x/tulsi-express") == \
        ["/x/tulsi-express", "add", "npm:@anthropic-ai/claude-code", "--accept-licence"]
    assert em.command("upgrade", prog="t") == ["t", "upgrade"]
