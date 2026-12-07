"""tulsi-express: the newest agents and tools right away, in ~/Express (ADR 0061).

  tulsi-express add TOOL[@VERSION] [--accept-licence]
                                 any mise tool: npm:@openai/codex, pipx:aider-chat,
                                 node@22, …; without a version it follows the newest
  tulsi-express remove TOOL      (its full name or short one: codex)
  tulsi-express upgrade [TOOL] [--all] [--notify]
                                 newest versions now (tools that follow theirs, or all)
  tulsi-express list [--json]    what's here
  tulsi-express history [--json] every change
  tulsi-express undo             take back the last change
  tulsi-express mise ARGS…       mise itself, in Express (the `mise` command)
  tulsi-express registry         what mise can install
  tulsi-express run PROGRAM ARGS…  (what the shims in ~/Express/bin run)
  tulsi-express setup-folder     (at login: ~/Express, its README, bookmarks)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

from tulsi_i18n import _

from . import core, folder


def notify(text: str) -> None:
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Express", "-i", "software-update-available", "Express", text],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cmd_list(p: core.Paths, as_json: bool) -> int:
    have = core.tools(p)
    t = core.load_track(p)
    known = core.agents()
    try:
        by_tool = json.loads(p.paths_file.read_text()).get("tools", {})
    except (OSError, ValueError):
        by_tool = {}
    rows = []
    for tool, version in sorted(have.items()):
        agent = core.agent_for_tool(tool, known)
        progs = sorted(by_tool.get(tool, []))
        rows.append({"tool": tool, "name": agent.title if agent else core.short_name(tool),
                     "version": version, "follows_newest": tool in t.latest,
                     "agent": agent.name if agent else None, "programs": progs})
    if as_json:
        print(json.dumps({"tools": rows, "folder": str(p.root)}, indent=2))
    elif not rows:
        print(_("Express is empty. Add a tool: tulsi-express add npm:@openai/codex"))
    else:
        for r in rows:
            follow = _("  (follows the newest)") if r["follows_newest"] else ""
            print(f"{r['name']:<24} {r['version']:<14} {r['tool']}{follow}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    # `run` and `mise` pass everything after them through untouched.
    if argv[:1] == ["run"]:
        rest = argv[1:]
        root = None
        if rest[:1] == ["--express"] and len(rest) >= 2:
            root, rest = rest[1], rest[2:]
        if not rest:
            print(_("usage: tulsi-express run [--express DIR] PROGRAM [ARGS…]"), file=sys.stderr)
            return 2
        p = core.Paths.of(root=root)
        try:
            args, env = core.run_argv(p, rest[0], rest[1:])
        except core.ExpressError as e:
            print(f"tulsi-express: {e}", file=sys.stderr)
            return 127
        os.execvpe(args[0], args, env)
    if argv[:1] == ["mise"]:
        # mise itself, in Express. Only a change to mise.toml becomes a change in
        # Express's history (and new shims); looking around changes nothing.
        p = core.Paths.of()
        core.setup_folder(p)
        before = p.config.read_text() if p.config.exists() else None
        env = core.mise_env(p)
        code = subprocess.run(core.inside(["mise", *argv[1:]], env), env=env).returncode
        after = p.config.read_text() if p.config.exists() else None
        if after != before:
            core.ensure_repo(p)
            core.sync_shims(p)
            core.commit(p, "Express: mise " + " ".join(argv[1:])[:60])
        return code
    if argv[:1] == ["registry"]:
        # What mise can install (read-only; the Software Center's Add a Tool…).
        p = core.Paths.of()
        env = core.mise_env(p)
        return subprocess.run(core.inside(["mise", "registry"], env), env=env).returncode

    ap = argparse.ArgumentParser(prog="tulsi-express", description=_("Express (ADR 0061)"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("spec")
    a.add_argument("--accept-licence", action="store_true")
    r = sub.add_parser("remove")
    r.add_argument("tool")
    u = sub.add_parser("upgrade")
    u.add_argument("tool", nargs="?")
    u.add_argument("--all", action="store_true")
    u.add_argument("--notify", action="store_true")
    ls = sub.add_parser("list")
    ls.add_argument("--json", action="store_true")
    h = sub.add_parser("history")
    h.add_argument("--json", action="store_true")
    sub.add_parser("undo")
    sub.add_parser("setup-folder")
    args = ap.parse_args(argv)

    p = core.Paths.of()
    try:
        if args.cmd == "setup-folder":
            core.setup_folder(p)
            folder.bookmark(p.root)
            return 0
        if args.cmd == "add":
            print(core.add(p, args.spec, args.accept_licence))
        elif args.cmd == "remove":
            print(core.remove(p, args.tool))
        elif args.cmd == "upgrade":
            if not p.config.exists():
                return 0
            done = core.upgrade(p, args.tool, args.all)
            for d in done:
                print(f"{core.short_name(d.tool)}: {d.old} → {d.new}")
            if not done and not args.notify:
                print(_("Everything in Express is at its newest."))
            if done and args.notify:
                notify("\n".join(_("{name} {version} is ready in Express.").format(
                    name=core.short_name(d.tool), version=d.new) for d in done))
        elif args.cmd == "list":
            return cmd_list(p, args.json)
        elif args.cmd == "history":
            changes = core.history(p)
            if args.json:
                print(json.dumps([c.__dict__ for c in changes], indent=2))
            else:
                for c in changes:
                    print(f"{c.rev}  {c.date[:16].replace('T', ' ')}  {c.summary}")
        elif args.cmd == "undo":
            print(core.undo(p))
    except core.ExpressError as e:
        print(f"tulsi-express: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
