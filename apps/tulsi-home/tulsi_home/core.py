"""The home system (ADR 0064): an Arch Linux userland in ~/.local/system.

TulsiOS's own system is declarative; the person's home is theirs. The home system is
a Filesystem-Hierarchy root in the home (usr/, etc/, opt/, var/) that pacman manages
and that AUR PKGBUILDs build into, for software installed just for one person. It
runs in rootless bubblewrap namespaces, in two modes:

- *user*: the root's /usr, /etc, /opt and /var over the host's, the person's own
  home, /run, /tmp and devices: programs (and makepkg) run as the person;
- *admin*: the root as /, with uid 0 mapped to the person (a fake root, as JuNest
  does): pacman installs into it.

Before each change the root is snapshotted (a btrfs snapshot, or a reflink copy),
so every change can be rolled back.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request

from tulsi_i18n import _
from dataclasses import dataclass
from pathlib import Path

BWRAP = os.environ.get("TULSI_HOME_BWRAP", "bwrap")
BSDTAR = os.environ.get("TULSI_HOME_BSDTAR", "bsdtar")
BTRFS = os.environ.get("TULSI_HOME_BTRFS", "btrfs")
GIT = os.environ.get("TULSI_HOME_GIT", "git")
SELF = os.environ.get("TULSI_HOME_SELF", "/run/current-system/sw/bin/tulsi-home")
# The Arch bootstrap tarball this TulsiOS release starts from (pinned with its
# sha256 in nix/packages/tulsi-home.nix); the first change brings it up to date.
BOOTSTRAP_URL = os.environ.get("TULSI_HOME_BOOTSTRAP_URL", "")
BOOTSTRAP_SHA256 = os.environ.get("TULSI_HOME_BOOTSTRAP_SHA256", "")
BOOTSTRAP_FILE = os.environ.get("TULSI_HOME_BOOTSTRAP_FILE", "")  # already downloaded
MIRROR = os.environ.get("TULSI_HOME_MIRROR", "https://geo.mirror.pkgbuild.com/$repo/os/$arch")
# What building a PKGBUILD needs: the AUR expects base-devel (and git for -git
# packages). Installed the first time something is built.
BUILD_TOOLS = os.environ.get("TULSI_HOME_BUILD_TOOLS", "base-devel git").split()
ARCHIVE = os.environ.get("TULSI_HOME_ARCHIVE", "https://archive.archlinux.org")
NVIDIA_VERSION_FILE = "/sys/module/nvidia/version"
KEEP_GENERATIONS = 5
MARK = "tulsi-home (ADR 0064)"

# Host files laid over the root's /etc in user mode: who people are, the network,
# the time zone. (Each exists in the root, made at setup, so it can be mounted on.)
HOST_ETC = ("passwd", "group", "hosts", "resolv.conf", "localtime", "machine-id", "hostname")
# systemd's pacman hooks that need a booted system (real root, its own /run): a home
# system never boots, so they would only fail.
MASKED_HOOKS = (
    "21-systemd-tmpfiles.hook", "25-systemd-binfmt.hook", "25-systemd-hwdb.hook",
    "25-systemd-sysctl.hook", "30-systemd-daemon-reload-system.hook",
    "30-systemd-daemon-reload-user.hook", "35-systemd-enqueue-marked.hook",
    "35-systemd-udev-reload.hook", "35-systemd-update.hook", "36-systemd-modules-load.hook",
    "60-depmod.hook", "dbus-reload.hook",
)
# Host (Nix) settings that would load the host's libraries and modules into Arch's.
DROP_ENV = (
    "LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT", "LOCALE_ARCHIVE", "LOCALE_ARCHIVE_2_27",
    "GIO_EXTRA_MODULES", "GTK_PATH", "GTK_IM_MODULE_FILE", "GTK_EXE_PREFIX", "GTK_DATA_PREFIX",
    "GDK_PIXBUF_MODULE_FILE", "GDK_PIXBUF_MODULEDIR",
    "QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QML_IMPORT_PATH", "QTWEBKIT_PLUGIN_PATH",
    "NIXPKGS_QT6_QML_IMPORT_PATH", "NIXPKGS_QT5_QML_IMPORT_PATH",
    "GST_PLUGIN_SYSTEM_PATH", "GST_PLUGIN_SYSTEM_PATH_1_0", "GST_PLUGIN_PATH", "GST_PLUGIN_PATH_1_0",
    "GI_TYPELIB_PATH", "PYTHONPATH", "PYTHONHOME", "PERL5LIB", "TCL_LIBRARY", "TK_LIBRARY",
    "LIBGL_DRIVERS_PATH", "LIBVA_DRIVERS_PATH", "VDPAU_DRIVER_PATH",
    "__EGL_VENDOR_LIBRARY_DIRS", "__EGL_EXTERNAL_PLATFORM_CONFIG_DIRS",
    "VK_ICD_FILENAMES", "VK_DRIVER_FILES", "VK_ADD_DRIVER_FILES", "VK_LAYER_PATH",
    "LADSPA_PATH", "LV2_PATH", "DSSI_PATH", "LXVST_PATH", "VST_PATH", "VST3_PATH",
    "MOZ_PLUGIN_PATH", "NIX_LD", "NIX_LD_LIBRARY_PATH", "XDG_DATA_DIRS",
)


class HomeError(Exception):
    """Something the person should read; the CLI prints it."""


@dataclass
class Paths:
    home: Path

    @classmethod
    def of(cls, home: str | None = None) -> "Paths":
        return cls(Path(home or os.environ.get("HOME") or os.path.expanduser("~")))

    def _xdg(self, var: str, default: str) -> Path:
        value = os.environ.get(var, "")
        return Path(value) if os.path.isabs(value) else self.home / default

    @property
    def root(self) -> Path:
        return self.home / ".local" / "system"

    @property
    def state_dir(self) -> Path:
        return self._xdg("XDG_STATE_HOME", ".local/state") / "tulsi-home"

    @property
    def state_file(self) -> Path:
        return self.state_dir / "state.json"

    @property
    def generations(self) -> Path:
        return self.state_dir / "generations"

    @property
    def cache(self) -> Path:
        return self._xdg("XDG_CACHE_HOME", ".cache") / "tulsi-home"

    @property
    def pkgcache(self) -> Path:
        return self.cache / "pkg"

    @property
    def builds(self) -> Path:
        return self.cache / "build"

    @property
    def applications(self) -> Path:
        return self._xdg("XDG_DATA_HOME", ".local/share") / "applications"

    @property
    def bin(self) -> Path:
        return self.home / ".local" / "bin"


# ---------------------------------------------------------------------------- state

def load_state(p: Paths) -> dict:
    try:
        data = json.loads(p.state_file.read_text())
    except (OSError, ValueError):
        data = {}
    data.setdefault("aur", {})        # pkgname -> {"base": …, "version": …}
    data.setdefault("exports", {})    # pkgname -> {"desktop": [file names], "bin": [names]}
    data.setdefault("generation", 0)  # the newest snapshot's number
    return data


def save_state(p: Paths, data: dict) -> None:
    p.state_dir.mkdir(parents=True, exist_ok=True)
    tmp = p.state_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    tmp.replace(p.state_file)


def is_set_up(p: Paths) -> bool:
    return (p.root / "usr" / "bin" / "pacman").exists()


def agent_running() -> bool:
    """A coding agent (under Starah) is running this: it may use the home system,
    not change it (ADR 0064; as with ~/Express, ADR 0061)."""
    return bool(os.environ.get("STARAH_AGENT")) or getpass.getuser().startswith("starah-")


# --------------------------------------------------------------------- namespaces

def mirror_dir() -> str | None:
    """A file:// mirror's directory (it has to be visible inside the root)."""
    if not MIRROR.startswith("file://"):
        return None
    path = MIRROR[len("file://"):]
    return path.split("/$repo", 1)[0].rstrip("/") or "/"


