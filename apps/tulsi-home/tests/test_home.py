"""The home system (ADR 0064) without Arch Linux: pure parts, and the file work."""

import os
import stat
import subprocess
from pathlib import Path

import pytest

from tulsi_home import aur, core, exports, ops


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    for var in ("XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "STARAH_AGENT"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setattr(core, "SELF", "/run/current-system/sw/bin/tulsi-home")
    return core.Paths.of(str(h))


def fake_root(p: core.Paths) -> None:
    for d in ("usr/bin", "etc/pacman.d", "opt", "var/lib/pacman"):
        (p.root / d).mkdir(parents=True, exist_ok=True)
    (p.root / "usr/bin/pacman").write_text("")


# ---------------------------------------------------------------- versions

@pytest.mark.parametrize("a,b,want", [
    ("1.0", "1.0", 0),
    ("1.0", "1.0.1", -1),
    ("1.0a", "1.0", -1),
    ("1.0", "1.0a", 1),
    ("1.10", "1.9", 1),
    ("1.0-1", "1.0-2", -1),
    ("1.0", "1.0-5", 0),
    ("2:1.0-1", "1:9.0-1", 1),
    ("1:1.0", "1.5", 1),
    ("r123.abc1", "r124.abc1", -1),
    ("1.0.0", "1.0_0", 0),
    ("1.0..0", "1.0.0", 1),
    ("001", "1", 0),
])
def test_vercmp(a, b, want):
    assert core.vercmp(a, b) == want
    assert core.vercmp(b, a) == -want


# ---------------------------------------------------------------- setup

PACMAN_CONF = """\
[options]
HoldPkg     = pacman glibc
Architecture = auto
#IgnorePkg   =
CheckSpace
#DisableSandboxFilesystem
#DisableSandboxSyscalls
DownloadUser = alpm

[core]
Include = /etc/pacman.d/mirrorlist
"""


def test_configure_pacman():
    out = core.configure_pacman(PACMAN_CONF)
    assert "\nCheckSpace" not in out and "#CheckSpace" in out
    assert "\nDownloadUser" not in out and "#DownloadUser = alpm" in out
    assert "\nDisableSandboxFilesystem\n" in out and "\nDisableSandboxSyscalls\n" in out
    assert "[core]\nInclude = /etc/pacman.d/mirrorlist" in out
    # an older pacman.conf without the sandbox lines gets them
    old = core.configure_pacman("[options]\nCheckSpace\n[core]\n")
    assert old.startswith("[options]\nDisableSandboxFilesystem\nDisableSandboxSyscalls\n")


def test_ignore_package():
    out = core.ignore_package(PACMAN_CONF, "nvidia-utils")
    assert "IgnorePkg = nvidia-utils\n" in out and "#IgnorePkg" not in out
    again = core.ignore_package(out, "nvidia-utils")
    assert again.count("nvidia-utils") == 1
    assert "IgnorePkg = foo bar" in core.ignore_package("[options]\nIgnorePkg = foo\n", "bar")
    assert core.ignore_package("[options]\n", "x").startswith("[options]\nIgnorePkg = x")


def test_host_locales():
    env = {"LANG": "sv_SE.UTF-8", "LC_TIME": "en_GB.utf8", "LC_ALL": "C.UTF-8", "LC_CTYPE": "",
           "PATH": "/bin"}
    assert core.host_locales(env) == ["sv_SE.UTF-8", "en_GB.UTF-8"]


def test_configure_root(home, monkeypatch):
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    monkeypatch.setattr(core, "MIRROR", "https://mirror.example/$repo/os/$arch")
    fake_root(home)
    (home.root / "etc/pacman.conf").write_text(PACMAN_CONF)
    (home.root / "etc/locale.gen").write_text("#en_US.UTF-8 UTF-8\n")
    core.configure_root(home.root)
    assert "Server = https://mirror.example/$repo/os/$arch" in (home.root / "etc/pacman.d/mirrorlist").read_text()
    for name in core.HOST_ETC:
        assert (home.root / "etc" / name).exists()
    assert (home.root / "etc/locale.gen").read_text().endswith("de_DE.UTF-8 UTF-8\n")
    assert (home.root / "var/cache/pacman/pkg").is_dir()


def test_bootstrap_checks_the_pin(home, tmp_path, monkeypatch):
    f = tmp_path / "bootstrap.tar.zst"
    f.write_bytes(b"not arch")
    monkeypatch.setattr(core, "BOOTSTRAP_FILE", str(f))
    monkeypatch.setattr(core, "BOOTSTRAP_SHA256", "0" * 64)
    with pytest.raises(core.HomeError, match="doesn't match"):
        core.bootstrap_tarball(home)
    monkeypatch.setattr(core, "BOOTSTRAP_SHA256", core.sha256_of(f))
    assert core.bootstrap_tarball(home) == f


def test_normalise_modes(tmp_path):
    top = tmp_path / "r"
    (top / "a" / "b").mkdir(parents=True)
    (top / "a" / "b" / "secret").write_text("x")
    (top / "a" / "b" / "secret").chmod(0)
    (top / "a" / "b").chmod(0)
    (top / "a").chmod(0o500)
    core.normalise_modes(top)
    assert stat.S_IMODE((top / "a").stat().st_mode) & 0o700 == 0o700
    assert stat.S_IMODE((top / "a" / "b").stat().st_mode) == 0o700
    assert (top / "a" / "b" / "secret").read_text() == "x"


# ---------------------------------------------------------------- namespaces

def test_admin_argv(home, monkeypatch):
    monkeypatch.setattr(core, "BWRAP", "/bin/bwrap")
    monkeypatch.setattr(core, "MIRROR", "https://mirror.example/$repo/os/$arch")
    a = core.admin_argv(home, ["pacman", "-Syu"])
    assert a[0] == "/bin/bwrap"
    assert a[a.index("--uid") + 1] == "0"
    i = a.index(str(home.root))
    assert a[i - 1] == "--bind" and a[i + 1] == "/"
    assert a[a.index(str(home.pkgcache)) + 1] == "/var/cache/pacman/pkg"
    assert "--clearenv" in a
    assert a[-3:] == ["--", "pacman", "-Syu"]
    monkeypatch.setattr(core, "MIRROR", "file:///srv/mirror/$repo/os/$arch")
    a = core.admin_argv(home, ["true"])
    i = a.index("/srv/mirror")
    assert a[i - 1] == "--ro-bind" and a[i + 1] == "/srv/mirror"


def test_user_argv_and_env(home, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    a = core.user_argv(home, ["figlet", "hi"], cwd="/etc")
    pairs = {(a[i], a[i + 1], a[i + 2]) for i in range(len(a) - 2)}
    assert ("--ro-bind", str(home.root / "usr"), "/usr") in pairs
    assert ("--ro-bind", str(home.root / "etc"), "/etc") in pairs
    assert ("--bind", str(home.root / "var"), "/var") in pairs
    assert ("--ro-bind", "/nix", "/nix") in pairs
    assert ("--ro-bind-try", "/etc/passwd", "/etc/passwd") in pairs
    assert "--uid" not in a
    # /etc is the root's, so a program started there starts at home instead
    assert a[a.index("--chdir") + 1] == str(home.home)
    assert a[-3:] == ["--", "figlet", "hi"]
    env = core.user_env(home, {"PATH": f"{home.bin}:/run/current-system/sw/bin", "LD_LIBRARY_PATH": "/x",
                               "GIO_EXTRA_MODULES": "/nix/store/x", "XDG_DATA_DIRS": "/run/current-system/sw/share",
                               "HOME": str(home.home)})
    assert env["PATH"] == "/usr/local/sbin:/usr/local/bin:/usr/bin:/run/current-system/sw/bin"
    assert "LD_LIBRARY_PATH" not in env and "GIO_EXTRA_MODULES" not in env
    assert env["XDG_DATA_DIRS"] == "/usr/local/share:/usr/share:/run/current-system/sw/share"
    assert env["TULSI_HOME_SYSTEM"] == str(home.root)


# ---------------------------------------------------------------- the AUR

SRCINFO = """\
pkgbase = hello-split
\tpkgdesc = test
\tpkgver = 1.2
\tpkgrel = 3
\tepoch = 1
\tarch = x86_64
\tmakedepends = cmake
\tdepends = glibc
\tdepends_x86_64 = lib32-nothing-really
\tdepends_aarch64 = arm-only

pkgname = hello-split
\tdepends = gtk3

pkgname = hello-split-docs
"""


def test_parse_srcinfo():
    recs = aur.parse_srcinfo(SRCINFO)
    assert list(recs) == ["hello-split", "hello-split-docs"]
    a, b = recs["hello-split"], recs["hello-split-docs"]
    assert a["Version"] == "1:1.2-3" and a["PackageBase"] == "hello-split"
    assert a["Depends"] == ["gtk3"]
    assert b["Depends"] == ["glibc", "lib32-nothing-really"]
    assert a["MakeDepends"] == ["cmake"]


def rec(name, depends=(), makedepends=(), base=None, provides=(), version="1-1"):
    return {"Name": name, "PackageBase": base or name, "Version": version,
            "Depends": list(depends), "MakeDepends": list(makedepends), "Provides": list(provides)}


AUR_DB = {
    "app": rec("app", ["libfoo>=2", "gtk3", "glibc", "helper"], ["fancy-builder"]),
    "libfoo": rec("libfoo", ["glibc"], base="foo"),
    "libfoo-docs": rec("libfoo-docs", base="foo"),
    "helper": rec("helper", ["libfoo"]),
    "fancy-builder-git": rec("fancy-builder-git", provides=["fancy-builder=9"]),
}


def resolve(targets, installed=("glibc",), repos=("gtk3",)):
    return aur.resolve(
        [AUR_DB[t] for t in targets],
        unsatisfied=lambda spec: aur.dep_name(spec) not in installed,
        in_repos=lambda spec: aur.dep_name(spec) in repos,
        aur_info=lambda names: {n: AUR_DB[n] for n in names if n in AUR_DB},
        aur_providers=lambda dep: [r for r in AUR_DB.values()
                                   if dep in (aur.dep_name(x) for x in r["Provides"])])


def test_resolve_orders_dependencies_first():
    plan = resolve(["app"])
    assert plan.repo == ["gtk3"]
    assert [(b.base, b.packages, b.explicit) for b in plan.builds] == [
        ("foo", ["libfoo"], []),
        ("helper", ["helper"], []),
        ("fancy-builder-git", ["fancy-builder-git"], []),
        ("app", ["app"], ["app"]),
    ]


def test_resolve_errors():
    AUR_DB["loop-a"] = rec("loop-a", ["loop-b"])
    AUR_DB["loop-b"] = rec("loop-b", ["loop-a"])
    AUR_DB["broken"] = rec("broken", ["no-such-thing"])
    try:
        with pytest.raises(aur.ResolveError, match="need each other"):
            resolve(["loop-a"])
        with pytest.raises(aur.ResolveError, match="no-such-thing"):
            resolve(["broken"])
    finally:
        for k in ("loop-a", "loop-b", "broken"):
            AUR_DB.pop(k)


def test_resolve_skips_installed_and_local_sources():
    plan = aur.resolve([rec("mine", ["glibc"], base="mine")],
                       unsatisfied=lambda s: False, in_repos=lambda s: False,
                       aur_info=lambda n: {}, sources={"mine": "/home/a/mine"})
    assert plan.repo == [] and plan.builds[0].source == "/home/a/mine"


def test_package_name():
    assert ops.package_name("foo-bar-1.2-1-x86_64.pkg.tar.zst") == "foo-bar"
    assert ops.package_name("fakeroot-2:1.37.2-1-x86_64.pkg.tar.zst") == "fakeroot"


# ---------------------------------------------------------------- exports

DESKTOP = """\
[Desktop Entry]
Type=Application
Name=Hello
Exec=hello %U
TryExec=hello
Icon=hello
DBusActivatable=true

[Desktop Action new]
Name=New
Exec=hello --new
"""


def test_rewrite_desktop(home):
    fake_root(home)
    icons = home.root / "usr/share/icons/hicolor"
    (icons / "48x48/apps").mkdir(parents=True)
    (icons / "256x256/apps").mkdir(parents=True)
    (icons / "48x48/apps/hello.png").write_text("")
    (icons / "256x256/apps/hello.png").write_text("")
    out = exports.rewrite_desktop(DESKTOP, "hello", home.root)
    assert "Exec=/run/current-system/sw/bin/tulsi-home run -- hello %U" in out
    assert "Exec=/run/current-system/sw/bin/tulsi-home run -- hello --new" in out
    assert "TryExec" not in out and "DBusActivatable" not in out
    assert f"Icon={icons}/256x256/apps/hello.png" in out
    assert "[Desktop Entry]\nX-TulsiHome-Package=hello\n" in out
    (icons / "scalable/apps").mkdir(parents=True)
    (icons / "scalable/apps/hello.svg").write_text("")
    assert exports.find_icon(home.root, "hello").endswith("scalable/apps/hello.svg")
    assert exports.find_icon(home.root, "missing") is None


def test_export_and_unexport(home, monkeypatch):
    fake_root(home)
    (home.root / "usr/share/applications").mkdir(parents=True)
    (home.root / "usr/share/applications/hello.desktop").write_text(DESKTOP)
    monkeypatch.setenv("PATH", "/run/current-system/sw/bin:" + os.environ.get("PATH", ""))
    files = ["/usr/", "/usr/bin/", "/usr/bin/hello-tulsi-home-test", "/usr/bin/sh",
             "/usr/share/applications/hello.desktop"]
    rec_ = exports.export(home, "hello", files)
    assert rec_ == {"desktop": ["tulsi-home-hello.desktop"], "bin": ["hello-tulsi-home-test"], "skipped": ["sh"]}
    script = (home.bin / "hello-tulsi-home-test").read_text()
    assert 'run -- /usr/bin/hello-tulsi-home-test "$@"' in script
    assert os.access(home.bin / "hello-tulsi-home-test", os.X_OK)
    # a command of the person's own in ~/.local/bin is left alone
    (home.bin / "mine").write_text("#!/bin/sh\necho mine\n")
    assert exports.export(home, "other", ["/usr/bin/mine"])["skipped"] == ["mine"]
    exports.unexport(home, rec_)
    assert not (home.applications / "tulsi-home-hello.desktop").exists()
    assert not (home.bin / "hello-tulsi-home-test").exists()
    assert (home.bin / "mine").exists()


# ---------------------------------------------------------------- generations

def test_generations_and_rollback(home):
    fake_root(home)
    marker = home.root / "usr/bin/figlet"
    assert core.snapshot(home, "install figlet", kind="copy") == 1
    marker.write_text("figlet")
    assert core.snapshot(home, "install cowsay", kind="copy") == 2
    (home.root / "usr/bin/cowsay").write_text("cowsay")
    target = core.rollback(home, 2, kind="copy")
    assert target["before"] == "install cowsay"
    assert marker.exists() and not (home.root / "usr/bin/cowsay").exists()
    gens = core.generations(home)
    assert [g["before"] for g in gens] == ["install figlet", "install cowsay", "roll back to generation 2"]
    # and the rollback itself can be undone
    core.rollback(home, 3, kind="copy", keep_present=False)
    assert (home.root / "usr/bin/cowsay").exists()
    core.prune(home, keep=1)
    assert [g["n"] for g in core.generations(home)] == [3]
    assert not (home.generations / "1").exists()


def test_failed_change_is_put_back(home, monkeypatch):
    fake_root(home)
    monkeypatch.setattr(core, "snapshot_kind", lambda p: "copy")
    monkeypatch.setattr(core, "installed", lambda p: {})

    def work():
        (home.root / "usr/bin/half").write_text("")
        raise core.HomeError("makepkg failed")

    with pytest.raises(core.HomeError):
        ops._transaction(home, "install half", lambda s: None, work)
    assert not (home.root / "usr/bin/half").exists()
    assert (home.root / "usr/bin/pacman").exists()


def test_find_asks_arch_then_the_aur(monkeypatch):
    web = {"figlet": [{"pkgname": "figlet", "pkgver": "2.2.5", "pkgrel": "6", "epoch": 0,
                       "repo": "extra", "pkgdesc": "Big letters"}],
           "fakeroot": [{"pkgname": "fakeroot", "pkgver": "1.37.2", "pkgrel": "1", "epoch": 2,
                         "repo": "core", "pkgdesc": "Fake root"}],
           "testing-only": [{"pkgname": "testing-only", "pkgver": "1", "pkgrel": "1", "epoch": 0,
                             "repo": "core-testing", "pkgdesc": ""}]}
    monkeypatch.setattr(aur, "_get_json", lambda url: {"results": web.get(url.rsplit("=", 1)[1], [])})
    monkeypatch.setattr(aur, "info", lambda names: {n: {"Name": n, "Version": "7.1.0-2", "NumVotes": 44,
                                                        "Description": "Info"} for n in names if n == "neofetch"})
    found = aur.find(["figlet", "fakeroot", "neofetch", "testing-only", "nothing", "figlet"])
    assert [(f["name"], f["from"], f["version"]) for f in found] == [
        ("figlet", "arch", "2.2.5-6"), ("fakeroot", "arch", "2:1.37.2-1"), ("neofetch", "aur", "7.1.0-2")]
    assert found[2]["votes"] == 44


def test_install_builds_only_what_was_reviewed(tmp_path):
    from tulsi_home import cli

    repo = tmp_path / "foo"
    repo.mkdir()
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
    git("init", "-q")
    (repo / "PKGBUILD").write_text("pkgname=foo\n")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "x", "--allow-empty")
    git("add", "PKGBUILD")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "y")
    head = ops.head_commit(repo)
    assert len(head) == 40
    build = aur.Build("foo", None)
    assert ops.reviewed_check({"foo": head})(build, repo)
    with pytest.raises(core.HomeError, match="changed in the AUR since you looked"):
        ops.reviewed_check({"foo": "0" * 40})(build, repo)
    with pytest.raises(core.HomeError, match="wasn't reviewed"):
        ops.reviewed_check({})(build, repo)
    assert cli.parse_reviewed("foo@abc,bar-git@def") == {"foo": "abc", "bar-git": "def"}
    with pytest.raises(core.HomeError):
        cli.parse_reviewed("foo")


