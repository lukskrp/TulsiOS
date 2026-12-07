"""What AI agents did on this computer (Agent Activity, ADR 0055), without GTK.

Two records are joined:
- Starah's audit log (org.starah.Broker1.AuditLog, JSON lines): the sessions a
  person started, the snapshots of /home around them, the requests agents made,
  and the system changes made through tulsid (`change`: the commit and who
  approved it);
- tulsid's history (org.tulsi.Manager1.History): every system change, with
  `by: starah-<agent>` for an agent's, and its undo when there is one.

A system change is undone through the Software Center (tulsid's Undo); a session's
file changes are listed from snapper (`snapper -c home status PRE..POST`) and put
back from the pre snapshot with File History's `restore`.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import history
from tulsi_i18n import _

AGENT_PREFIX = "starah-"


@dataclass
class Item:
    kind: str  # "change", "session" or "refused"
    time: int
    agent: str
    title: str
    detail: str = ""
    # change: the tulsid commit, whether it was undone since, who approved it.
    commit: str = ""
    summary: str = ""
    undone: bool = False
    approved_by: str = ""
    # session: the folder shared, its snapshots (None: none taken), exit status.
    shared: str = ""
    pre: int | None = None
    post: int | None = None
    status: int | None = None
    unit: str = ""
    # session: on the person's own files (interactive), or only in its workspace.
    on_my_files: bool = False
    extra: dict = field(default_factory=dict)

    @property
    def when(self) -> str:
        return datetime.fromtimestamp(self.time).strftime("%Y-%m-%d %H:%M")


def parse_audit(text: str) -> list[dict]:
    """The audit log's entries, oldest first; lines that aren't JSON are skipped."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and "event" in entry:
            out.append(entry)
    return out


def change_title(summary: str) -> str:
    """"tulsi: install cowsay" → "Installed cowsay"-style wording stays tulsid's own,
    without its prefix."""
    text = summary.removeprefix("tulsi: ").strip()
    return text[:1].upper() + text[1:] if text else _("A system change")


def approval_text(by: str) -> str:
    if not by or by == "unknown":
        return ""
    if by in ("the agent's level", "your rules"):
        return _("allowed by {by}").format(by=by)
    return _("approved by {by}").format(by=by)


def build(audit: list[dict], changes: list[dict], me: str) -> list[Item]:
    """The activity `me` may see, newest first: every agent's system changes (they
    change everyone's computer), and the sessions `me` started with what they did
    to `me`'s files, plus what agents were refused."""
    items: list[Item] = []

    # System changes: tulsid's history is the truth; the audit names the approval.
    recorded = {e.get("change"): e for e in audit if e.get("event") == "change" and e.get("change")}
    undone = {
        c["summary"].removeprefix("tulsi: undo ").strip()
        for c in changes
        if c.get("summary", "").startswith("tulsi: undo ")
    }
    for c in changes:
        by = c.get("by", "")
        if not by.startswith(AGENT_PREFIX):
            continue
        summary = c.get("summary", "")
        if summary.startswith("tulsi: undo "):
            continue
        rec = recorded.get(c.get("commit"), {})
        items.append(
            Item(
                kind="change",
                time=int(c.get("time", 0)),
                agent=by.removeprefix(AGENT_PREFIX),
                title=change_title(summary),
                commit=c.get("commit", ""),
                summary=summary,
                undone=summary.removeprefix("tulsi: ").strip() in undone,
                approved_by=rec.get("approved_by", ""),
                detail=approval_text(rec.get("approved_by", "")),
            )
        )

    # Sessions `me` started, with their snapshots and how they ended.
    snaps = {e.get("unit"): e for e in audit if e.get("event") == "snapshots"}
    exits = {e.get("unit"): e for e in audit if e.get("event") == "exit"}
    for e in audit:
        if e.get("event") != "run" or e.get("by") != me:
            continue
        unit = e.get("unit", "")
        s = snaps.get(unit, {})
        pre = s.get("pre", e.get("snapshot_pre"))
        post = s.get("post")
        status = exits.get(unit, {}).get("status")
        where = e.get("cwd") or ""
        if e.get("whole_home"):
            where = "your home folder"
        on_my_files = bool(e.get("interactive")) and not e.get("drive")
        items.append(
            Item(
                kind="session",
                time=int(e.get("time", 0)),
                agent=e.get("agent", ""),
                title=_("Worked in {where}").format(where=where) if e.get("interactive") and where
                else _("Ran a task in its own workspace"),
                on_my_files=on_my_files,
                shared=s.get("shared", e.get("cwd", "")),
                pre=int(pre) if pre not in (None, "") else None,
                post=int(post) if post not in (None, "") else None,
                status=status,
                unit=unit,
            )
        )

    # Requests that were not allowed (by the level, the rules or the person).
    for e in audit:
        event = e.get("event")
        result = e.get("result") or {}
        if event in ("ask", "check") and result.get("outcome") == "deny":
            what = e.get("title") or e.get("action", "")
            items.append(
                Item(
                    kind="refused",
                    time=int(e.get("time", 0)),
                    agent=e.get("agent", ""),
                    title=_("Not allowed: {what}").format(what=what),
                    detail=result.get("why", ""),
                )
            )
        elif event == "decide" and not e.get("approved"):
            items.append(
                Item(
                    kind="refused",
                    time=int(e.get("time", 0)),
                    agent=e.get("agent", ""),
                    title=_("You turned down: {action}").format(action=e.get("action", "")),
                    detail=_("request {id}").format(id=e.get("id")),
                )
            )

    items.sort(key=lambda i: i.time, reverse=True)
    return items


@dataclass
class FileChange:
    kind: str  # "added", "changed" or "removed"
    path: Path


def parse_status(text: str, home: Path) -> list[FileChange]:
    """`snapper status PRE..POST` lines ("+..... /home/a/x", "c..... …", "-..... …"),
    limited to `home` (a person sees only their own files)."""
    kinds = {"+": "added", "-": "removed", "c": "changed", "t": "changed"}
    out = []
    home = Path(home)
    for line in text.splitlines():
        flags, _unused, path = line.partition(" ")
        if not flags or not path:
            continue
        kind = kinds.get(flags[0])
        p = Path(path.strip())
        if kind is None or not (p == home or home in p.parents):
            continue
        # snapper's own folder and caches are not the person's work.
        if ".snapshots" in p.parts or ".cache" in p.relative_to(home).parts[:1]:
            continue
        out.append(FileChange(kind, p))
    return out


def file_changes(item: Item, home: Path | None = None) -> list[FileChange]:
    """What a session changed in the person's home, from its snapshots."""
    if item.pre is None or item.post is None:
        return []
    home = home or Path.home()
    out = subprocess.run(
        ["snapper", "-c", "home", "status", f"{item.pre}..{item.post}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return parse_status(out, home)


def put_back(change: FileChange, pre: int) -> str:
    """Puts one file the way it was before the session: an added file goes to the
    trash; a changed or removed one comes back from the pre snapshot (whatever is
    there now goes to the trash first, as File History does). Returns what happened."""
    if change.kind == "added":
        if change.path.exists() or change.path.is_symlink():
            history.trash(change.path)
        return _("moved {name} to the trash").format(name=change.path.name)
    version = history.version_at(change.path, pre)
    if version is None:
        raise RuntimeError(_("{path} is not in snapshot {number}").format(path=change.path, number=pre))
    history.restore(change.path, version)
    return _("put back {name}").format(name=change.path.name)