def admin_argv(p: Paths, cmd: list[str], binds: list[tuple[str, str]] = ()) -> list[str]:
    """pacman's side: the root as /, uid 0 mapped to the person, a clean environment.
    `binds`: more host folders inside (source, where)."""
    a = [BWRAP, "--unshare-user", "--uid", "0", "--gid", "0",
         "--bind", str(p.root), "/",
         "--dev", "/dev", "--proc", "/proc", "--ro-bind", "/sys", "/sys", "--tmpfs", "/tmp",
         "--bind", str(p.pkgcache), "/var/cache/pacman/pkg",
         "--ro-bind-try", "/etc/resolv.conf", "/etc/resolv.conf",
         "--ro-bind-try", "/etc/hosts", "/etc/hosts"]
    mirror = mirror_dir()
    if mirror:
        a += ["--ro-bind", mirror, mirror]
    for src, dst in binds:
        a += ["--bind", src, dst]
    a += ["--clearenv", "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/root",
          "--setenv", "LANG", "C.UTF-8", "--setenv", "TERM", os.environ.get("TERM", "dumb"),
          "--"]
    return a + cmd


def host_path(env: dict, p: Paths) -> list[str]:
    """The host's PATH, without ~/.local/bin (whose exports lead back in here)."""
    return [d for d in env.get("PATH", "").split(":") if d and Path(d) != p.bin]