def test_admin_binds(home):
    a = core.admin_argv(home, ["pacman", "-Qu"], binds=[("/x/checkdb", "/var/lib/tulsi-home-check")])
    i = a.index("/x/checkdb")
    assert a[i - 1] == "--bind" and a[i + 1] == "/var/lib/tulsi-home-check"
    assert a.index("/x/checkdb") > a.index(str(home.root))  # mounted over the root


def test_agents_may_not_change_it(home, monkeypatch):
    monkeypatch.setenv("STARAH_AGENT", "codex")
    with pytest.raises(core.HomeError, match="only the person"):
        ops.install(home, ["figlet"], lambda s: None, lambda b, f: True)
    with pytest.raises(core.HomeError, match="only the person"):
        ops.reset(home, lambda s: None)


def test_sudo_bridge_strip_and_allowlist():
    from tulsi_home import sudo_bridge

    assert sudo_bridge.strip_sudo_flags(["-v"]) == []
    assert sudo_bridge.strip_sudo_flags(["-n", "-v"]) == []
    assert sudo_bridge.strip_sudo_flags(["-u", "root", "--", "pacman", "-S", "figlet"]) == ["pacman", "-S", "figlet"]
    assert sudo_bridge.validate_command(["pacman", "-S", "figlet"]) == ["pacman", "-S", "figlet"]
    assert sudo_bridge.validate_command(["/usr/bin/pacman", "-U", "a.pkg.tar.zst"]) == ["pacman", "-U", "a.pkg.tar.zst"]
    with pytest.raises(ValueError, match="only pacman"):
        sudo_bridge.validate_command(["sh", "-c", "id"])
    with pytest.raises(ValueError):
        sudo_bridge.validate_command([])


