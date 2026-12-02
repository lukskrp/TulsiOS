"""Windows Box (ADR 0060): the parts without GTK, Podman or Windows."""

import json
from pathlib import Path

import pytest

import os

from tulsi_windows_box import config, container, editions, enable, launchers, rdp, shares


# What Windows sees ---------------------------------------------------------------

def _home(tmp_path):
    home = tmp_path / "alice"
    for d in ("Documents", "Downloads", "Pictures", "Music", "My, Stuff"):
        (home / d).mkdir(parents=True)
    return str(home)


def test_chosen_folders_are_drives(tmp_path):
    home = _home(tmp_path)
    found = shares.shares(home, False, shares.default_folders(home), f"{home}/.local/share/tulsi/windows-box/apps")
    names = [s.name for s in found]
    # Desktop doesn't exist here, so it isn't shared; the two own folders always are.
    assert names == ["Documents", "Downloads", "Pictures", "WindowsBox", "TulsiBox"]
    args = shares.drive_args(found)
    assert f"/drive:Documents,{home}/Documents" in args
    assert not any(a.startswith("+home-drive") for a in args)


def test_whole_home_is_one_drive(tmp_path):
    home = _home(tmp_path)
    found = shares.shares(home, True, [], f"{home}/.local/share/tulsi/windows-box/apps")
    assert [s.name for s in found] == ["home", "WindowsBox", "TulsiBox"]


def test_paths_map_through_the_innermost_share(tmp_path):
    home = _home(tmp_path)
    apps = f"{home}/.local/share/tulsi/windows-box/apps"
    found = shares.shares(home, False, [f"{home}/Downloads"], apps)
    assert shares.windows_path(f"{home}/Downloads/setup.exe", found) == r"\\tsclient\Downloads\setup.exe"
    # The inbox is inside Downloads: its own drive wins.
    assert shares.windows_path(f"{home}/Downloads/Windows Box/a.exe", found) == r"\\tsclient\WindowsBox\a.exe"
    assert shares.windows_path(f"{apps}/x", found) == r"\\tsclient\TulsiBox\x"
    with_home = shares.shares(home, True, [], apps)
    assert shares.windows_path(f"{apps}/x", with_home) == r"\\tsclient\TulsiBox\x"
    assert shares.windows_path(f"{home}/Music/a.mp3", with_home) == r"\\tsclient\home\Music\a.mp3"


def test_unshared_folders_and_commas_are_refused(tmp_path):
    home = _home(tmp_path)
    found = shares.shares(home, False, [f"{home}/Downloads"], f"{home}/apps")
    with pytest.raises(shares.PathError):
        shares.windows_path(f"{home}/Music/a.mp3", found)
    with pytest.raises(shares.PathError):
        shares.windows_path("/run/media/alice/USB/setup.exe", found)
    with pytest.raises(shares.PathError):
        shares.windows_path(f"{home}/Downloads/a,b.exe", found)
    # A folder with a comma can't be a drive at all.
    assert shares.usable(f"{home}/My, Stuff")
    assert [s.name for s in shares.shares(home, False, [f"{home}/My, Stuff"], f"{home}/apps")] ==         ["WindowsBox", "TulsiBox"]


def test_drive_names_are_unique(tmp_path):
    home = _home(tmp_path)
    (tmp_path / "other" / "Documents").mkdir(parents=True)
    found = shares.shares(home, False, [f"{home}/Documents", str(tmp_path / "other" / "Documents")], "/x")
    assert [s.name for s in found][:2] == ["Documents", "Documents 2"]


def test_the_default_is_chosen_folders_not_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    s = config.Settings()
    assert s.share_home is False
    assert [os.path.basename(f) for f in s.shared_folders] == list(shares.DEFAULT_FOLDERS)


# FreeRDP -------------------------------------------------------------------

def test_remoteapp_arguments():
    target = rdp.Target(program="C:\\Program Files\\App\\app.exe", name="App", cmd="/x")
    lines = rdp.args(40002, "tulsi", "s3cret", target, 150, ["/drive:Downloads,/home/a/Downloads"])
    assert "/v:127.0.0.1:40002" in lines
    assert "/p:s3cret" in lines
    assert "/drive:Downloads,/home/a/Downloads" in lines and "/cert:tofu" in lines
    assert "+home-drive" not in lines
    assert "/app:program:C:\\Program Files\\App\\app.exe,name:App,cmd:/x" in lines
    assert "/wm-class:tulsi-winbox-app" in lines
    assert "/scale-desktop:150" in lines
    assert "/dynamic-resolution" not in lines