def user_env(p: Paths, base: dict | None = None) -> dict:
    env = dict(os.environ if base is None else base)
    host_data = env.get("XDG_DATA_DIRS", "")
    for name in DROP_ENV:
        env.pop(name, None)
    env["PATH"] = ":".join(["/usr/local/sbin", "/usr/local/bin", "/usr/bin", *host_path(env, p)])
    # Arch's own data first; the host's after (icon themes, the TulsiOS theme).
    env["XDG_DATA_DIRS"] = ":".join(d for d in ["/usr/local/share", "/usr/share", *host_data.split(":")] if d)
    env["TULSI_HOME_SYSTEM"] = str(p.root)
    return env


def user_argv(p: Paths, cmd: list[str], cwd: str | None = None) -> list[str]:
    """A program's side: the root's /usr, /etc, /opt, /var; the rest is the host's."""
    r = p.root
    a = [BWRAP, "--unshare-user",
         "--ro-bind", str(r / "usr"), "/usr",
         "--ro-bind", str(r / "etc"), "/etc",
         "--ro-bind", str(r / "opt"), "/opt",
         "--bind", str(r / "var"), "/var",
         "--symlink", "usr/bin", "/bin", "--symlink", "usr/bin", "/sbin",
         "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64"]
    for name in HOST_ETC:
        a += ["--ro-bind-try", f"/etc/{name}", f"/etc/{name}"]
    a += ["--dev-bind", "/dev", "/dev", "--proc", "/proc", "--ro-bind", "/sys", "/sys",
          "--bind", "/tmp", "/tmp", "--bind", "/run", "/run",
          "--ro-bind", "/nix", "/nix",
          "--bind-try", "/home", "/home",
          "--bind-try", "/media", "/media", "--bind-try", "/mnt", "/mnt"]
    if not str(p.home).startswith("/home/"):
        a += ["--bind", str(p.home), str(p.home)]
    here = cwd or os.getcwd()
    a += ["--chdir", here if _visible_inside(here, p) else str(p.home), "--"]
    return a + cmd


def _visible_inside(path: str, p: Paths) -> bool:
    return any(path == top or path.startswith(top + "/")
               for top in ("/home", "/tmp", "/media", "/mnt", "/run", str(p.home)))


def run_admin(p: Paths, cmd: list[str], check: bool = True, capture: bool = False,
              quiet: bool = False, binds: list[tuple[str, str]] = ()) -> subprocess.CompletedProcess:
    p.pkgcache.mkdir(parents=True, exist_ok=True)
    out = subprocess.PIPE if capture else (subprocess.DEVNULL if quiet else None)
    proc = subprocess.run(admin_argv(p, cmd, binds), stdout=out, stderr=subprocess.PIPE if capture else None,
                          text=True)
    if check and proc.returncode != 0:
        raise HomeError(_("{command} failed").format(command=" ".join(cmd))
                        + (_(": {error}").format(error=proc.stderr.strip()) if capture and proc.stderr else ""))
    return proc


