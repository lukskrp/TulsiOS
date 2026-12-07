"""Downloaded .deb and .rpm files in the home system (ADR 0064, milestone 3).

A .deb or .rpm made for Debian, Ubuntu or Fedora becomes an Arch package, the
way the AUR's `-bin` PKGBUILDs do it: a PKGBUILD whose source is the file and
whose package() unpacks it. What it needs comes from Arch Linux:

- the libraries its programs link to (ELF DT_NEEDED): one already in the home
  system → the package that has it; else a package that provides that soname
  (`libfoo.so=1-64`), else the one `pacman -F` finds the file in;
- the file's own dependencies, where Arch has a package of exactly that name.

What can't be found is listed, not guessed: the package is still built, and may
not start until it is there. The file's install scripts (postinst, %post) are not
run. The package is called NAME-deb or NAME-rpm, so it can't be mistaken for (or
"updated" to) Arch's package of the same name; it provides NAME.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from tulsi_i18n import _

from . import core

DEB_MAGIC = b"!<arch>\ndebian-binary"
RPM_MAGIC = b"\xed\xab\xee\xdb"
RPM_HEADER = b"\x8e\xad\xe8\x01"
MARKER = ".tulsi-import.json"  # in the generated folder: what the file was, what's missing

# Architectures a home system on x86-64 can run.
DEB_ARCHES = {"amd64", "all"}
RPM_ARCHES = {"x86_64", "noarch"}

Say = Callable[[str], None]


@dataclass
class Meta:
    kind: str  # deb | rpm
    name: str
    version: str
    description: str = ""
    url: str = ""
    license: str = ""
    arch: str = ""
    depends: list[str] = field(default_factory=list)  # the file's own names (hints)


def kind_of(path: Path) -> str:
    """"deb", "rpm", or "" (by what the file starts with, not its name)."""
    try:
        with open(path, "rb") as f:
            head = f.read(len(DEB_MAGIC))
    except OSError:
        return ""
    if head.startswith(DEB_MAGIC):
        return "deb"
    if head.startswith(RPM_MAGIC):
        return "rpm"
    return ""


# ------------------------------------------------------------------------ reading

def parse_control(text: str) -> dict[str, str]:
    """A Debian control file's fields (continuation lines joined with newlines)."""
    fields: dict[str, str] = {}
    last = None
    for line in text.splitlines():
        if line[:1] in (" ", "\t"):
            if last:
                fields[last] += "\n" + line.strip()
        elif ":" in line:
            k, v = line.split(":", 1)
            last = k.strip().lower()
            fields[last] = v.strip()
    return fields


def relation_names(value: str) -> list[str]:
    """`foo (>= 1.0), bar | baz:any` → [foo, bar, baz]."""
    out = []
    for part in re.split(r"[,|]", value):
        name = re.split(r"[\s(\[<>=]", part.strip(), maxsplit=1)[0].split(":")[0]
        if name and name not in out:
            out.append(name)
    return out


def _bsdtar(args: list[str], data: bytes | None = None) -> bytes:
    r = subprocess.run([core.BSDTAR, *args], input=data, capture_output=True)
    if r.returncode != 0:
        raise core.HomeError(_("could not read the file: {error}").format(
            error=r.stderr.decode(errors="replace").strip()))
    return r.stdout


def deb_meta(path: Path) -> Meta:
    control = _bsdtar(["-xOf", str(path), "control.tar*"])
    f = parse_control(_bsdtar(["-xOf", "-", "*control"], control).decode(errors="replace"))
    if not f.get("package"):
        raise core.HomeError(_("{name} has no package name in it").format(name=path.name))
    return Meta("deb", f["package"], f.get("version", "0"),
                description=f.get("description", "").split("\n")[0],
                url=f.get("homepage", ""), arch=f.get("architecture", ""),
                depends=relation_names(", ".join(filter(None, (f.get("pre-depends"), f.get("depends"))))))


RPM_TAGS = {1000: "name", 1001: "version", 1002: "release", 1003: "epoch", 1004: "summary",
            1014: "license", 1020: "url", 1022: "arch", 1049: "requires"}