def test_whole_screen_arguments():
    lines = rdp.args(40002, "tulsi", "pw", None)
    assert "/dynamic-resolution" in lines
    assert not any(line.startswith("/app:") for line in lines)


def test_commas_cant_reach_the_app_option():
    with pytest.raises(rdp.PathError):
        rdp.args(1, "u", "p", rdp.Target(program="C:\\a,b.exe"))


def test_wm_class_matches_the_launcher_id():
    # tulsi-apps.ps1 makes ids the same way: lower case, runs of other characters to "-".
    assert rdp.wm_class("Microsoft Word 2016") == "tulsi-winbox-microsoft-word-2016"


def test_msi_goes_through_msiexec():
    from tulsi_windows_box.cli import target_for

    t = target_for("\\\\tsclient\\home\\Downloads\\tool.MSI", "tool")
    assert t.program.endswith("msiexec.exe") and t.cmd == '/i "\\\\tsclient\\home\\Downloads\\tool.MSI"'
    assert target_for("\\\\tsclient\\home\\a.exe", "a").program == "\\\\tsclient\\home\\a.exe"


# The container --------------------------------------------------------------

def test_podman_listens_on_localhost_only(tmp_path):
    s = config.Settings(edition="10", ram_gb=6, cores=3, disk_gb=96)
    args = container.run_args(s, "ghcr.io/dockur/windows:6.06", tmp_path, tmp_path / "env", (40002, 40003))
    ports = [args[i + 1] for i, a in enumerate(args) if a == "-p"]
    assert ports and all(p.startswith("127.0.0.1:") for p in ports)
    assert "--env-file" in args and "/dev/kvm" in args
    assert args[-1] == "ghcr.io/dockur/windows:6.06"
    assert not any("PASSWORD" in a for a in args)       # it's in the env file


def test_own_iso_is_mounted_read_only(tmp_path):
    s = config.Settings(edition="iso", iso="/home/alice/Win11.iso")
    args = container.run_args(s, "img", tmp_path, tmp_path / "env", (1, 2))
    assert "/home/alice/Win11.iso:/custom.iso:ro" in args


def test_env_file():
    lines = container.env_lines(config.Settings(edition="11l", ram_gb=8, cores=4, disk_gb=64), "pw")
    assert "VERSION=11l" in lines and "RAM_SIZE=8G" in lines and "PASSWORD=pw" in lines
    assert "DISK_SIZE=64G" in lines


def test_installed_means_the_marker_not_an_open_port(tmp_path):
    assert not container.installed(tmp_path)
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / container.READY_MARKER).write_text("ready\r\n")
    assert container.installed(tmp_path)
    args = container.run_args(config.Settings(), "img", tmp_path, tmp_path / "env", (1, 2))
    assert f"{tmp_path / 'shared'}:/shared" in args


def test_oem_files_have_crlf(tmp_path):
    container.write_oem(tmp_path)
    bat = (tmp_path / "oem" / "install.bat").read_bytes()
    assert b"\r\n" in bat and b"\r\r" not in bat
    assert b"fAllowUnlistedRemotePrograms" in bat
    assert b"\\\\host.lan\\Data\\.tulsi-ready" in bat
    assert (tmp_path / "oem" / "tulsi-apps.ps1").exists()


def test_each_person_has_their_own_ports():
    assert config.ports(1000) != config.ports(1001)
    rdp_port, web = config.ports(1000)
    assert web == rdp_port + 1 and 1024 < rdp_port < 65535


def test_progress_text_is_plain():
    assert container.plain("\x1b[1;34m❯ \x1b[1;36mDownloading Windows 11...\x1b[0m\n") == \
        "Downloading Windows 11..."


def test_rdp_probe_is_a_connection_request():
    assert len(container.RDP_PROBE) == 19
    assert container.RDP_PROBE[:4] == b"\x03\x00\x00\x13"


# Settings and secrets ----------------------------------------------------------

def test_settings_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("TULSI_WINDOWS_BOX_HOME", str(tmp_path))
    assert config.Settings.load() is None
    config.Settings(edition="10", notice_accepted="2026-12-02").save()
    loaded = config.Settings.load()
    assert loaded.edition == "10" and loaded.notice_accepted == "2026-12-02"