def run_user(p: Paths, cmd: list[str], cwd: str | None = None, check: bool = True,
             capture: bool = False, env: dict | None = None) -> subprocess.CompletedProcess:
    sync_host_fonts(p)
    proc = subprocess.run(user_argv(p, cmd, cwd), env={**user_env(p), **(env or {})}, text=True,
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None)
    if check and proc.returncode != 0:
        raise HomeError(_("{command} failed").format(command=" ".join(cmd))
                        + (_(": {error}").format(error=proc.stderr.strip()) if capture and proc.stderr else ""))
    return proc


def exec_user(p: Paths, cmd: list[str]) -> None:
    """Replaces this process with `cmd` in the home system (`tulsi home run`)."""
    if not is_set_up(p):
        raise HomeError(_("your home system isn't set up yet: install something with `tulsi home install NAME`"))
    sync_host_fonts(p)
    os.execve(BWRAP if os.path.isabs(BWRAP) else shutil.which(BWRAP) or BWRAP,
              user_argv(p, cmd), user_env(p))


# --------------------------------------------------------------------------- setup

def configure_pacman(text: str) -> str:
    """pacman.conf for a root without real root: no disk-space check (it reads
    mounts it can't see), no download user or sandbox (one uid is all there is)."""
    out = []
    have = set()
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("CheckSpace"):
            line = f"#CheckSpace   # {MARK}: not without real root"
        elif re.match(r"DownloadUser\b", s):
            line = f"#{s}   # {MARK}: the namespace has one user"
        elif re.match(r"#\s*DisableSandbox", s):
            line = s.lstrip("#").strip()
        name = line.strip().split("=")[0].strip()
        have.add(name)
        out.append(line)
    extra = [n for n in ("DisableSandboxFilesystem", "DisableSandboxSyscalls") if n not in have]
    if extra:
        i = next((k for k, l in enumerate(out) if l.strip() == "[options]"), None)
        if i is not None:
            out[i + 1:i + 1] = extra
    return "\n".join(out) + "\n"


def ignore_package(text: str, name: str) -> str:
    """Adds `name` to IgnorePkg (a pinned package, such as NVIDIA's userspace driver)."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"\s*#?\s*IgnorePkg\s*=(.*)", line)
        if m:
            names = m.group(1).split() if not line.lstrip().startswith("#") else []
            if name not in names:
                names.append(name)
            lines[i] = "IgnorePkg = " + " ".join(names)
            return "\n".join(lines) + "\n"
    i = next((k for k, l in enumerate(lines) if l.strip() == "[options]"), 0)
    lines.insert(i + 1, f"IgnorePkg = {name}")
    return "\n".join(lines) + "\n"


def host_locales(env: dict | None = None) -> list[str]:
    """The UTF-8 locales the person uses (LANG, LC_*), for locale-gen."""
    env = os.environ if env is None else env
    found = []
    for k, v in env.items():
        if (k == "LANG" or k.startswith("LC_")) and v and "." in v and not v.startswith(("C.", "POSIX")):
            name = v.split("@")[0] if v.endswith(".UTF-8") or ".utf8" in v.lower() else v
            loc = name.replace(".utf8", ".UTF-8")
            if loc not in found:
                found.append(loc)
    return found


def configure_root(root: Path) -> None:
    etc = root / "etc"
    conf = etc / "pacman.conf"
    conf.write_text(configure_pacman(conf.read_text()))
    (etc / "pacman.d" / "mirrorlist").write_text(f"# {MARK}\nServer = {MIRROR}\n")
    mask_hooks(root)
    for name in HOST_ETC:  # mount points for the host's files
        f = etc / name
        if not f.exists() and not f.is_symlink():
            f.touch()
    for d in ("opt", "srv", "var/cache/pacman/pkg"):
        (root / d).mkdir(parents=True, exist_ok=True)
    locales = host_locales()
    if locales:
        gen = etc / "locale.gen"
        text = gen.read_text() if gen.exists() else ""
        add = [f"{l} UTF-8" for l in locales if f"\n{l} UTF-8" not in "\n" + text]
        if add:
            gen.write_text(text + "".join(f"{a}\n" for a in add))


def mask_hooks(root: Path) -> None:
    """pacman's way to turn a hook off: a link to /dev/null in /etc/pacman.d/hooks."""
    hooks = root / "etc" / "pacman.d" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    for name in MASKED_HOOKS:
        link = hooks / name
        if not link.is_symlink():
            link.unlink(missing_ok=True)
            link.symlink_to("/dev/null")


