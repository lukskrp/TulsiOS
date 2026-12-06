"""Milestone 2 (ADR 0066): long commands, the home system's install flow, Express, Try
and Approve, with stand-in tulsi-home, tulsi-express and nix scripts."""

from __future__ import annotations

import json
import os
import stat
import sys
import time
from pathlib import Path

import pytest


def wait(qapp, condition, seconds=10.0):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.01)
    return condition()


def script(folder: Path, name: str, body: str) -> Path:
    path = folder / name
    path.write_text(f"#!{sys.executable}\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


@pytest.fixture
def bin_dir(tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", f"{folder}:{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(tmp_path))
    return folder


def test_runner_streams_and_finishes(qapp):
    from sonic_software_center.mainthread import MainThread
    from sonic_software_center.runner import Runner

    runner, done, lines = Runner(MainThread()), [], []
    runner.lineAdded.connect(lines.append)
    runner.start(["sh", "-c", "echo 'tulsi home: Building neofetch…' >&2; echo installed neofetch"],
                 "Installing", "Looking…", lambda *a: done.append(a))
    assert runner.shown and runner.title == "Installing"
    assert wait(qapp, lambda: done)
    # As the GTK version: its last own sentence comes along, even on success.
    assert done == [(True, "installed neofetch\n", "Building neofetch…")]
    assert runner.status == "Building neofetch…" and not runner.shown
    assert "installed neofetch" in lines


def test_runner_cancel_is_ctrl_c(qapp):
    from sonic_software_center.mainthread import MainThread
    from sonic_software_center.runner import Runner

    runner, done = Runner(MainThread()), []
    # Exits 7 on SIGINT, as tulsi-home does after putting things back.
    runner.start(["sh", "-c", "trap 'echo \"tulsi home: Stopped; put back.\" >&2; exit 7' INT; "
                              "while true; do sleep 0.1; done"], "Installing", "…", lambda *a: done.append(a))
    assert wait(qapp, lambda: runner.running)
    time.sleep(0.3)
    runner.cancel()
    assert wait(qapp, lambda: done)
    assert done[0][0] is False and done[0][2] == "Stopped; put back."


PLAN = {"targets": ["neofetch"], "repo": [], "dependencies": ["bash"], "buildTools": [], "update": False,
        "builds": [{"base": "neofetch", "from": "aur", "explicit": ["neofetch"], "commit": "c" * 40,
                    "pkgbuild": "pkgname=neofetch", "missing": ["libfoo.so.1"]}]}


def fake_home(bin_dir: Path, log: Path) -> None:
    script(bin_dir, "tulsi-home", f"""
import json, sys
open({str(log)!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1] == "plan":
    print(json.dumps({PLAN!r}))
elif sys.argv[1] == "install":
    print("tulsi home: Building neofetch…", file=sys.stderr)
    print("neofetch is in your home system.")
elif sys.argv[1] == "search":
    print(json.dumps({{"arch": [], "aur": [{{"name": "neofetch", "version": "7.1", "votes": 44}}]}}))
""")


def test_home_install_shows_the_pkgbuild_then_installs_exactly_that(qapp, bin_dir, tmp_path):
    from sonic_software_center.home import HomeSystem, Review
    from sonic_software_center.mainthread import MainThread
    from sonic_software_center.prompts import Prompts
    from sonic_software_center.runner import Runner

    log = tmp_path / "calls"
    fake_home(bin_dir, log)
    main = MainThread()
    prompts, review = Prompts(), Review()
    home = HomeSystem(main, Runner(main), prompts, review)
    reviewed, asked, messages = [], [], []
    review.requested.connect(lambda *a: reviewed.append(a))
    prompts.askRequested.connect(lambda *a: asked.append(a))
    home.message.connect(lambda text, error: messages.append((text, error)))
    home.install("neofetch")
    assert wait(qapp, lambda: reviewed)
    summary, warning, builds = reviewed[0]
    assert "Built from the AUR: neofetch" in summary and "PKGBUILD runs as you" in warning
    assert builds == [{"label": "neofetch", "pkgbuild": "pkgname=neofetch", "also": ""}]
    review.answer(True)
    # A library Arch doesn't have: asked before anything is built.
    assert wait(qapp, lambda: asked)
    assert asked[0][2] == "Install Anyway" and "libfoo.so.1" in asked[0][1]
    prompts.answer(True)
    assert wait(qapp, lambda: messages)
    assert messages == [("neofetch is in your home system.", False)]
    calls = log.read_text().splitlines()
    assert calls[0] == "plan neofetch"
    assert calls[1] == f"install neofetch --reviewed=neofetch@{'c' * 40}"


def test_declining_the_pkgbuild_builds_nothing(qapp, bin_dir, tmp_path):
    from sonic_software_center.home import HomeSystem, Review
    from sonic_software_center.mainthread import MainThread
    from sonic_software_center.prompts import Prompts
    from sonic_software_center.runner import Runner

    log = tmp_path / "calls"
    fake_home(bin_dir, log)
    main = MainThread()
    review = Review()
    home = HomeSystem(main, Runner(main), Prompts(), review)
    review.requested.connect(lambda *a: review.answer(False))
    home.install("neofetch")
    assert wait(qapp, lambda: "Nothing was changed." in home.status)
    assert log.read_text().splitlines() == ["plan neofetch"]


def test_home_results_under_search(qapp, bin_dir, tmp_path):
    from sonic_software_center.home import HomeSystem, Review
    from sonic_software_center.mainthread import MainThread
    from sonic_software_center.prompts import Prompts
    from sonic_software_center.runner import Runner

    fake_home(bin_dir, tmp_path / "calls")
    main = MainThread()
    home = HomeSystem(main, Runner(main), Prompts(), Review())
    shown = []
    home.search_under("neofetch", lambda: True, lambda: shown.append(1))
    assert wait(qapp, lambda: shown)
    assert home.results.rows()[0]["where"] == "the AUR (44 votes)"


def test_express_page_and_licence(qapp, bin_dir, tmp_path, monkeypatch):
    log = tmp_path / "express-calls"
    script(bin_dir, "tulsi-express", f"""
import json, sys
open({str(log)!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[1:] == ["list", "--json"]:
    print(json.dumps({{"tools": [{{"tool": "npm:@x/agent", "name": "agent", "version": "2.0",
                                   "follows_newest": True, "agent": "x", "programs": ["agent"]}}]}}))
else:
    print("done: " + " ".join(sys.argv[1:]))
""")
    clis = tmp_path / "agent-clis.json"
    clis.write_text(json.dumps({"agents": [
        {"name": "x", "title": "X Agent", "attr": "x-agent", "express": "npm:@x/agent"},
        {"name": "y", "title": "Y Agent", "attr": "y-agent", "express": "npm:@y/agent",
         "licence": {"name": "Y terms", "url": "https://y/terms"}}]}))
    from tulsi_software import express_model

    monkeypatch.setattr(express_model, "AGENT_CLIS", str(clis))
    from sonic_software_center.express import Express
    from sonic_software_center.mainthread import MainThread
    from sonic_software_center.prompts import Prompts

    prompts = Prompts()
    express = Express(MainThread(), prompts)
    assert express.available
    newest = express.agents_model(["x-agent", "y-agent"])
    express.refresh()
    assert wait(qapp, lambda: express.tools.count == 1 and newest.count == 2)
    rows = {r["spec"]: r for r in newest.rows()}
    assert rows["npm:@x/agent"]["inExpress"] and rows["npm:@x/agent"]["standing"] == "2.0 in Express"
    assert not rows["npm:@y/agent"]["inExpress"]
    assert "starts under Starah" in express.tools.rows()[0]["detail"]
    asked = []
    prompts.askRequested.connect(lambda *a: asked.append(a))
    express.add("npm:@y/agent")
    assert asked and asked[0][2] == "Accept and Add" and "Y terms" in asked[0][1]
    prompts.answer(True)
    assert wait(qapp, lambda: not express.busy and "add npm:@y/agent --accept-licence" in log.read_text())


def test_try_fetches_then_runs(qapp, tmp_path, monkeypatch):
    pkg = tmp_path / "store" / "sl"
    (pkg / "share" / "applications").mkdir(parents=True)
    (pkg / "share" / "applications" / "sl.desktop").write_text("[Desktop Entry]\n")
    (pkg / "bin").mkdir()
    script(pkg / "bin", "sl", "pass\n")
    fake_nix = script(tmp_path, "nix", f"""
import sys
print("copying path from the cache...", file=sys.stderr)
print({str(pkg)!r})
""")
    monkeypatch.setenv("TULSI_TRY_NIX", str(fake_nix))
    from sonic_software_center import try_window
    from sonic_software_center.mainthread import MainThread

    # The package is in a temporary folder, not /nix/store.
    monkeypatch.setattr(try_window, "store_path", lambda out: Path(out.strip()) if out.strip() else None)
    trial = try_window.Trial("sl", "sl", MainThread())
    trial.start()
    assert wait(qapp, lambda: not trial.busy)
    assert trial.heading == "Trying sl." and trial.canInstall


def test_approve_reads_and_answers():
    from sonic_software_center.approve_window import Request
    from tulsi_software.approval import APPROVED, REJECTED, parse_request

    req = Request(parse_request(json.dumps({"changes": ["+ package vlc"], "diff": "+a\n-b\n c",
                                            "requester": "claude"})))
    assert req.changes == ["Install vlc"]
    assert [d["kind"] for d in req.diff] == ["added", "removed", ""]
    assert req.result == REJECTED  # closing the window rejects
    req.approve()
    assert req.result == APPROVED
