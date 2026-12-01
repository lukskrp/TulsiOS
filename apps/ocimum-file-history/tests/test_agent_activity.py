import json
from pathlib import Path

from ocimum_file_history import agent_activity as aa
from test_history import home  # noqa: F401  (fixture)

AUDIT = "\n".join(
    json.dumps(e)
    for e in [
        {"time": 100, "event": "ask", "agent": "assistant", "action": "org.tulsi.apply",
         "title": "Install cowsay", "result": {"outcome": "pending", "id": 4}},
        {"time": 105, "event": "decide", "id": 4, "agent": "assistant",
         "action": "org.tulsi.apply", "approved": True, "by": "alice"},
        {"time": 110, "event": "change", "agent": "assistant", "action": "org.tulsi.apply",
         "change": "abc1234", "summary": "tulsi: install cowsay", "request": 4,
         "approved_by": "alice"},
        {"time": 200, "event": "run", "agent": "claude", "argv": ["/bin/claude"],
         "unit": "starah-claude-1-1.service", "by": "alice", "interactive": True,
         "cwd": "/home/alice/project", "whole_home": False, "drive": False,
         "snapshot_pre": "41"},
        {"time": 150, "event": "run", "agent": "assistant", "argv": ["/bin/tulsi"],
         "unit": "u3", "by": "alice"},
        {"time": 260, "event": "exit", "unit": "starah-claude-1-1.service", "status": 0},
        {"time": 261, "event": "snapshots", "agent": "claude",
         "unit": "starah-claude-1-1.service", "shared": "/home/alice/project",
         "pre": "41", "post": "42"},
        {"time": 300, "event": "run", "agent": "claude", "unit": "u2", "by": "bob",
         "interactive": True, "cwd": "/home/bob"},
        {"time": 400, "event": "check", "agent": "assistant",
         "action": "org.freedesktop.policykit.exec", "detail": None,
         "result": {"outcome": "deny", "why": "no agent may do this"}},
        {"time": 410, "event": "decide", "id": 5, "agent": "assistant",
         "action": "org.tulsi.configure", "approved": False, "by": "alice"},
    ]
) + "\nnot json\n"

HISTORY = [
    {"commit": "def5678", "time": 500, "summary": "tulsi: undo install cowsay", "by": "alice"},
    {"commit": "abc1234", "time": 110, "summary": "tulsi: install cowsay",
     "by": "starah-assistant", "action": "org.tulsi.apply"},
    {"commit": "0001111", "time": 50, "summary": "tulsi: install sl", "by": "starah-assistant"},
    {"commit": "0002222", "time": 40, "summary": "tulsi: install hello", "by": "alice"},
]


def test_build_joins_audit_and_history():
    items = aa.build(aa.parse_audit(AUDIT), HISTORY, "alice")
    assert [i.kind for i in items] == ["refused", "refused", "session", "session", "change", "change"]
    # A run that isn't interactive works only in the agent's own folder.
    own = next(i for i in items if i.unit == "u3")
    assert own.title == "Ran a task in its own workspace" and not own.on_my_files
    cowsay = next(i for i in items if i.commit == "abc1234")
    assert cowsay.title == "Install cowsay"
    assert cowsay.agent == "assistant"
    assert cowsay.undone and cowsay.detail == "approved by alice"
    # An older change without a Starah record is still listed, without an approval.
    sl = next(i for i in items if i.commit == "0001111")
    assert not sl.undone and sl.detail == ""
    # A person's own changes are not agent activity.
    assert not any(i.commit == "0002222" for i in items)
    session = next(i for i in items if i.unit == "starah-claude-1-1.service")
    assert session.on_my_files
    assert (session.pre, session.post, session.status) == (41, 42, 0)
    assert session.title == "Worked in /home/alice/project"
    # bob's session is bob's.
    assert all(i.unit != "u2" for i in items)


def test_parse_status_keeps_my_files_only():
    text = "\n".join([
        "+..... /home/alice/project/new.txt",
        "c..... /home/alice/project/main.py",
        "-..... /home/alice/project/old.txt",
        "c..... /home/bob/secret",
        "+..... /home/alice/.cache/x",
        "c.... ",
    ])
    changes = aa.parse_status(text, Path("/home/alice"))
    assert [(c.kind, c.path.name) for c in changes] == [
        ("added", "new.txt"), ("changed", "main.py"), ("removed", "old.txt")]


def test_put_back_restores_from_the_pre_snapshot(home, monkeypatch):  # noqa: F811
    trashed = []
    monkeypatch.setattr(aa.history, "trash", lambda p: (trashed.append(p.name), p.unlink()))
    notes = home / "alice" / "notes.txt"
    # Changed since snapshot 2: comes back as it was there.
    assert aa.put_back(aa.FileChange("changed", notes), 2) == "put back notes.txt"
    assert notes.read_text() == "v1" and trashed == ["notes.txt"]
    # Added by the session: goes to the trash.
    new = home / "alice" / "new.txt"
    new.write_text("agent's")
    aa.put_back(aa.FileChange("added", new), 2)
    assert not new.exists() and trashed[-1] == "new.txt"