def sync_host_fonts(p: Paths) -> None:
    """The host's fonts (Nix store folders from its fontconfig) for Arch's fontconfig."""
    dirs: list[str] = []
    for f in sorted(Path("/etc/fonts").rglob("*.conf")) if Path("/etc/fonts").is_dir() else []:
        try:
            text = f.read_text(errors="replace")
        except OSError:
            continue
        for d in re.findall(r"<dir[^>]*>\s*([^<]+?)\s*</dir>", text):
            if d.startswith("/nix/store/") and d not in dirs:
                dirs.append(d)
    target = p.root / "etc" / "fonts" / "conf.d" / "99-tulsi-host-fonts.conf"
    body = ('<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n'
            f"<!-- {MARK}: the fonts TulsiOS has -->\n<fontconfig>\n"
            + "".join(f"  <dir>{d}</dir>\n" for d in dirs) + "</fontconfig>\n")
    try:
        if target.exists() and target.read_text() == body:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body)
    except OSError:
        pass


def normalise_modes(top: Path) -> None:
    """Packages make folders only root may enter (0700, 0000). Here everything is
    the person's own uid, so let the person's tools (backup, copies, rm) in."""
    def fix_dir(path: str) -> None:
        try:
            st = os.lstat(path)
        except OSError:
            return
        if stat.S_ISDIR(st.st_mode) and st.st_mode & 0o700 != 0o700:
            os.chmod(path, stat.S_IMODE(st.st_mode) | 0o700)

    fix_dir(str(top))
    for dirpath, dirnames, filenames in os.walk(top):
        for d in dirnames:
            fix_dir(os.path.join(dirpath, d))
        for f in filenames:
            full = os.path.join(dirpath, f)
            try:
                st = os.lstat(full)
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode) and not st.st_mode & stat.S_IRUSR:
                os.chmod(full, stat.S_IMODE(st.st_mode) | stat.S_IRUSR)


