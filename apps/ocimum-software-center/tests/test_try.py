from pathlib import Path

from ocimum_software_center import try_app
from ocimum_software_center.model import Package


def test_who_gets_a_try_button():
    free = Package.from_json({"attr": "gimp", "mainProgram": "gimp"})
    assert free.can_try and free.main_program == "gimp"
    assert not Package(attr="gimp").can_try  # doesn't say which program
    assert not Package.from_json({"attr": "gimp", "mainProgram": "gimp", "installed": True}).can_try
    # Unfree packages keep their licence step; local ones aren't in nixpkgs.
    assert not Package.from_json({"attr": "spotify", "mainProgram": "spotify", "unfree": True}).can_try
    assert not Package.from_json({"attr": "frob", "mainProgram": "frob", "local": True}).can_try


def test_build_command_links_nothing(monkeypatch):
    monkeypatch.delenv("TULSI_TRY_NIX", raising=False)
    cmd = try_app.build_command("cowsay")
    assert cmd[0] == "nix" and cmd[-1] == "nixpkgs#cowsay"
    assert "--no-link" in cmd and "--print-out-paths" in cmd
    assert "install" not in cmd and "profile" not in cmd
    monkeypatch.setenv("TULSI_TRY_NIX", "/fake/nix")
    assert try_app.build_command("sl")[0] == "/fake/nix"


def test_store_path():
    out = "warning: something\n/nix/store/abc-gimp-3.0\n/nix/store/def-gimp-3.0-man\n"
    assert try_app.store_path(out) == Path("/nix/store/abc-gimp-3.0")
    assert try_app.store_path("error: nothing") is None


def test_windowed_apps_run_directly_others_in_a_terminal(tmp_path):
    app = tmp_path / "app"
    (app / "share" / "applications").mkdir(parents=True)
    (app / "share" / "applications" / "gimp.desktop").write_text("[Desktop Entry]\n")
    assert try_app.run_command(app, "gimp") == [str(app / "bin" / "gimp")]

    tool = tmp_path / "tool"
    (tool / "bin").mkdir(parents=True)
    cmd = try_app.run_command(tool, "cowsay", which=lambda t: t == "konsole")
    assert cmd[:2] == ["konsole", "-e"] and str(tool / "bin" / "cowsay") in cmd[-1]
    # Ocimum's terminal is Velocitty (ADR 0068): a window of its own for the program.
    cmd = try_app.run_command(tool, "cowsay", which=lambda t: t in ("velocitty", "gnome-terminal"))
    assert cmd[:3] == ["velocitty", "--new-window", "--"] and cmd[3:5] == ["bash", "-c"]
    assert try_app.run_command(tool, "cowsay", which=lambda t: False) is None


def test_windows_equivalents():
    from ocimum_software_center import equivalents

    entries = equivalents.load()
    found = equivalents.match("  Photoshop ", entries)
    assert found is not None and "gimp" in found.attrs
    assert equivalents.match("microsoft office", entries).attrs[0] == "libreoffice"
    assert equivalents.match("gimp", entries) is None
    # No two programs claim the same name.
    names = [n for e in entries for n in e.names]
    assert len(names) == len(set(names))