def test_sudo_bridge_extract_local_binds(home, tmp_path):
    from tulsi_home import sudo_bridge

    pkg_dir = tmp_path / "yay-build"
    pkg_dir.mkdir()
    pkg = pkg_dir / "demo-1.0-1-x86_64.pkg.tar.zst"
    pkg.write_bytes(b"fake")

    cmd, binds = sudo_bridge.extract_local_binds(
        home.root, home.pkgcache, ["pacman", "-U", "--noconfirm", pkg.name], cwd=str(pkg_dir)
    )
    assert cmd[-1] == str(pkg.resolve())
    assert binds == [(str(pkg_dir.resolve()), str(pkg_dir.resolve()))]

    cmd2, binds2 = sudo_bridge.extract_local_binds(home.root, home.pkgcache, ["pacman", "-S", "figlet"])
    assert cmd2 == ["pacman", "-S", "figlet"] and binds2 == []


def test_sudo_bridge_roundtrip(home):
    from tulsi_home import sudo_bridge

    seen = []

    def fake_runner(p, cmd, binds, in_fd, out_fd, err_fd):
        seen.append((cmd, binds))
        os.write(out_fd, f"ran {' '.join(cmd)}\n".encode())
        return 0 if cmd[1] == "-S" else 42

    with sudo_bridge.SudoBridge(home, runner=fake_runner) as bridge:
        env = {**os.environ, **bridge.env}
        # sudo -v keepalive check succeeds without calling runner
        r0 = subprocess.run([str(bridge.shim), "-v"], env=env, capture_output=True, text=True)
        assert r0.returncode == 0 and seen == []

        # pacman -S succeeds and streams stdout over SCM_RIGHTS
        r1 = subprocess.run([str(bridge.shim), "pacman", "-S", "figlet"], env=env, capture_output=True, text=True)
        assert r1.returncode == 0 and "ran pacman -S figlet" in r1.stdout
        assert seen[-1] == (["pacman", "-S", "figlet"], [])

        # non-zero exit code propagates
        r2 = subprocess.run([str(bridge.shim), "pacman", "-R", "figlet"], env=env, capture_output=True, text=True)
        assert r2.returncode == 42

        # non-pacman binary is rejected
        r3 = subprocess.run([str(bridge.shim), "rm", "-rf", "/"], env=env, capture_output=True, text=True)
        assert r3.returncode == 126 and "only pacman" in r3.stderr
        assert len(seen) == 2