def remove_tree(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    normalise_modes(path)
    shutil.rmtree(path, ignore_errors=True)
    if path.exists():  # a btrfs subvolume whose rmdir needs the tool
        subprocess.run([BTRFS, "subvolume", "delete", str(path)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if path.exists():
        raise HomeError(_("cannot remove {path}").format(path=path))


def fs_type(path: Path) -> str:
    """The filesystem type of the mount `path` is on."""
    best, kind = "", ""
    target = str(path.resolve())
    try:
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return ""
    for line in lines:
        fields = line.split()
        try:
            sep = fields.index("-")
        except ValueError:
            continue
        mnt = fields[4].replace("\\040", " ")
        if (target == mnt or target.startswith(mnt.rstrip("/") + "/")) and len(mnt) >= len(best):
            best, kind = mnt, fields[sep + 1]
    return kind


def make_dir_or_subvolume(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fs_type(path.parent) == "btrfs":
        r = subprocess.run([BTRFS, "subvolume", "create", str(path)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode == 0:
            return
    path.mkdir()


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, say=print) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "tulsi-home"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done, shown = 0, -1
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            pct = done * 100 // total if total else -1
            if pct >= 0 and pct // 10 != shown and sys.stderr.isatty():
                shown = pct // 10
                print(f"\r  {done >> 20} of {total >> 20} MB", end="", file=sys.stderr, flush=True)
    if sys.stderr.isatty():
        print(file=sys.stderr)
    tmp.replace(dest)


def bootstrap_tarball(p: Paths, say=print) -> Path:
    if BOOTSTRAP_FILE:
        path = Path(BOOTSTRAP_FILE)
    else:
        if not BOOTSTRAP_URL or not BOOTSTRAP_SHA256:
            raise HomeError(_("no Arch Linux bootstrap is configured (TULSI_HOME_BOOTSTRAP_URL)"))
        path = p.cache / f"bootstrap-{BOOTSTRAP_SHA256[:16]}.tar.zst"
        if not path.exists() or sha256_of(path) != BOOTSTRAP_SHA256:
            say(_("Downloading Arch Linux ({file})…").format(file=BOOTSTRAP_URL.rsplit("/", 1)[-1]))
            download(BOOTSTRAP_URL, path, say)
    if BOOTSTRAP_SHA256 and sha256_of(path) != BOOTSTRAP_SHA256:
        if not BOOTSTRAP_FILE:
            path.unlink(missing_ok=True)
        raise HomeError(_("the downloaded Arch Linux bootstrap doesn't match the one TulsiOS pins; "
                          "nothing was set up"))
    return path


def namespaces_work() -> bool:
    r = subprocess.run([BWRAP, "--unshare-user", "--ro-bind", "/", "/", "true"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode == 0


def bootstrap(p: Paths, say=print) -> None:
    """Makes ~/.local/system: Arch's bootstrap, its keys, brought up to date."""
    if is_set_up(p):
        return
    if not namespaces_work():
        raise HomeError(_("this system doesn't let programs make user namespaces, which the home "
                          "system needs (bubblewrap failed)"))
    tarball = bootstrap_tarball(p, say)
    say(_("Setting up your home system in ~/.local/system…"))
    new = p.root.with_name("system.new")
    remove_tree(new)
    make_dir_or_subvolume(new)
    r = subprocess.run([BSDTAR, "-xf", str(tarball), "--no-same-owner", "--no-xattrs", "--no-acls",
                        "--no-fflags", "--strip-components", "1", "-C", str(new)])
    if r.returncode != 0:
        remove_tree(new)
        raise HomeError(_("could not unpack the Arch Linux bootstrap"))
    normalise_modes(new)
    configure_root(new)
    remove_tree(p.root)
    new.rename(p.root)
    try:
        run_admin(p, ["pacman-key", "--init"], quiet=True)
        run_admin(p, ["pacman-key", "--populate", "archlinux"], quiet=True)
        say(_("Bringing it up to date…"))
        run_admin(p, ["pacman", "-Sy", "--noconfirm", "--needed", "archlinux-keyring"])
        run_admin(p, ["pacman", "-Su", "--noconfirm"])
        if host_locales():
            run_admin(p, ["locale-gen"], quiet=True)
    except HomeError:
        remove_tree(p.root)
        raise
    finally:
        if p.root.exists():
            normalise_modes(p.root)
    state = load_state(p)
    state["created"] = int(time.time())
    # What Arch's bootstrap itself installed: not listed as the person's.
    state["base"] = [l for l in pacman_query(p, "-Qeq") if l]
    save_state(p, state)


# ----------------------------------------------------------------------- generations

def reflink_works(directory: Path) -> bool:
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as d:
        a, b = Path(d) / "a", Path(d) / "b"
        a.write_bytes(b"x")
        return subprocess.run(["cp", "--reflink=always", str(a), str(b)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def snapshot_kind(p: Paths) -> str:
    """btrfs (instant snapshots), reflink (cheap copies) or none."""
    try:
        if p.root.stat().st_ino == 256 and fs_type(p.root) == "btrfs":
            return "btrfs"
    except OSError:
        return "none"
    return "reflink" if reflink_works(p.generations) else "none"


def _copy_root(kind: str, src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if kind == "btrfs":
        cmd = [BTRFS, "subvolume", "snapshot", str(src), str(dst)]
    elif kind == "reflink":
        cmd = ["cp", "-a", "--reflink=always", str(src), str(dst)]
    else:  # tests
        cmd = ["cp", "-a", str(src), str(dst)]
    if subprocess.run(cmd, stdout=subprocess.DEVNULL).returncode != 0:
        remove_tree(dst)
        raise HomeError(_("could not copy {src} to {dst}").format(src=src, dst=dst))


def generations(p: Paths) -> list[dict]:
    out = []
    if p.generations.is_dir():
        for f in p.generations.glob("*.json"):
            try:
                g = json.loads(f.read_text())
            except (OSError, ValueError):
                continue
            if (p.generations / str(g.get("n"))).is_dir():
                out.append(g)
    return sorted(out, key=lambda g: g["n"])


def snapshot(p: Paths, summary: str, kind: str | None = None) -> int | None:
    """Keeps the home system as it is now, before `summary` changes it."""
    kind = kind or snapshot_kind(p)
    if kind == "none" or not is_set_up(p):
        return None
    state = load_state(p)
    n = max([g["n"] for g in generations(p)] + [state["generation"]]) + 1
    _copy_root(kind, p.root, p.generations / str(n))
    record = {"n": n, "time": int(time.time()), "before": summary, "kind": kind,
              "exports": state["exports"], "aur": state["aur"]}
    (p.generations / f"{n}.json").write_text(json.dumps(record, indent=2) + "\n")
    state["generation"] = n
    save_state(p, state)
    prune(p)
    return n


def prune(p: Paths, keep: int = KEEP_GENERATIONS) -> None:
    gens = generations(p)
    for g in gens[:-keep] if keep else gens:
        remove_tree(p.generations / str(g["n"]))
        (p.generations / f"{g['n']}.json").unlink(missing_ok=True)


def rollback(p: Paths, n: int | None = None, kind: str | None = None,
             keep_present: bool = True) -> dict:
    """Puts the home system back as it was before change `n` (default: the last).
    The present one is kept as a generation too, so a rollback can be undone
    (not when undoing a change that failed part-way: `keep_present` False)."""
    gens = generations(p)
    if not gens:
        raise HomeError(_("there is nothing to roll back to (no earlier generations are kept)"))
    target = next((g for g in gens if g["n"] == n), None) if n is not None else gens[-1]
    if target is None:
        raise HomeError(_("there is no generation {n}; see `tulsi home generations`").format(n=n))
    kind = kind or snapshot_kind(p)
    if kind == "none":
        kind = "copy"
    if keep_present:
        snapshot(p, f"roll back to generation {target['n']}", kind=kind)
    old = p.root.with_name("system.old")
    remove_tree(old)
    p.root.rename(old)
    try:
        _copy_root(kind, p.generations / str(target["n"]), p.root)
    except HomeError:
        old.rename(p.root)
        raise
    remove_tree(old)
    state = load_state(p)
    state["aur"] = target.get("aur", {})
    save_state(p, state)
    return target


# --------------------------------------------------------------------------- pacman

def pacman_query(p: Paths, *args: str) -> list[str]:
    r = run_admin(p, ["pacman", *args], check=False, capture=True)
    return r.stdout.split("\n") if r.returncode == 0 else []


def installed(p: Paths) -> dict[str, str]:
    out = {}
    for line in pacman_query(p, "-Q"):
        if " " in line:
            name, version = line.split(" ", 1)
            out[name] = version
    return out


def unsatisfied(p: Paths, spec: str) -> bool:
    """Whether dependency `spec` (`foo`, `foo>=1.2`, `libfoo.so`) is not installed."""
    r = run_admin(p, ["pacman", "-T", spec], check=False, capture=True)
    return r.returncode != 0


def in_repos(p: Paths, spec: str) -> bool:
    """Whether Arch's repositories satisfy `spec` (names, versions, provides)."""
    r = run_admin(p, ["pacman", "-Sp", "--print-format", "%n", spec], check=False, capture=True)
    return r.returncode == 0


def files_of(p: Paths, pkg: str) -> list[str]:
    return [l for l in pacman_query(p, "-Qlq", pkg) if l]


def host_nvidia_version() -> str | None:
    try:
        return Path(NVIDIA_VERSION_FILE).read_text().strip() or None
    except OSError:
        return None


def nvidia_urls(version: str) -> list[str]:
    base = f"{ARCHIVE}/packages/n/nvidia-utils/nvidia-utils-{version}"
    return [f"{base}-{rel}-x86_64.pkg.tar.zst" for rel in (1, 2, 3)]


def ensure_nvidia(p: Paths, say=print) -> None:
    """NVIDIA's userspace driver has to match the kernel's exactly: install the
    host's version from Arch's archive and keep pacman from replacing it."""
    version = host_nvidia_version()
    have = installed(p)
    if not version or "libglvnd" not in have:
        return
    if have.get("nvidia-utils", "").startswith(version + "-"):
        return
    for url in nvidia_urls(version):
        if run_admin(p, ["pacman", "-U", "--noconfirm", url], check=False, quiet=True).returncode == 0:
            conf = p.root / "etc" / "pacman.conf"
            conf.write_text(ignore_package(conf.read_text(), "nvidia-utils"))
            state = load_state(p)
            state["nvidia"] = version
            save_state(p, state)
            say(_("Installed NVIDIA's driver {version} in your home system, to match TulsiOS's.").format(version=version))
            return
    say(_("Note: NVIDIA's driver {version} isn't in Arch's archive; programs in your home "
          "system may not use the graphics card.").format(version=version))


# ---------------------------------------------------------------------- comparisons

def _rpmvercmp(a: str, b: str) -> int:
    """alpm's rpmvercmp: compare version strings segment by segment."""
    if a == b:
        return 0

    def alnum(c: str) -> bool:
        return c.isascii() and c.isalnum()

    i = j = 0
    n, m = len(a), len(b)
    while i < n and j < m:
        si, sj = i, j
        while i < n and not alnum(a[i]):
            i += 1
        while j < m and not alnum(b[j]):
            j += 1
        if i >= n or j >= m:
            break
        if i - si != j - sj:  # separators of different lengths
            return -1 if i - si < j - sj else 1
        pi, pj = i, j
        isnum = a[i].isdigit()
        same = str.isdigit if isnum else str.isalpha
        while pi < n and a[pi].isascii() and same(a[pi]):
            pi += 1
        while pj < m and b[pj].isascii() and same(b[pj]):
            pj += 1
        x, y = a[i:pi], b[j:pj]
        if not y:  # different kinds: numbers are newer than letters
            return 1 if isnum else -1
        if isnum:
            x, y = x.lstrip("0"), y.lstrip("0")
            if len(x) != len(y):
                return 1 if len(x) > len(y) else -1
        if x != y:
            return 1 if x > y else -1
        i, j = pi, pj
    if i >= n and j >= m:
        return 0
    ca, cb = a[i:i + 1], b[j:j + 1]
    # A remaining letter never beats nothing: 1.0 > 1.0a, 1.0 < 1.0.1.
    if (not ca and not cb.isalpha()) or ca.isalpha():
        return -1
    return 1


def vercmp(a: str, b: str) -> int:
    """pacman's vercmp for full versions: [epoch:]version[-release]."""
    def split(v: str) -> tuple[str, str, str | None]:
        epoch, _, rest = v.rpartition(":") if ":" in v else ("0", "", v)
        ver, _, rel = rest.rpartition("-") if "-" in rest else (rest, "", None)
        return epoch or "0", ver, rel or None
    ea, va, ra = split(a)
    eb, vb, rb = split(b)
    for x, y in ((ea, eb), (va, vb)):
        c = _rpmvercmp(x, y)
        if c:
            return c
    if ra is not None and rb is not None:
        return _rpmvercmp(ra, rb)
    return 0