def rpm_header(data: bytes, offset: int) -> tuple[dict, int]:
    """One rpm header at `offset`: its fields, and its length in bytes."""
    if data[offset:offset + 4] != RPM_HEADER:
        raise core.HomeError(_("not an rpm package (no header)"))
    entries, size = struct.unpack(">II", data[offset + 8:offset + 16])
    index = data[offset + 16:offset + 16 + entries * 16]
    store = data[offset + 16 + entries * 16:offset + 16 + entries * 16 + size]
    out: dict = {}
    for i in range(entries):
        tag, typ, off, count = struct.unpack(">IIII", index[i * 16:i * 16 + 16])
        if tag not in RPM_TAGS:
            continue
        if typ == 4:  # INT32
            out[RPM_TAGS[tag]] = struct.unpack(">I", store[off:off + 4])[0]
        elif typ in (6, 8, 9):  # STRING, STRING_ARRAY, I18NSTRING (first translation)
            n = count if typ == 8 else 1
            strings, pos = [], off
            for _unused in range(n):
                end = store.find(b"\0", pos)
                end = len(store) if end < 0 else end
                strings.append(store[pos:end].decode(errors="replace"))
                pos = end + 1
            out[RPM_TAGS[tag]] = strings if typ == 8 else strings[0]
    return out, 16 + entries * 16 + size


