""".deb and .rpm files made Arch packages (ADR 0064 milestone 3), without Arch Linux."""

import io
import shutil
import struct
import subprocess
import tarfile
from pathlib import Path

import pytest

from tulsi_home import core, foreign


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    for var in ("XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "STARAH_AGENT"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(h))
    return core.Paths.of(str(h))


# ------------------------------------------------------------------ fixtures

def elf(needed: list[str], soname: str = "", machine: int = 62) -> bytes:
    """A minimal 64-bit ELF with a .dynamic section (enough for DT_NEEDED)."""
    strtab = b"\0"
    offsets = []
    for n in needed + ([soname] if soname else []):
        offsets.append(len(strtab))
        strtab += n.encode() + b"\0"
    dyn_off = 64 + len(strtab)
    dyn_off += (-dyn_off) % 8
    dyn = b"".join(struct.pack("<qQ", 1, o) for o in offsets[:len(needed)])
    if soname:
        dyn += struct.pack("<qQ", 14, offsets[-1])
    dyn += struct.pack("<qQ", 0, 0)
    sh_off = dyn_off + len(dyn)

    def section(typ, off, size, link=0):
        return struct.pack("<IIQQQQIIQQ", 0, typ, 0, 0, off, size, link, 0, 1, 0)
    shdrs = section(0, 0, 0) + section(3, 64, len(strtab)) + section(6, dyn_off, len(dyn), link=1)
    header = (b"\x7fELF" + bytes([2, 1, 1]) + bytes(9)
              + struct.pack("<HHIQQQIHHHHHH", 3, machine, 1, 0, 0, sh_off, 0, 64, 0, 0, 64, 3, 0))
    body = header + strtab
    body += bytes(dyn_off - len(body)) + dyn
    return body + shdrs


def tar_gz(files: dict[str, tuple[bytes, int]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, (data, mode) in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def ar(members: list[tuple[str, bytes]]) -> bytes:
    out = b"!<arch>\n"
    for name, data in members:
        out += f"{name:<16}{0:<12}{0:<6}{0:<6}{100644:<8}{len(data):<10}`\n".encode() + data
        if len(data) % 2:
            out += b"\n"
    return out


CONTROL = """\
Package: Hello-Deb
Version: 1:2.0-3ubuntu1~22.04
Architecture: amd64
Depends: libyaml-0-2 (>= 0.2), figlet | toilet, libc6:any
Homepage: https://hello.example
Description: Says hello
 from a .deb, at length.
"""


def make_deb(path: Path, control: str = CONTROL) -> Path:
    path.write_bytes(ar([
        ("debian-binary", b"2.0\n"),
        ("control.tar.gz", tar_gz({"./control": (control.encode(), 0o644)})),
        ("data.tar.gz", tar_gz({
            "./usr/bin/hello-deb": (elf(["libyaml-0.so.2", "libc.so.6", "libhello.so.1"]), 0o755),
            "./usr/lib/hello-deb/libhello.so.1": (elf(["libc.so.6"], soname="libhello.so.1"), 0o644),
            "./usr/share/applications/hello-deb.desktop": (b"[Desktop Entry]\nName=Hello\nExec=hello-deb\n", 0o644),
        })),
    ]))
    return path


def rpm_header(entries: list[tuple[int, int, bytes, int]]) -> bytes:
    index, store = b"", b""
    for tag, typ, data, count in entries:
        if typ == 4:
            store += bytes((-len(store)) % 4)
        index += struct.pack(">IIII", tag, typ, len(store), count)
        store += data
    return b"\x8e\xad\xe8\x01\0\0\0\0" + struct.pack(">II", len(entries), len(store)) + index + store


def make_rpm(path: Path, arch: str = "x86_64") -> Path:
    lead = b"\xed\xab\xee\xdb" + bytes(92)
    sig = rpm_header([(1000, 7, b"x" * 5, 5)])  # odd length: the main header is padded to 8
    sig += bytes((-len(sig)) % 8)
    main = rpm_header([
        (1000, 6, b"frob\0", 1),
        (1001, 6, b"1.2\0", 1),
        (1002, 6, b"4.fc40\0", 1),
        (1003, 4, struct.pack(">I", 2), 1),
        (1004, 9, b"A frobnicator\0", 1),
        (1014, 6, b"MIT and GPL-2.0\0", 1),
        (1020, 6, b"https://frob.example\0", 1),
        (1022, 6, arch.encode() + b"\0", 1),
        (1049, 8, b"/bin/sh\0libfrob.so.1()(64bit)\0rpmlib(PayloadIsZstd)\0gtk3\0gtk3\0", 5),
    ])
    path.write_bytes(lead + sig + main)
    return path


needs_bsdtar = pytest.mark.skipif(shutil.which(core.BSDTAR) is None, reason="needs bsdtar")


# ------------------------------------------------------------------ reading

def test_kind_of(tmp_path):
    assert foreign.kind_of(make_deb(tmp_path / "a.zip")) == "deb"  # contents, not the name
    assert foreign.kind_of(make_rpm(tmp_path / "b")) == "rpm"
    (tmp_path / "c.deb").write_text("not one")
    assert foreign.kind_of(tmp_path / "c.deb") == ""
    assert foreign.kind_of(tmp_path / "missing") == ""


def test_control_and_relations():
    f = foreign.parse_control(CONTROL)
    assert f["package"] == "Hello-Deb"
    assert f["description"] == "Says hello\nfrom a .deb, at length."
    assert foreign.relation_names(f["depends"]) == ["libyaml-0-2", "figlet", "toilet", "libc6"]


@needs_bsdtar
def test_deb_meta(tmp_path):
    m = foreign.meta_of(make_deb(tmp_path / "hello.deb"))
    assert (m.kind, m.name, m.version) == ("deb", "Hello-Deb", "1:2.0-3ubuntu1~22.04")
    assert m.description == "Says hello" and m.url == "https://hello.example"
    assert m.depends == ["libyaml-0-2", "figlet", "toilet", "libc6"]


@needs_bsdtar
def test_other_architectures_refused(tmp_path):
    deb = make_deb(tmp_path / "arm.deb", CONTROL.replace("amd64", "arm64"))
    with pytest.raises(core.HomeError, match="arm64"):
        foreign.meta_of(deb)
    with pytest.raises(core.HomeError, match="aarch64"):
        foreign.meta_of(make_rpm(tmp_path / "arm.rpm", "aarch64"))


def test_rpm_meta(tmp_path):
    m = foreign.meta_of(make_rpm(tmp_path / "frob.rpm"))
    assert (m.kind, m.name, m.version) == ("rpm", "frob", "2:1.2-4.fc40")
    assert m.description == "A frobnicator" and m.license == "MIT and GPL-2.0"
    assert m.url == "https://frob.example"
    assert m.depends == ["gtk3"]  # not files, sonames (found from the ELF files) or rpmlib()


# ------------------------------------------------------------------ ELF

def test_elf_needs(tmp_path):
    f = tmp_path / "lib"
    f.write_bytes(elf(["libz.so.1", "libc.so.6"], soname="libme.so.3"))
    assert foreign.elf_needs(f) == (62, ["libz.so.1", "libc.so.6"], "libme.so.3")
    (tmp_path / "script").write_text("#!/bin/sh\n")
    assert foreign.elf_needs(tmp_path / "script") is None
    (tmp_path / "short").write_bytes(b"\x7fELF\2\1")
    assert foreign.elf_needs(tmp_path / "short") is None


@needs_bsdtar
def test_unpack_and_scan(tmp_path):
    deb = make_deb(tmp_path / "hello.deb")
    tree = tmp_path / "tree"
    foreign.unpack(deb, "deb", tree)
    assert (tree / "usr/bin/hello-deb").is_file()
    needs, own = foreign.scan(tree)
    # libhello.so.1 comes with it; 32-bit ones would be looked for in lib32.
    assert needs == {"libyaml-0.so.2": "usr/lib", "libc.so.6": "usr/lib"}
    assert "libhello.so.1" in own


def test_scan_32_bit(tmp_path):
    (tmp_path / "x").write_bytes(elf(["libGL.so.1"], machine=3))
    assert foreign.scan(tmp_path)[0] == {"libGL.so.1": "usr/lib32"}


# ------------------------------------------------------------------ resolving

def test_provide_of():
    assert foreign.provide_of("libcurl.so.4") == "libcurl.so=4-64"
    assert foreign.provide_of("libfoo.so.1.2") == "libfoo.so=1.2-64"
    assert foreign.provide_of("libfoo.so") is None


def test_resolve(home, monkeypatch):
    (home.root / "usr/lib").mkdir(parents=True)
    (home.root / "usr/lib/libc.so.6").write_text("")
    admin = []

    def run_admin(p, cmd, check=True, capture=False, quiet=False, binds=()):
        admin.append(cmd)
        out = ""
        if cmd[:2] == ["pacman", "-F"]:
            out = "extra\0libyaml\x000.2.5-3\0usr/lib/libyaml-0.so.2\n"
        return subprocess.CompletedProcess(cmd, 0, out, "")
    monkeypatch.setattr(core, "run_admin", run_admin)
    monkeypatch.setattr(core, "pacman_query",
                        lambda p, *a: ["glibc", ""] if a == ("-Qoq", "/usr/lib/libc.so.6") else [])
    monkeypatch.setattr(core, "in_repos", lambda p, s: s in ("libcurl.so=4-64", "figlet"))
    needs = {"libc.so.6": "usr/lib", "libcurl.so.4": "usr/lib", "libyaml-0.so.2": "usr/lib",
             "libnope.so.9": "usr/lib"}
    depends, missing = foreign.resolve(home, needs, ["figlet", "libc6", "Bad Name"], lambda s: None)
    assert depends == ["glibc", "libcurl.so=4-64", "libyaml", "figlet"]
    assert missing == ["libnope.so.9"]
    assert ["pacman", "-Fy"] in admin


def test_nothing_to_find(home, monkeypatch):
    monkeypatch.setattr(core, "run_admin", lambda *a, **k: pytest.fail("no pacman -F needed"))
    monkeypatch.setattr(core, "in_repos", lambda p, s: True)
    assert foreign.resolve(home, {"libz.so.1": "usr/lib"}, [], print) == (["libz.so=1-64"], [])


# ------------------------------------------------------------------ PKGBUILD

def test_names_and_versions():
    meta = foreign.Meta("deb", "Google_Chrome Stable", "1.0")
    assert foreign.arch_name(meta) == "google_chrome-stable-deb"
    assert foreign.arch_version("1:2.0-3ubuntu1~22.04") == ("1", "2.0_3ubuntu1_22.04")
    assert foreign.arch_version("1.2-4.fc40") == ("", "1.2_4.fc40")
    assert foreign.arch_version("") == ("", "0")


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_pkgbuild(tmp_path):
    meta = foreign.Meta("deb", "Hello-Deb", "1:2.0-3", description="It's \"quoted\" $(here)",
                        url="https://hello.example", depends=["libyaml-0-2"])
    text = foreign.pkgbuild(meta, "hello deb.deb", "ab" * 32, ["glibc", "libcurl.so=4-64"], ["libnope.so.9"])
    (tmp_path / "PKGBUILD").write_text(text)
    out = subprocess.run(
        ["bash", "-c", 'source ./PKGBUILD; printf "%s\\n" "$pkgname" "$pkgver" "$epoch" "$pkgdesc" '
                       '"${depends[*]}" "${provides[*]}" "${source[*]}" "${noextract[*]}" "${license[*]}"'],
        cwd=tmp_path, capture_output=True, text=True, check=True).stdout.splitlines()
    assert out == ["hello-deb-deb", "2.0_3", "1", "It's \"quoted\" $(here)", "glibc libcurl.so=4-64",
                   "hello-deb", "hello deb.deb", "hello deb.deb", "LicenseRef-unknown"]
    assert "libnope.so.9" in text and "install scripts are not run" in text
    assert "data.tar*" in text


@needs_bsdtar
@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_package_function_lays_out_like_arch(tmp_path):
    """package() unpacks into Arch's layout: /lib, /sbin, /usr/lib64 moved into /usr."""
    data = tar_gz({"./lib/x86_64/libq.so": (b"q", 0o644), "./sbin/qd": (b"#!/bin/sh\n", 0o755),
                   "./usr/lib64/libr.so": (b"r", 0o644), "./opt/Q/chrome-sandbox": (b"", 0o4755),
                   "./opt/Q/q": (b"", 0o755)})
    deb = tmp_path / "q.deb"
    deb.write_bytes(ar([("debian-binary", b"2.0\n"), ("data.tar.gz", data)]))
    text = foreign.pkgbuild(foreign.Meta("deb", "q", "1"), "q.deb", "00", [], [])
    (tmp_path / "PKGBUILD").write_text(text)
    pkgdir = tmp_path / "pkg"
    pkgdir.mkdir()
    subprocess.run(["bash", "-euc", f'srcdir=. pkgdir={pkgdir}; bsdtar() {{ "{shutil.which(core.BSDTAR)}" "$@"; }}; '
                                    'source ./PKGBUILD; package'], cwd=tmp_path, check=True)
    got = sorted(str(f.relative_to(pkgdir)) for f in pkgdir.rglob("*") if f.is_file())
    assert got == ["opt/Q/q", "usr/bin/qd", "usr/lib/libr.so", "usr/lib/x86_64/libq.so"]
