"""Marks for apps of the other toolkit family (ADR 0065)."""

import json

from tulsi_software import toolkits

INDEX = {"vlc": "qt", "gimp": "gtk", "lutris-free": "both"}


def write(tmp_path, **conf):
    index = tmp_path / "index.json"
    index.write_text(json.dumps(INDEX))
    path = tmp_path / "toolkit.json"
    path.write_text(json.dumps({"index": str(index), **conf}))
    return str(path)


def test_a_gtk_desktop_marks_qt_apps(tmp_path):
    t = toolkits.load(write(tmp_path, family="gtk", only=False))
    label, tip = t.mark("vlc")
    assert label == "Qt" and tip.startswith("Made with Qt. Your desktop uses GTK")
    assert t.mark("gimp") is None and t.mark("htop") is None
    label, tip = t.mark("lutris-free")
    assert label == "Qt" and "both GTK and Qt" in tip


def test_one_family_only_says_so(tmp_path):
    t = toolkits.load(write(tmp_path, family="gtk", only=True))
    assert "keeps to GTK software" in t.mark("vlc")[1]


def test_sonic_marks_gtk_apps(tmp_path):
    t = toolkits.load(write(tmp_path, family="qt", only=True))
    assert t.mark("vlc") is None
    assert t.mark("gimp")[0] == "GTK" and "keeps to Qt software" in t.mark("gimp")[1]
    assert t.mark("lutris-free")[0] == "GTK"


def test_no_settings_no_marks(tmp_path):
    t = toolkits.load(str(tmp_path / "missing.json"))
    assert t.mark("vlc") is None
    no_index = tmp_path / "t.json"
    no_index.write_text(json.dumps({"family": "gtk", "only": False, "index": None}))
    assert toolkits.load(str(no_index)).mark("vlc") is None
