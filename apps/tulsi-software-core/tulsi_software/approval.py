"""The request `ocimum-approve` shows (used by tulsi-mcp), free of any toolkit; both
windows (GTK and Qt) read it with this.

A JSON request on stdin:
    {"title": str, "reason": str, "changes": [str], "diff": str?, "requester": str}
Exit status: 0 approved, 1 rejected or closed, 2 invalid input.
"""

from __future__ import annotations

import json

from tulsi_i18n import _

APPROVED, REJECTED, INVALID = 0, 1, 2


def parse_request(text: str) -> dict:
    """Validates the request; raises ValueError with a readable message."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"not JSON: {e}") from e
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    changes = data.get("changes")
    if not isinstance(changes, list) or not changes or not all(isinstance(c, str) for c in changes):
        raise ValueError("'changes' must be a non-empty list of strings")
    return {
        "title": str(data.get("title") or _("A program wants to change this system")),
        "reason": str(data.get("reason") or _("(no reason given)")),
        "changes": changes,
        "diff": data.get("diff") if isinstance(data.get("diff"), str) else None,
        "requester": str(data.get("requester") or _("an unknown program")),
    }


def diff_lines(diff: str) -> list[tuple[str, str]]:
    """The diff's lines with their kind: "added", "removed" or "" (for colouring)."""
    out = []
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            out.append((line, "added"))
        elif line.startswith("-") and not line.startswith("---"):
            out.append((line, "removed"))
        else:
            out.append((line, ""))
    return out
