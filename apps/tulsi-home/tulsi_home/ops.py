"""What `tulsi home` does (ADR 0064): install, remove, update, roll back.

Every change is one transaction: the root is snapshotted first, and if anything
fails part-way it is put back as it was, so the home system is never half changed.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from tulsi_i18n import _

from . import aur, core, exports, foreign, sudo_bridge

KEYSERVER = os.environ.get("TULSI_HOME_KEYSERVER", "hkps://keyserver.ubuntu.com")

Say = Callable[[str], None]
# Shown a PKGBUILD from the AUR before it is built: True builds it.
Review = Callable[[aur.Build, Path], bool]


def require_person() -> None:
    if core.agent_running():
        raise core.HomeError(_(
            "only the person can change their home system. An agent can use what is "
            "installed there (`tulsi home run PROGRAM`, `tulsi home list`); ask the person "
            "to install it, or to package it the TulsiOS way."))


def ready(p: core.Paths, say: Say) -> None:
    require_person()
    core.bootstrap(p, say)


def package_name(filename: str) -> str:
    """`foo-bar-1.2-1-x86_64.pkg.tar.zst` → `foo-bar`."""
    return filename.rsplit("-", 3)[0]


def clone(base: str, dest: Path) -> None:
    core.remove_tree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    # The whole history (AUR repositories are small): a shallow clone needs git's
    # smart protocol, which mirrors and test servers may not have.
    r = subprocess.run([core.GIT, "clone", "--quiet", aur.clone_url(base), str(dest)])
    if r.returncode != 0 or not (dest / "PKGBUILD").is_file():
        raise core.HomeError(_("could not download {name}'s PKGBUILD from the AUR").format(name=base))


def srcinfo_text(p: core.Paths, folder: Path) -> str:
    """A PKGBUILD's metadata: the AUR's .SRCINFO, or makepkg's for a folder of one's own."""
    f = folder / ".SRCINFO"
    if f.is_file():
        return f.read_text(errors="replace")
    return core.run_user(p, ["makepkg", "--printsrcinfo"], cwd=str(folder), capture=True).stdout


def srcinfo(p: core.Paths, folder: Path) -> dict[str, dict]:
    records = aur.parse_srcinfo(srcinfo_text(p, folder))
    if not records:
        raise core.HomeError(_("{folder}/PKGBUILD names no packages").format(folder=folder))
    return records


def gnupg_env(p: core.Paths) -> dict:
    """makepkg checks signed sources against this keyring (the home system's own,
    not the person's ~/.gnupg)."""
    home = p.state_dir / "gnupg"
    home.mkdir(parents=True, exist_ok=True)
    home.chmod(0o700)
    return {"GNUPGHOME": str(home)}


def import_keys(p: core.Paths, folder: Path, say: Say) -> None:
    """Fetches the keys a PKGBUILD says sign its sources (validpgpkeys), as AUR
    helpers do: makepkg then checks the signatures with them."""
    keys = re.findall(r"^\s*validpgpkeys = (\S+)", srcinfo_text(p, folder), re.M)
    env = gnupg_env(p)
    missing = [k for k in dict.fromkeys(keys)
               if core.run_user(p, ["gpg", "--list-keys", k], check=False, capture=True, env=env).returncode]
    if missing:
        say(_("Getting the keys that sign its sources: {keys}").format(keys=", ".join(missing)))
        core.run_user(p, ["gpg", "--keyserver", KEYSERVER, "--recv-keys", *missing], env=env)


def _transaction(p: core.Paths, summary: str, say: Say, work: Callable[[], None]) -> int | None:
    core.mask_hooks(p.root)
    gen = core.snapshot(p, summary)
    try:
        work()
    except BaseException:
        if gen is not None:
            say(_("That didn't work: putting your home system back as it was…"))
            try:
                rollback(p, gen, say, keep_present=False)
            except core.HomeError as e:
                say(_("(Could not put it back: {error}. `tulsi home rollback {gen}` may.)").format(error=e, gen=gen))
        raise
    finally:
        if p.root.exists():
            core.normalise_modes(p.root)
    return gen


def _build_and_install(p: core.Paths, builds: list[aur.Build], say: Say) -> list[str]:
    """Builds each PKGBUILD as the person, installs what it made; returns the
    packages that were asked for."""
    state = core.load_state(p)
    asked: list[str] = []
    for b in builds:
        folder = Path(b.source) if b.source else p.builds / b.base
        import_keys(p, folder, say)
        say(_("Building {name}…").format(name=b.base))
        core.run_user(p, ["makepkg", "-f", "-c", "--nocheck", "--noconfirm"], cwd=str(folder),
                      env=gnupg_env(p))
        made = core.run_user(p, ["makepkg", "--packagelist"], cwd=str(folder), capture=True).stdout.split()
        files = [Path(f) for f in made if package_name(Path(f).name) in b.packages and Path(f).exists()]
        if not files:
            raise core.HomeError(_("building {name} made none of {packages}").format(
                name=b.base, packages=", ".join(b.packages)))
        p.pkgcache.mkdir(parents=True, exist_ok=True)
        inside = []
        for f in files:
            shutil.copy2(f, p.pkgcache / f.name)
            inside.append(f"/var/cache/pacman/pkg/{f.name}")
        core.run_admin(p, ["pacman", "-U", "--noconfirm", *inside])
        deps = [n for n in b.packages if n not in b.explicit]
        if deps:
            core.run_admin(p, ["pacman", "-D", "--asdeps", *deps], quiet=True)
        made_from = foreign.marker(b.source)
        for name in b.packages:
            entry = {"base": b.base, "version": b.version}
            if made_from:  # a .deb or .rpm: its folder was only for building
                entry.update(kind=made_from["kind"], file=made_from["file"])
            elif b.source:
                entry["folder"] = b.source
            state["aur"][name] = entry
        if made_from:
            core.remove_tree(folder)
        asked += b.explicit
    core.save_state(p, state)
    return asked


def _export(p: core.Paths, names: list[str], say: Say) -> None:
    state = core.load_state(p)
    for name in names:
        exports.unexport(p, state["exports"].get(name, {}))
        record = exports.export(p, name, core.files_of(p, name))
        if record["skipped"]:
            say(_("{name}: TulsiOS already has {skipped}, so that stays the "
                  "one used; this one runs with `tulsi home run {first}`.").format(
                name=name, skipped=", ".join(record["skipped"]), first=record["skipped"][0]))
        record.pop("skipped")
        state["exports"][name] = record
    core.save_state(p, state)


def is_package_file(target: str) -> bool:
    """A downloaded .deb or .rpm (by its contents), as a target of install."""
    path = Path(target).expanduser()
    return path.is_file() and foreign.kind_of(path) != ""


def display_name(target: str) -> str:
    if is_package_file(target):
        try:
            return foreign.arch_name(foreign.meta_of(Path(target).expanduser()))
        except core.HomeError:
            pass
    return target


def plan_install(p: core.Paths, targets: list[str], say: Say) -> tuple[list[str], aur.Plan]:
    """Which targets come from Arch's repositories, and what to build for the rest
    (folders with a PKGBUILD, and .deb or .rpm files, made into one)."""
    files = [t for t in targets if is_package_file(t)]
    folders = {t: Path(t).expanduser().resolve() for t in targets if t not in files
               and ("/" in t or t.startswith("~") or (Path(t) / "PKGBUILD").is_file())}
    for t, folder in folders.items():
        if not (folder / "PKGBUILD").is_file():
            raise core.HomeError(_("{target} is not a folder with a PKGBUILD in it, or a .deb or .rpm file").format(target=t))
    names = [t for t in targets if t not in folders and t not in files]
    say(_("Looking for {names}…").format(names=", ".join(names or [Path(t).name for t in [*files, *folders]])))
    core.run_admin(p, ["pacman", "-Sy"], quiet=True)
    for t in files:
        folders[t] = foreign.prepare(p, Path(t).expanduser(), say)
    repo = [n for n in names if core.in_repos(p, n)]
    from_aur = [n for n in names if n not in repo]
    roots: list[dict] = []
    if from_aur:
        found = aur.info(from_aur)
        missing = [n for n in from_aur if n not in found]
        if missing:
            raise core.HomeError(_("not in Arch Linux's repositories or the AUR: {names}. Try `tulsi home search NAME`.")
                                 .format(names=", ".join(missing)))
        roots += [found[n] for n in from_aur]
    sources = {}
    for folder in folders.values():
        for r in srcinfo(p, folder).values():
            roots.append(r)
            sources[r["PackageBase"]] = str(folder)
    plan = aur.Plan()
    if roots:
        plan = aur.resolve(roots, unsatisfied=lambda s: core.unsatisfied(p, s),
                           in_repos=lambda s: core.in_repos(p, s),
                           aur_info=aur.info, aur_providers=aur.providers, sources=sources)
    return repo, plan


def head_commit(folder: Path) -> str:
    r = subprocess.run([core.GIT, "-C", str(folder), "rev-parse", "HEAD"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def plan(p: core.Paths, targets: list[str], say: Say) -> dict:
    """What `install` would do, for a window to show first: the packages from
    Arch's repositories, and each PKGBUILD to build, with its text and its AUR
    commit (`install --reviewed BASE@COMMIT` then builds exactly that)."""
    ready(p, say)
    repo, plan_ = plan_install(p, targets, say)
    return _plan_json(p, plan_, targets=targets, repo=repo)


def plan_update(p: core.Paths, say: Say) -> dict:
    """What `update` would rebuild from the AUR (Arch's own packages are signed and
    need no look), in plan()'s shape."""
    ready(p, say)
    say(_("Looking for updates in the AUR…"))
    newer = aur_updates(p)
    plan_ = aur.Plan()
    if newer:
        plan_ = aur.resolve(newer, unsatisfied=lambda s: core.unsatisfied(p, s),
                            in_repos=lambda s: core.in_repos(p, s),
                            aur_info=aur.info, aur_providers=aur.providers)
    return _plan_json(p, plan_, update=True)


def _plan_json(p: core.Paths, plan_: aur.Plan, targets: list[str] = (), repo: list[str] = (),
               update: bool = False) -> dict:
    builds = []
    for b in plan_.builds:
        folder = Path(b.source) if b.source else p.builds / b.base
        if b.source is None:
            clone(b.base, folder)
        others = sorted(f.name for f in folder.iterdir()
                        if f.is_file() and f.name not in ("PKGBUILD", ".SRCINFO") and not f.name.startswith("."))
        made_from = foreign.marker(b.source)
        builds.append({"base": b.base, "version": b.version, "packages": b.packages,
                       "explicit": b.explicit,
                       "from": made_from.get("kind") or ("folder" if b.source else "aur"),
                       "folder": str(folder), "commit": "" if b.source else head_commit(folder),
                       "pkgbuild": (folder / "PKGBUILD").read_text(errors="replace"), "files": others,
                       "file": made_from.get("file", ""), "missing": made_from.get("missing", [])})
    tools = [t for t in core.BUILD_TOOLS if core.unsatisfied(p, t)] if builds else []
    return {"targets": list(targets), "repo": list(repo), "dependencies": plan_.repo,
            "buildTools": tools, "builds": builds, "update": update}


def reviewed_check(reviewed: dict[str, str]) -> Review:
    """For `install --reviewed`: build only the PKGBUILDs looked at, as they were."""
    def review(build: aur.Build, folder: Path) -> bool:
        want = reviewed.get(build.base)
        if not want:
            raise core.HomeError(_("{name}'s PKGBUILD wasn't reviewed; nothing was installed").format(name=build.base))
        if head_commit(folder) != want:
            raise core.HomeError(_("{name}'s PKGBUILD changed in the AUR since you looked at "
                                   "it; nothing was installed. Look at it again.").format(name=build.base))
        return True
    return review


def check(p: core.Paths) -> dict:
    """Updates waiting, without installing them: Arch's (with a sync database of its
    own, so the home system's stays as it is) and the AUR's."""
    if not core.is_set_up(p):
        return {"repo": [], "aur": []}
    db = p.cache / "checkdb"
    (db / "sync").mkdir(parents=True, exist_ok=True)
    local = db / "local"
    if not local.is_symlink():
        local.unlink(missing_ok=True)
        local.symlink_to("/var/lib/pacman/local")  # inside the namespace
    binds = [(str(db), "/var/lib/tulsi-home-check")]
    args = ["--dbpath", "/var/lib/tulsi-home-check", "--logfile", "/dev/null"]
    core.run_admin(p, ["pacman", "-Sy", *args], check=False, quiet=True, binds=binds)
    r = core.run_admin(p, ["pacman", "-Qu", *args], check=False, capture=True, binds=binds)
    repo = [l.split()[0] for l in r.stdout.splitlines()
            if l.strip() and "[ignored]" not in l]
    try:
        newer = [u["Name"] for u in aur_updates(p)]
    except (OSError, aur.ResolveError):
        newer = []
    return {"repo": repo, "aur": newer}


def install(p: core.Paths, targets: list[str], say: Say, review: Review) -> str:
    ready(p, say)
    repo, plan = plan_install(p, targets, say)
    for b in plan.builds:
        if b.source is None:
            clone(b.base, p.builds / b.base)
            if not review(b, p.builds / b.base):
                return "Nothing was installed."
    tools = [t for t in core.BUILD_TOOLS if core.unsatisfied(p, t)] if plan.builds else []

    def work() -> None:
        core.run_admin(p, ["pacman", "-Su", "--noconfirm", "--needed", *repo])
        if plan.repo or tools:  # build tools too: they aren't what the person asked for
            core.run_admin(p, ["pacman", "-S", "--noconfirm", "--needed", "--asdeps", *plan.repo, *tools])
        asked = repo + _build_and_install(p, plan.builds, say)
        _export(p, asked, say)
        core.ensure_nvidia(p, say)

    _transaction(p, "install " + " ".join(targets), say, work)
    return f"Installed in your home system: {', '.join(display_name(t) for t in targets)}."


def remove(p: core.Paths, names: list[str], say: Say) -> str:
    require_person()
    if not core.is_set_up(p):
        raise core.HomeError(_("your home system is empty"))
    have = core.installed(p)
    missing = [n for n in names if n not in have]
    if missing:
        raise core.HomeError(_("not installed in your home system: {names}").format(names=", ".join(missing)))

    def work() -> None:
        state = core.load_state(p)
        for n in names:
            exports.unexport(p, state["exports"].pop(n, {}))
        core.run_admin(p, ["pacman", "-Rns", "--noconfirm", *names])
        gone = set(state["aur"]) - set(core.installed(p))
        for n in gone:
            state["aur"].pop(n, None)
        core.save_state(p, state)

    _transaction(p, "remove " + " ".join(names), say, work)
    return f"Removed from your home system: {', '.join(names)}."


def aur_updates(p: core.Paths) -> list[dict]:
    """AUR packages with a newer version in the AUR (packages from folders aren't)."""
    state = core.load_state(p)
    have = core.installed(p)
    names = [n for n, e in state["aur"].items()
             if n in have and not e.get("folder") and not e.get("kind")]
    if not names:
        return []
    found = aur.info(names)
    return [found[n] for n in names if n in found and core.vercmp(found[n]["Version"], have[n]) > 0]


def update(p: core.Paths, say: Say, review: Review) -> str:
    ready(p, say)
    newer = aur_updates(p)
    plan = aur.Plan()
    if newer:
        plan = aur.resolve(newer, unsatisfied=lambda s: core.unsatisfied(p, s),
                           in_repos=lambda s: core.in_repos(p, s),
                           aur_info=aur.info, aur_providers=aur.providers)
        for b in plan.builds:
            clone(b.base, p.builds / b.base)
            if not review(b, p.builds / b.base):
                return "Nothing was updated."

    def work() -> None:
        core.run_admin(p, ["pacman", "-Syu", "--noconfirm"])
        if plan.repo:
            core.run_admin(p, ["pacman", "-S", "--noconfirm", "--needed", "--asdeps", *plan.repo])
        _build_and_install(p, plan.builds, say)
        _export(p, list(core.load_state(p)["exports"]), say)
        core.ensure_nvidia(p, say)

    _transaction(p, "update", say, work)
    return "Your home system is up to date."


def rollback(p: core.Paths, n: int | None, say: Say, keep_present: bool = True) -> str:
    require_person()
    before = core.load_state(p)["exports"]
    target = core.rollback(p, n, keep_present=keep_present)
    for record in before.values():
        exports.unexport(p, record)
    state = core.load_state(p)
    state["exports"] = {}
    core.save_state(p, state)
    have = core.installed(p)
    _export(p, [name for name in target.get("exports", {}) if name in have], say)
    return f"Your home system is back as it was before: {target['before']}."


def reset(p: core.Paths, say: Say) -> str:
    require_person()
    state = core.load_state(p)
    for record in state["exports"].values():
        exports.unexport(p, record)
    for path in (p.root, p.root.with_name("system.new"), p.root.with_name("system.old"),
                 p.state_dir, p.cache):
        core.remove_tree(path)
    return "Your home system is gone; TulsiOS itself is unchanged."


def listing(p: core.Paths) -> list[dict]:
    if not core.is_set_up(p):
        return []
    state = core.load_state(p)
    foreign_pkgs = {l for l in core.pacman_query(p, "-Qmq") if l}
    base = set(state.get("base", []))
    rows = []
    for line in core.pacman_query(p, "-Qe"):
        if " " not in line:
            continue
        name, version = line.split(" ", 1)
        if name in base:
            continue
        entry = state["aur"].get(name, {})
        rows.append({"name": name, "version": version,
                     "from": (entry.get("kind") or ("folder" if entry.get("folder") else None)
                              or ("aur" if name in foreign_pkgs else "arch")),
                     "exports": state["exports"].get(name, {})})
    return rows


def search(p: core.Paths, term: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {"arch": [], "aur": []}
    if core.is_set_up(p):
        r = core.run_admin(p, ["pacman", "-Ss", term], check=False, capture=True)
        lines = r.stdout.splitlines()
        for head, desc in zip(lines[::2], lines[1::2]):
            repo_name, _, rest = head.partition("/")
            name, _, version = rest.partition(" ")
            out["arch"].append({"name": name, "version": version.split(" ")[0], "from": "arch",
                                "repo": repo_name, "description": desc.strip(),
                                "installed": "[installed" in version})
    else:
        try:
            rec = aur.arch_info(term)
            if rec:
                out["arch"].append(rec)
        except (OSError, ValueError):
            pass
    try:
        out["aur"] = [aur.aur_record(r) for r in aur.search(term)[:25]]
    except (OSError, ValueError, aur.ResolveError):
        pass
    return out


YAY_PACKAGE = os.environ.get("TULSI_HOME_YAY_PACKAGE", "yay-bin")


def is_readonly_yay(args: list[str]) -> bool:
    """True when `yay` args only query/inspect and cannot mutate ~/.local/system."""
    if not args:
        return False
    if any(a in ("-h", "--help", "-V", "--version") for a in args):
        return True
    opts = []
    for a in args:
        if a == "--":
            break
        if a.startswith("-"):
            opts.append(a)
    if not opts:
        # Bare `yay TERM` launches yay's interactive search-and-install prompt.
        return False
    short = [o[1:] for o in opts if not o.startswith("--") and len(o) > 1]
    longs = {o.split("=", 1)[0] for o in opts if o.startswith("--")}
    if any(f[0] in ("R", "U", "D") for f in short) or longs & {"--remove", "--upgrade", "--database"}:
        return False
    if any(f[0] in ("Q", "T", "G", "P") for f in short) or longs & {"--query", "--deptest", "--getpkgbuild", "--show", "--stats"}:
        return True
    if any(f[0] == "F" for f in short) or "--files" in longs:
        return not (any("y" in f for f in short) or "--refresh" in longs)
    if any(f[0] == "S" for f in short) or "--sync" in longs:
        sync_chars = "".join(f[1:] for f in short if f[0] == "S")
        has_mut = ("y" in sync_chars or "u" in sync_chars
                   or bool(longs & {"--refresh", "--sysupgrade"}))
        has_query = (any(c in sync_chars for c in "silg")
                     or bool(longs & {"--search", "--info", "--list", "--groups"}))
        return has_query and not has_mut
    return False


def _explicit_packages(p: core.Paths) -> set[str]:
    if not core.is_set_up(p):
        return set()
    return {l for l in core.pacman_query(p, "-Qeq") if l}


def ensure_yay(p: core.Paths, say: Say, review: Review) -> None:
    """Ensure ~/.local/system and `yay` are installed."""
    ready(p, say)
    if (p.root / "usr" / "bin" / "yay").exists():
        return
    say(_("Setting up yay ({pkg}) in your home system…").format(pkg=YAY_PACKAGE))
    install(p, [YAY_PACKAGE], say, review)
    if not (p.root / "usr" / "bin" / "yay").exists():
        raise core.HomeError(_("yay was not installed; cancel or check the output above"))


def reconcile_after_yay(p: core.Paths, before_explicit: set[str], say: Say) -> None:
    """Sync state.json and .desktop/bin exports with packages changed by `yay`."""
    if not core.is_set_up(p):
        return
    have = core.installed(p)
    foreign_pkgs = {l for l in core.pacman_query(p, "-Qmq") if l}
    after_explicit = _explicit_packages(p)
    state = core.load_state(p)
    base = set(state.get("base", []))
    for name in list(state["exports"]):
        if name not in have:
            exports.unexport(p, state["exports"].pop(name))
    for name in list(state["aur"]):
        if name not in have:
            state["aur"].pop(name, None)
    for name in sorted(foreign_pkgs):
        if name not in state["aur"]:
            state["aur"][name] = {"base": name, "version": have.get(name, "")}
    core.save_state(p, state)
    newly_explicit = sorted((after_explicit - before_explicit) - base)
    if newly_explicit:
        _export(p, newly_explicit, say)


def run_yay(p: core.Paths, args: list[str], say: Say, review: Review) -> int:
    """Run `yay` in user mode with a host-mediated --sudo bridge to admin pacman."""
    ensure_yay(p, say, review)
    mutating = not is_readonly_yay(args)
    before_explicit = _explicit_packages(p)
    if mutating:
        core.mask_hooks(p.root)
        summary = "yay " + " ".join(args[:4]) if args else "yay"
        core.snapshot(p, summary.strip())
    yay_cache = p.cache / "yay"
    yay_cache.mkdir(parents=True, exist_ok=True)
    try:
        with sudo_bridge.SudoBridge(p) as bridge:
            cmd = [
                "yay",
                "--sudo", str(bridge.shim),
                "--sudoflags", "",
                "--builddir", str(yay_cache),
                *args,
            ]
            proc = core.run_user(p, cmd, check=False, env={**gnupg_env(p), **bridge.env})
            return proc.returncode
    finally:
        if mutating and p.root.exists():
            core.normalise_modes(p.root)
            reconcile_after_yay(p, before_explicit, say)
