import json
import sqlite3
from pathlib import Path

from ocimum_file_history import windows_import as wi

LSBLK = json.dumps({"blockdevices": [
    {"path": "/dev/nvme0n1", "fstype": None, "children": [
        {"path": "/dev/nvme0n1p1", "fstype": "vfat", "label": "SYSTEM", "size": "100M", "mountpoints": ["/boot"]},
        {"path": "/dev/nvme0n1p3", "fstype": "ntfs", "label": "Windows", "size": "400G", "mountpoints": [None]},
        {"path": "/dev/nvme0n1p4", "fstype": "BitLocker", "label": "", "size": "100G", "mountpoints": [None]},
        {"path": "/dev/nvme0n1p5", "fstype": "btrfs", "size": "500G", "mountpoints": ["/", "/home"]},
    ]},
]})


def windows(tmp_path: Path) -> Path:
    root = tmp_path / "win"
    (root / "Windows" / "System32").mkdir(parents=True)
    for user in ("Alice", "Public", "Default", "All Users"):
        (root / "Users" / user).mkdir(parents=True)
    docs = root / "Users" / "Alice" / "Documents"
    (docs / "Taxes").mkdir(parents=True)
    (docs / "report.txt").write_text("report")
    (docs / "Taxes" / "2025.pdf").write_text("pdf")
    (docs / "desktop.ini").write_text("[.ShellClassInfo]")
    (docs / "notes.txt").write_text("windows notes")
    (root / "Users" / "Alice" / "Pictures").mkdir()
    (root / "Users" / "Alice" / "Pictures" / "cat.jpg").write_bytes(b"\xff\xd8")
    return root


def test_partitions_and_bitlocker():
    parts = wi.partitions(LSBLK)
    assert [(p.device, p.locked) for p in parts] == [("/dev/nvme0n1p3", False), ("/dev/nvme0n1p4", True)]
    assert parts[0].mountpoint == ""


def test_fast_startup_is_explained():
    hibernated = ("Error mounting /dev/sda3: The NTFS partition is in an unsafe state. "
                  "Please resume and shutdown Windows fully (no hibernation or fast restarting)")
    assert "Fast Startup" in wi.mount_error(hibernated, "/dev/sda3")
    assert "Fast Startup" in wi.mount_error("ntfs3: sda3: volume is dirty and \"force\" flag is not set!", "x")
    assert wi.mount_error("Not authorized", "/dev/sda3") == "Not authorized"
    assert wi.mount_error("", "/dev/sda3") == "cannot mount /dev/sda3"


def test_finds_windows_and_its_people(tmp_path):
    root = windows(tmp_path)
    assert wi.is_windows(root) and not wi.is_windows(tmp_path)
    assert wi.people(root) == ["Alice"]


def test_plan_never_overwrites_and_skips_windows_helpers(tmp_path):
    root = windows(tmp_path)
    home = tmp_path / "home"
    (home / "Documents").mkdir(parents=True)
    (home / "Documents" / "notes.txt").write_text("my linux notes")
    where = lambda name, h: h / {"DOCUMENTS": "Documents", "PICTURES": "Pictures"}[name]  # noqa: E731
    p = wi.plan(root / "Users" / "Alice", ["Documents", "Pictures"], home, where=where)
    copied = sorted(str(dst.relative_to(home)) for _src, dst in p.copies)
    assert copied == ["Documents/Taxes/2025.pdf", "Documents/report.txt", "Pictures/cat.jpg"]
    assert p.skipped == [home / "Documents" / "notes.txt"]
    assert p.size == len("pdf") + len("report") + 2
    seen = []
    assert wi.copy(p, lambda done, total, path: seen.append(done)) == []
    assert (home / "Documents" / "Taxes" / "2025.pdf").read_text() == "pdf"
    assert (home / "Documents" / "notes.txt").read_text() == "my linux notes"
    assert seen[-1] == p.size


def test_bookmarks_from_chromium_and_firefox(tmp_path):
    user = windows(tmp_path) / "Users" / "Alice"
    edge = user / "AppData" / "Local" / "Microsoft" / "Edge" / "User Data" / "Default"
    edge.mkdir(parents=True)
    (edge / "Bookmarks").write_text(json.dumps({"roots": {
        "bookmark_bar": {"name": "Favorites bar", "type": "folder", "children": [
            {"type": "url", "name": "Bank & Co", "url": "https://bank.example/"},
            {"type": "folder", "name": "Work", "children": [
                {"type": "url", "name": "Wiki", "url": "https://wiki.example/"},
                {"type": "url", "name": "local", "url": "file:///C:/x"},
            ]},
        ]},
        "other": {"name": "Other favorites", "type": "folder", "children": []},
        "sync_transaction_version": "1",
    }}))
    profile = user / "AppData" / "Roaming" / "Mozilla" / "Firefox" / "Profiles" / "abc.default-release"
    profile.mkdir(parents=True)
    con = sqlite3.connect(profile / "places.sqlite")
    con.executescript(
        "CREATE TABLE moz_places (id INTEGER PRIMARY KEY, url TEXT);"
        "CREATE TABLE moz_bookmarks (id INTEGER PRIMARY KEY, type INTEGER, fk INTEGER, parent INTEGER, title TEXT);"
        "INSERT INTO moz_places VALUES (1, 'https://news.example/');"
        "INSERT INTO moz_bookmarks VALUES (2, 2, NULL, 0, 'toolbar');"
        "INSERT INTO moz_bookmarks VALUES (3, 1, 1, 2, 'News');"
    )
    con.commit()
    con.close()

    found = wi.all_bookmarks(user)
    assert [(b.title, b.folder) for b in found["Edge"]] == [
        ("Bank & Co", ("Favorites bar",)), ("Wiki", ("Favorites bar", "Work"))]
    assert [(b.title, b.url) for b in found["Firefox"]] == [("News", "https://news.example/")]
    page = wi.bookmarks_html(found)
    assert page.startswith("<!DOCTYPE NETSCAPE-Bookmark-file-1>")
    assert '<A HREF="https://bank.example/">Bank &amp; Co</A>' in page
    assert "<H3>Firefox (Windows)</H3>" in page and "file:///" not in page