def test_password_is_private_and_stable(tmp_path, monkeypatch):
    monkeypatch.setenv("TULSI_WINDOWS_BOX_HOME", str(tmp_path))
    first = config.password()
    assert first == config.password() and len(first) >= 20
    assert (tmp_path / "password").stat().st_mode & 0o077 == 0


def test_system_config_and_overrides(tmp_path, monkeypatch):
    f = tmp_path / "wb.json"
    monkeypatch.setenv("TULSI_WINDOWS_BOX_SYSTEM", str(f))
    assert config.system() is None
    f.write_text(json.dumps({"image": {"name": "img:1", "archive": "/nix/store/x.tar"},
                             "freerdp": "/nix/store/f/bin/xfreerdp"}))
    s = config.system()
    assert s.image_name == "img:1" and s.freerdp.endswith("xfreerdp")
    monkeypatch.setenv("TULSI_WINDOWS_BOX_FREERDP", "/tmp/fake")
    assert config.system().freerdp == "/tmp/fake"


# The wizard's checks and choices ----------------------------------------------------

def test_checks():
    good = editions.checks(True, 32, 500)
    assert editions.ready(good)
    no_kvm = editions.checks(False, 32, 500)
    assert not editions.ready(no_kvm)
    small = editions.checks(True, 6, 500)
    assert not editions.ready(small)
    tight = editions.checks(True, 12, 500)
    assert editions.ready(tight) and any(not c.blocking for c in tight)
    full = editions.checks(True, 32, 20)
    assert not editions.ready(full)


def test_meminfo():
    assert round(editions.total_ram_gb("MemTotal:       16303956 kB\n")) == 16


def test_defaults():
    assert editions.default_resources(16, 8) == (4, 4)
    assert editions.default_resources(64, 32) == (8, 4)
    assert editions.default_resources(8, 2) == (4, 2)


def test_only_microsofts_current_windows_is_offered():
    keys = [e.key for e in editions.EDITIONS]
    assert keys[0] == "11"
    assert not any(k.startswith(("tiny", "core")) for k in keys)
    assert "Microsoft" in editions.NOTICE and "licence" in editions.NOTICE


# The menu ------------------------------------------------------------------------

APPS = """\ufeff{"apps": [
  {"id": "notepad-plus-plus", "name": "Notepad++", "program": "C:\\\\Program Files\\\\Notepad++\\\\notepad++.exe", "args": "", "icon": "icons/notepad-plus-plus.png"},
  {"id": "bad", "name": "", "program": "x"},
  {"id": "word", "name": "Word", "program": "C:\\\\Office\\\\WINWORD.EXE", "args": "/q", "icon": ""},
  {"id": "word", "name": "Word again", "program": "y"}
]}"""


def test_parse_apps():
    apps = launchers.parse(APPS)
    assert [a.id for a in apps] == ["notepad-plus-plus", "word"]
    assert apps[1].args == "/q"


def test_parse_one_app_object():
    one = '{"apps": {"id": "a", "name": "A", "program": "C:\\\\a.exe"}}'
    assert [a.id for a in launchers.parse(one)] == ["a"]


def test_launchers(tmp_path):
    apps_dir = tmp_path / "apps"
    dest = tmp_path / "applications"
    app = launchers.parse(APPS)[0]
    path = launchers.add(app, apps_dir, dest)
    text = path.read_text()
    assert "Exec=tulsi-windows-box --run notepad-plus-plus" in text
    assert f"Icon={apps_dir / 'icons/notepad-plus-plus.png'}" in text
    assert "StartupWMClass=tulsi-winbox-notepad-plus-plus" in text
    assert launchers.installed(dest) == {"notepad-plus-plus"}
    launchers.remove_all(dest)
    assert launchers.installed(dest) == set()


# Turning it on ---------------------------------------------------------------------

def test_setting_is_added_once():
    base = "{ config, lib, pkgs, ... }:\n{\n  services.foo.enable = true;\n}\n"
    on = enable.with_setting(base)
    assert "tulsi.windowsBox.enable = true;" in on
    assert enable.with_setting(on).count("tulsi.windowsBox.enable") == 1
    off = enable.with_setting(on, False)
    assert "tulsi.windowsBox.enable = false;" in off