def rpm_meta(path: Path) -> Meta:
    with open(path, "rb") as f:
        data = f.read(64 << 20)  # the lead and both headers are well within this
    if not data.startswith(RPM_MAGIC):
        raise core.HomeError(_("{name} is not an rpm package").format(name=path.name))
    _sig, sig_len = rpm_header(data, 96)
    h, _unused = rpm_header(data, 96 + (sig_len + 7) // 8 * 8)  # signature padded to 8 bytes
    if not h.get("name"):
        raise core.HomeError(_("{name} has no package name in it").format(name=path.name))
    version = h.get("version", "0") + (f"-{h['release']}" if h.get("release") else "")
    if h.get("epoch"):
        version = f"{h['epoch']}:{version}"
    requires = [r for r in h.get("requires", [])
                if not r.startswith(("/", "rpmlib(", "config(")) and "(" not in r]
    return Meta("rpm", h["name"], version, description=h.get("summary", ""),
                url=h.get("url", ""), license=h.get("license", ""), arch=h.get("arch", ""),
                depends=list(dict.fromkeys(requires)))


def meta_of(path: Path) -> Meta:
    kind = kind_of(path)
    if kind == "deb":
        m = deb_meta(path)
        ok = m.arch in DEB_ARCHES or not m.arch
    elif kind == "rpm":
        m = rpm_meta(path)
        ok = m.arch in RPM_ARCHES or not m.arch
    else:
        raise core.HomeError(_("{name} is not a .deb or .rpm package").format(name=path.name))
    if not ok:
        raise core.HomeError(_("{name} is made for {arch} computers, not this one (x86-64)").format(name=path.name, arch=m.arch))
    return m


def unpack(path: Path, kind: str, dest: Path) -> None:
    """The files the package installs, into `dest` (for looking at only)."""
    dest.mkdir(parents=True, exist_ok=True)
    if kind == "deb":
        _bsdtar(["-xf", "-", "-C", str(dest), "--no-same-owner", "--no-xattrs"],
                _bsdtar(["-xOf", str(path), "data.tar*"]))
    else:
        _bsdtar(["-xf", str(path), "-C", str(dest), "--no-same-owner", "--no-xattrs"])


# ---------------------------------------------------------------------------- ELF

def elf_needs(path: Path) -> tuple[int, list[str], str] | None:
    """An ELF file's (machine, DT_NEEDED sonames, DT_SONAME), or None if it isn't one."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if data[:4] != b"\x7fELF" or len(data) < 64:
        return None
    is64, little = data[4] == 2, data[5] == 1
    e = "<" if little else ">"
    try:
        machine = struct.unpack(e + "H", data[18:20])[0]
        if is64:
            shoff, = struct.unpack(e + "Q", data[40:48])
            shentsize, shnum = struct.unpack(e + "HH", data[58:62])
        else:
            shoff, = struct.unpack(e + "I", data[32:36])
            shentsize, shnum = struct.unpack(e + "HH", data[46:50])
        sections = []
        for i in range(shnum):
            s = shoff + i * shentsize
            if is64:
                _n, typ, _f, _a, off, size, link = struct.unpack(e + "IIQQQQI", data[s:s + 44])
            else:
                _n, typ, _f, _a, off, size, link = struct.unpack(e + "IIIIIII", data[s:s + 28])
            sections.append((typ, off, size, link))
        needed, soname = [], ""
        for typ, off, size, link in sections:
            if typ != 6 or link >= len(sections):  # SHT_DYNAMIC
                continue
            stroff = sections[link][1]
            fmt, step = (e + "qQ", 16) if is64 else (e + "iI", 8)
            for pos in range(off, off + size, step):
                tag, val = struct.unpack(fmt, data[pos:pos + step])
                if tag == 0:
                    break
                if tag in (1, 14):  # DT_NEEDED, DT_SONAME
                    end = data.find(b"\0", stroff + val)
                    name = data[stroff + val:end].decode(errors="replace")
                    if tag == 1:
                        needed.append(name)
                    else:
                        soname = name
        return machine, needed, soname
    except (struct.error, IndexError):
        return None


EM_386, EM_X86_64 = 3, 62


def scan(tree: Path) -> tuple[dict[str, str], set[str]]:
    """What the unpacked package's programs need: {soname: lib dir in Arch}, and what
    it brings itself (its libraries' sonames and file names)."""
    needs: dict[str, str] = {}
    own: set[str] = set()
    for dirpath, _dirs, files in os.walk(tree):
        for name in files:
            own.add(name)
            f = Path(dirpath) / name
            if f.is_symlink() or not f.is_file():
                continue
            found = elf_needs(f)
            if not found:
                continue
            machine, needed, soname = found
            if soname:
                own.add(soname)
            libdir = {EM_X86_64: "usr/lib", EM_386: "usr/lib32"}.get(machine)
            if libdir:
                for n in needed:
                    needs.setdefault(n, libdir)
    return {n: d for n, d in needs.items() if n not in own}, own


# ------------------------------------------------------------------- resolving

def provide_of(soname: str) -> str | None:
    """`libfoo.so.1.2` → `libfoo.so=1.2-64`: what Arch's packages provide for it."""
    m = re.fullmatch(r"(.+\.so)\.(.+)", soname)
    return f"{m.group(1)}={m.group(2)}-64" if m else None


def resolve(p: core.Paths, needs: dict[str, str], hints: list[str], say: Say) -> tuple[list[str], list[str]]:
    """Arch packages for what the package needs: (depends, sonames not found)."""
    depends: list[str] = []
    missing: list[str] = []
    wanted: dict[str, str] = {}  # path inside the root → soname
    for soname, libdir in sorted(needs.items()):
        path = f"/{libdir}/{soname}"
        if os.path.lexists(str(p.root) + path):
            owner = core.pacman_query(p, "-Qoq", path)
            if owner and owner[0]:
                depends.append(owner[0])
                continue
        provide = provide_of(soname) if libdir == "usr/lib" else None
        if provide and core.in_repos(p, provide):
            depends.append(provide)
            continue
        wanted[path.lstrip("/")] = soname
    if wanted:
        say(_("Looking in Arch Linux's packages for {names}…").format(names=", ".join(sorted(wanted.values()))))
        core.run_admin(p, ["pacman", "-Fy"], quiet=True)
        r = core.run_admin(p, ["pacman", "-F", "--machinereadable", *wanted], check=False, capture=True)
        found: dict[str, str] = {}
        for line in r.stdout.splitlines():
            parts = line.split("\0")
            if len(parts) >= 4 and parts[3] in wanted and parts[3] not in found:
                found[parts[3]] = parts[1]
        for path, soname in wanted.items():
            if path in found:
                depends.append(found[path])
            else:
                missing.append(soname)
    for name in hints:  # the file's own names, where Arch has exactly that package
        if re.fullmatch(r"[a-z0-9@._+-]+", name) and name not in depends and core.in_repos(p, name):
            depends.append(name)
    return list(dict.fromkeys(depends)), sorted(missing)


# -------------------------------------------------------------------- PKGBUILD

def arch_name(meta: Meta) -> str:
    base = re.sub(r"[^a-z0-9@._+-]", "-", meta.name.lower()).lstrip("-.") or "package"
    return f"{base}-{meta.kind}"


def arch_version(version: str) -> tuple[str, str]:
    """A .deb/.rpm version as Arch's (epoch, pkgver): `1:2.0-3ubuntu1~22.04` →
    ("1", "2.0_3ubuntu1_22.04")."""
    epoch = ""
    m = re.fullmatch(r"(\d+):(.+)", version)
    if m:
        epoch, version = m.group(1), m.group(2)
    pkgver = re.sub(r"[^A-Za-z0-9.+_]", "_", version).strip("_") or "0"
    return epoch, pkgver


def _q(value: str) -> str:
    """A bash single-quoted string."""
    return "'" + value.replace("'", "'\"'\"'") + "'"


def pkgbuild(meta: Meta, filename: str, sha256: str, depends: list[str], missing: list[str]) -> str:
    epoch, pkgver = arch_version(meta.version)
    name = arch_name(meta)
    # --no-same-owner: in the home system's namespace there is no other user to give
    # files to (fakeroot still records them as root's, as Arch's packages have them).
    unpack_cmd = ('bsdtar -xOf "$srcdir/$_file" \'data.tar*\' | bsdtar --no-same-owner -xf - -C "$pkgdir"'
                  if meta.kind == "deb" else 'bsdtar --no-same-owner -xf "$srcdir/$_file" -C "$pkgdir"')
    lines = [
        f"# Made by tulsi home from {filename} ({meta.kind}), not checked by TulsiOS (ADR 0064).",
        "# The file's own install scripts are not run.",
    ]
    if missing:
        lines.append("# Not found in Arch Linux (it may not start without them): " + " ".join(missing))
    if meta.depends:
        lines.append(f"# Its {meta.kind} dependencies were: " + ", ".join(meta.depends))
    lines += [
        f"pkgname={_q(name)}",
        f"pkgver={pkgver}",
        "pkgrel=1",
    ]
    if epoch:
        lines.append(f"epoch={epoch}")
    lines += [
        f"pkgdesc={_q(meta.description or meta.name)}",
        "arch=(x86_64)",
    ]
    if meta.url:
        lines.append(f"url={_q(meta.url)}")
    lines += [
        f"license=({_q(meta.license or 'LicenseRef-unknown')})",
        "depends=(" + " ".join(_q(d) for d in depends) + ")",
        f"provides=({_q(meta.name.lower())})",
        "options=(!strip !debug !emptydirs)",
        f"_file={_q(filename)}",
        'source=("$_file")',
        'noextract=("$_file")',
        f"sha256sums=({sha256})",
        "",
        "package() {",
        f"  {unpack_cmd}",
        "  cd \"$pkgdir\"",
        "  # Arch's layout: /bin, /sbin, /lib, /lib64 and /usr/sbin are links into /usr.",
        "  for pair in bin:usr/bin sbin:usr/bin lib:usr/lib lib64:usr/lib usr/sbin:usr/bin usr/lib64:usr/lib; do",
        "    from=${pair%%:*} to=${pair#*:}",
        "    if [ -d \"$from\" ] && [ ! -L \"$from\" ]; then",
        "      mkdir -p \"$to\" && cp -a \"$from\"/. \"$to\"/ && rm -rf \"$from\"",
        "    fi",
        "  done",
        "  # Electron's setuid sandbox helper can't be setuid here; without it Chromium",
        "  # sandboxes with namespaces.",
        "  find . -name chrome-sandbox -type f -delete",
        "  chmod -R u+w,go-w .",
        "}",
        "",
    ]
    return "\n".join(lines)


def prepare(p: core.Paths, file: Path, say: Say) -> Path:
    """A PKGBUILD folder for a .deb or .rpm file (in ~/.cache/tulsi-home/import/NAME),
    which `install` then builds like any other."""
    file = file.resolve()
    meta = meta_of(file)
    name = arch_name(meta)
    folder = p.cache / "import" / name
    core.remove_tree(folder)
    folder.mkdir(parents=True)
    say(_("Reading {name}…").format(name=file.name))
    tmp = Path(tempfile.mkdtemp(dir=p.cache, prefix="unpack-"))
    try:
        unpack(file, meta.kind, tmp)
        core.normalise_modes(tmp)  # folders only root may enter, as packaged
        needs, _own = scan(tmp)
    finally:
        core.remove_tree(tmp)
    depends, missing = resolve(p, needs, meta.depends, say)
    if missing:
        say(_("Not in Arch Linux (it may not start without them): {names}").format(names=", ".join(missing)))
    dest = folder / file.name
    r = subprocess.run(["cp", "--reflink=auto", str(file), str(dest)], capture_output=True)
    if r.returncode != 0:
        shutil.copy2(file, dest)
    (folder / "PKGBUILD").write_text(pkgbuild(meta, file.name, core.sha256_of(dest), depends, missing))
    (folder / MARKER).write_text(json.dumps(
        {"kind": meta.kind, "file": str(file), "name": meta.name, "version": meta.version,
         "missing": missing, "hints": meta.depends}, indent=2))
    return folder


def marker(folder: Path | str | None) -> dict:
    """What a folder made by prepare() was made from ({} for any other folder)."""
    if not folder:
        return {}
    try:
        return json.loads((Path(folder) / MARKER).read_text())
    except (OSError, ValueError):
        return {}
