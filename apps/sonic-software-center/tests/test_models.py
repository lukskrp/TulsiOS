"""Package rows: what QML shows for a package."""

from tulsi_software.model import Package

from sonic_software_center import models


def test_icons_from_the_theme_folders(tmp_path, monkeypatch):
    apps = tmp_path / "icons" / "breeze" / "48x48" / "apps"
    apps.mkdir(parents=True)
    (apps / "libreoffice.svg").write_text("<svg/>")
    (tmp_path / "pixmaps").mkdir()
    (tmp_path / "pixmaps" / "steam.png").write_bytes(b"")
    found = models.available_icons([str(tmp_path / "icons"), str(tmp_path / "pixmaps")])
    assert {"libreoffice", "steam"} <= found
    monkeypatch.setattr(models, "_available", found)
    # The name first, then the attribute's last part, then a generic icon (as GTK picks).
    assert models.icon_name(("LibreOffice", "libreoffice")) == "libreoffice"
    assert models.icon_name(("steam",)) == "steam"
    assert models.icon_name(("nothing",)) == models.FALLBACK_ICON


def test_rows_follow_the_system(qapp):
    model = models.PackageModel()
    model.set_packages([Package(attr="vlc", main_program="vlc"), Package(attr="x", unfree=True)], {"vlc"})
    rows = model.rows()
    assert rows[0]["installed"] and not rows[0]["canTry"]
    model.sync(set())
    assert model.rows()[0]["canTry"] is True  # free, with a program, not installed
    assert model.rows()[1]["canTry"] is False  # unfree: installed with its licence, not tried
