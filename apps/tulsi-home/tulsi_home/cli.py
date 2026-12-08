"""tulsi-home (`tulsi home`): software just for you, from Arch Linux and the AUR (ADR 0064).

  tulsi home install NAME…|FOLDER|FILE
                                    from Arch Linux's repositories, else the AUR
                                    (its PKGBUILD is shown first); FOLDER: your own PKGBUILD;
                                    FILE: a downloaded .deb or .rpm, made an Arch package
                                    (what it needs comes from Arch Linux)
  tulsi home remove NAME…
  tulsi home update                 everything in the home system, Arch's way (all at once)
  tulsi home search WORDS
  tulsi home list [--json]
  tulsi home run PROGRAM [ARGS…]    run something from the home system
  tulsi home shell                  a shell inside it
  tulsi home yay [ARGS…]            run yay directly against the home system (AUR + Arch)
  tulsi home export NAME            (again) put NAME's apps in the menu, its commands on PATH
  tulsi home generations            the kept states, one before each change
  tulsi home rollback [N]           back to before the last change (or generation N)
  tulsi home reset                  delete the home system (TulsiOS itself is unchanged)
  tulsi home info
  tulsi home check [--notify]       updates waiting (installs nothing)

For windows and scripts (JSON): `find NAME…` (exact names in Arch and the AUR, no
setup needed), `plan TARGET…` (what install would do: each PKGBUILD and its AUR
commit), then `install TARGET… --reviewed=BASE@COMMIT,…` builds exactly what was
looked at; `plan --update` and `update --reviewed=…` the same for updates. `list`, `search`, `generations` and `check` take --json.

The home system is a Linux file hierarchy (usr, etc, opt, var) in ~/.local/system,
yours alone: TulsiOS doesn't check what it installs, and doesn't depend on it.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from tulsi_i18n import _, ngettext

import shlex
from . import aur, core, ops, sudo_bridge


def say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def ask(question: str) -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        return input(_("{question} [y/N] ").format(question=question)).strip().lower() in ("y", "yes")
    except EOFError:
        return False


def make_review(noconfirm: bool):
    def review(build: aur.Build, folder: Path) -> bool:
        if noconfirm:
            return True
        others = sorted(f.name for f in folder.iterdir()
                        if f.is_file() and f.name not in ("PKGBUILD", ".SRCINFO") and not f.name.startswith("."))
        print(f"\n━━━ {build.base} from the AUR: its PKGBUILD ━━━", file=sys.stderr)
        print((folder / "PKGBUILD").read_text(errors="replace"), file=sys.stderr)
        if others:
            print(_("(Also in it: {files}; see {folder})").format(files=", ".join(others), folder=folder), file=sys.stderr)
        print(_("AUR packages are written by anyone. The PKGBUILD runs as you while it is built,\n"
                "and TulsiOS hasn't checked it."), file=sys.stderr)
        if not sys.stdin.isatty():
            say(_("Not built: confirm in a terminal, or pass --noconfirm."))
            return False
        return ask(_("Build and install {name}?").format(name=build.base))
    return review


def show_list(p: core.Paths, as_json: bool) -> int:
    rows = ops.listing(p)
    if as_json:
        print(json.dumps({"root": str(p.root), "packages": rows}, indent=2))
        return 0
    if not rows:
        print(_("Your home system is empty. Install something: tulsi home install NAME"))
        return 0
    for r in rows:
        where = {"aur": "AUR", "folder": _("your PKGBUILD"), "arch": "Arch",
                 "deb": _("a .deb file"), "rpm": _("an .rpm file")}.get(r["from"], r["from"])
        apps = r["exports"].get("desktop", [])
        cmds = r["exports"].get("bin", [])
        extra = []
        if apps:
            extra.append(ngettext("{count} app in the menu", "{count} apps in the menu", len(apps)).format(count=len(apps)))
        if cmds:
            extra.append(_("commands: {commands}").format(commands=" ".join(cmds[:6]) + (" …" if len(cmds) > 6 else "")))
        print(f"{r['name']:<28} {r['version']:<20} {where:<14} {'; '.join(extra)}")
    return 0


def notify(title: str, body: str) -> None:
    import shutil
    import subprocess
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Software Center", "-i", "software-update-available",
                        title, body], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def show_check(p: core.Paths, as_json: bool, notify_too: bool) -> int:
    found = ops.check(p)
    if as_json:
        print(json.dumps(found, indent=2))
        return 0
    n = len(found["repo"]) + len(found["aur"])
    if not n:
        print(_("Your home system is up to date.") if core.is_set_up(p) else _("Your home system is empty."))
        return 0
    names = found["repo"] + found["aur"]
    print(ngettext("{count} update for your home system: ", "{count} updates for your home system: ", n).format(count=n)
          + ", ".join(names[:12]) + (" …" if n > 12 else ""))
    print(_("Update it: tulsi home update (or the Software Center's My Home System page)"))
    if notify_too:
        notify(ngettext("Your home system has {count} update", "Your home system has {count} updates", n).format(count=n),
               _("Update it in the Software Center (My Home System), or with “tulsi home update”."))
    return 0


def parse_reviewed(value: str) -> dict[str, str]:
    out = {}
    for item in filter(None, value.split(",")):
        base, sep, commit = item.partition("@")
        if not sep or not base or not commit:
            raise core.HomeError(_("--reviewed takes BASE@COMMIT,…, not {item!r}").format(item=item))
        out[base] = commit
    return out


def show_search(p: core.Paths, term: str, as_json: bool = False) -> int:
    found = ops.search(p, term)
    if as_json:
        print(json.dumps(found, indent=2))
        return 0
    if not core.is_set_up(p):
        say(_("(Arch Linux's repositories are searched once your home system is set up; "
              "the AUR now.)"))
    for r in found["arch"][:25]:
        print(f"{r['name']:<28} {r['version']:<18} Arch ({r['repo']})  {r['description']}")
    for r in found["aur"]:
        print(f"{r['name']:<28} {r['version']:<18} "
              + _("AUR ({votes} votes)").format(votes=r["votes"]) + f"  {r['description']}")
    if not found["arch"] and not found["aur"]:
        print(_("Nothing found for {term!r}.").format(term=term))
        return 1
    return 0


def show_generations(p: core.Paths, as_json: bool = False) -> int:
    gens = core.generations(p)
    if as_json:
        kind = core.snapshot_kind(p) if core.is_set_up(p) else "none"
        print(json.dumps({"kind": kind, "generations": [
            {k: g[k] for k in ("n", "time", "before") if k in g} for g in gens]}, indent=2))
        return 0
    if not gens:
        if core.is_set_up(p):
            print(_("No earlier states are kept."))
        else:
            print(_("No earlier states are kept (the home system is empty)."))
        if core.is_set_up(p) and core.snapshot_kind(p) == "none":
            print(_("This disk can't keep them cheaply (they need btrfs or reflink copies)."))
        return 0
    for g in gens:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(g["time"]))
        print(f"{g['n']:>4}  {when}  " + _("before: {before}").format(before=g["before"]))
    print(_("Roll back: tulsi home rollback [N]"))
    return 0


def show_info(p: core.Paths) -> int:
    if not core.is_set_up(p):
        print(_("Your home system isn't set up yet. It is made the first time you install "
                "something: tulsi home install NAME"))
        return 0
    have = core.installed(p)
    print(_("Home system:  {root}").format(root=p.root))
    print(_("Packages:     {count} ({user_count} installed by you)").format(count=len(have), user_count=len(ops.listing(p))))
    print(_("Earlier states: {count} kept ({kind})").format(count=len(core.generations(p)), kind=core.snapshot_kind(p)))
    nvidia = core.load_state(p).get("nvidia")
    if nvidia:
        print(_("NVIDIA driver: {version} (matches TulsiOS's)").format(version=nvidia))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    p = core.Paths.of()
    if argv[:1] == ["run"]:
        rest = argv[1:]
        if rest[:1] == ["--"]:
            rest = rest[1:]
        if not rest:
            say(_("usage: tulsi home run PROGRAM [ARGS…]"))
            return 2
        try:
            core.exec_user(p, rest)
        except (core.HomeError, OSError) as e:
            say(f"tulsi home: {e}")
            return 127
    if argv[:1] == ["yay"]:
        try:
            rest = argv[1:]
            review = make_review("--noconfirm" in rest)
            return ops.run_yay(p, rest, say, review)
        except (core.HomeError, aur.ResolveError) as e:
            say(f"tulsi home: {e}")
            return 1
        except KeyboardInterrupt:
            return 130
        except (OSError, ValueError) as e:
            say(f"tulsi home: {e}")
            return 1
    if argv[:1] == ["shell"]:
        try:
            if not core.is_set_up(p) or core.agent_running():
                os.environ["PS1"] = r"[home system] \w \$ "
                core.exec_user(p, ["/usr/bin/bash", "--norc", "--noprofile", "-i"])
            before = ops._explicit_packages(p)
            yay_cache = p.cache / "yay"
            yay_cache.mkdir(parents=True, exist_ok=True)
            with sudo_bridge.SudoBridge(p) as bridge:
                assert bridge._dir is not None and bridge.shim is not None
                rcfile = bridge._dir / "bashrc"
                rcfile.write_text(
                    "\n".join([
                        r"PS1='[home system] \w \$ '",
                        "if [ -x /usr/bin/yay ]; then",
                        (
                            f"  yay() {{ /usr/bin/yay --sudo {shlex.quote(str(bridge.shim))} "
                            f"--sudoflags '' --builddir {shlex.quote(str(yay_cache))} \"$@\"; }}"
                        ),
                        "fi",
                        "",
                    ])
                )
                proc = core.run_user(
                    p, ["/usr/bin/bash", "--rcfile", str(rcfile), "-i"],
                    check=False, env={**ops.gnupg_env(p), **bridge.env},
                )
            if p.root.exists():
                core.normalise_modes(p.root)
                ops.reconcile_after_yay(p, before, say)
            return proc.returncode
        except (core.HomeError, OSError) as e:
            say(f"tulsi home: {e}")
            return 1
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return 0
    flags = {a.split("=", 1)[0] for a in argv if a.startswith("--")}
    values = {a.split("=", 1)[0]: a.split("=", 1)[1] for a in argv if a.startswith("--") and "=" in a}
    words = [a for a in argv if not a.startswith("--")]
    cmd, args = words[0], words[1:]
    as_json = "--json" in flags
    try:
        review = (ops.reviewed_check(parse_reviewed(values["--reviewed"])) if "--reviewed" in values
                  else make_review("--noconfirm" in flags))
        if cmd == "install" and args:
            print(ops.install(p, args, say, review))
        elif cmd == "find" and args:
            print(json.dumps({"found": aur.find(args)}, indent=2))
        elif cmd == "plan" and "--update" in flags and not args:
            print(json.dumps(ops.plan_update(p, say), indent=2))
        elif cmd == "plan" and args:
            print(json.dumps(ops.plan(p, args, say), indent=2))
        elif cmd == "check" and not args:
            return show_check(p, as_json, "--notify" in flags)
        elif cmd == "remove" and args:
            print(ops.remove(p, args, say))
        elif cmd in ("update", "upgrade") and not args:
            print(ops.update(p, say, review))
        elif cmd == "search" and args:
            return show_search(p, " ".join(args), as_json)
        elif cmd == "list":
            return show_list(p, as_json)
        elif cmd == "export" and len(args) == 1:
            ops.require_person()
            if args[0] not in core.installed(p):
                raise core.HomeError(_("{name} isn't installed in your home system").format(name=args[0]))
            ops._export(p, args, say)
            print(_("Exported {name}.").format(name=args[0]))
        elif cmd == "generations":
            return show_generations(p, as_json)
        elif cmd == "rollback" and len(args) <= 1:
            if args and not args[0].isdigit():
                raise core.HomeError(_("a generation is a number (see `tulsi home generations`)"))
            print(ops.rollback(p, int(args[0]) if args else None, say))
        elif cmd == "reset" and not args:
            if "--yes" not in flags and not ask(_("Delete your home system and everything installed in it?")):
                print(_("Nothing was deleted."))
                return 1
            print(ops.reset(p, say))
        elif cmd == "info":
            return show_info(p)
        else:
            print(__doc__.strip(), file=sys.stderr)
            return 2
    except (core.HomeError, aur.ResolveError) as e:
        say(f"tulsi home: {e}")
        return 1
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError) as e:  # the network, or an answer that isn't JSON
        say(f"tulsi home: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