def test_yay_readonly_classification():
    for ro in (["-Ss", "foo"], ["-Si", "foo"], ["-Qi", "foo"], ["-Qm"], ["-G", "foo"], ["-h"], ["--version"], ["-F", "ls"]):
        assert ops.is_readonly_yay(ro), ro
    for mut in ([], ["foo"], ["-S", "foo"], ["-Syu"], ["-Sy"], ["-Ssy", "foo"], ["-R", "foo"], ["-U", "a.pkg"], ["-Fy"]):
        assert not ops.is_readonly_yay(mut), mut


def test_run_yay_snapshots_and_reconciles(home, monkeypatch):
    (home.root / "usr/bin").mkdir(parents=True)
    (home.root / "usr/bin/pacman").write_text("")
    (home.root / "usr/bin/yay").write_text("")

    snaps = []
    exported = []
    yay_calls = []
    explicit_state = [{"base-pkg"}]

    monkeypatch.setattr(core, "bootstrap", lambda p, say: None)
    monkeypatch.setattr(core, "mask_hooks", lambda root: None)
    monkeypatch.setattr(core, "normalise_modes", lambda root: None)
    monkeypatch.setattr(core, "snapshot", lambda p, summary: snaps.append(summary) or len(snaps))
    monkeypatch.setattr(core, "installed", lambda p: {"base-pkg": "1.0", "niche-aur": "2.0-1"})
    monkeypatch.setattr(core, "pacman_query", lambda p, *a: (
        ["niche-aur"] if a == ("-Qmq",) else sorted(explicit_state[0])
    ))
    monkeypatch.setattr(ops, "_export", lambda p, names, say: exported.extend(names))

    def fake_run_user(p, cmd, check=False, env=None, **kw):
        yay_calls.append((cmd, env))
        if "-S" in cmd:
            explicit_state[0].add("niche-aur")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(core, "run_user", fake_run_user)

    # Read-only query skips snapshot
    assert ops.run_yay(home, ["-Ss", "niche"], lambda s: None, lambda b, f: True) == 0
    assert snaps == []

    # Mutating install snapshots, passes --sudo bridge, reconciles state + exports
    assert ops.run_yay(home, ["-S", "niche-aur"], lambda s: None, lambda b, f: True) == 0
    assert snaps == ["yay -S niche-aur"]
    assert yay_calls[-1][0][0] == "yay" and "--sudo" in yay_calls[-1][0]
    assert "TULSI_HOME_SUDO_SOCK" in yay_calls[-1][1]
    assert exported == ["niche-aur"]
    assert "niche-aur" in core.load_state(home)["aur"]

    # Agents are refused
    monkeypatch.setenv("STARAH_AGENT", "codex")
    with pytest.raises(core.HomeError, match="only the person"):
        ops.run_yay(home, ["-S", "niche-aur"], lambda s: None, lambda b, f: True)