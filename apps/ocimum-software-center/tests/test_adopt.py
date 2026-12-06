from ocimum_software_center.adopt import (
    assistant_prompt,
    automatic_enabled,
    automatic_marker,
    elf_class,
    set_automatic,
    file_kind,
    match_hint,
    name_from_file,
    parse_shim,
    run_anyway_command,
    terminal_text,
    Request,
)


def test_run_anyway_only_for_foreign_programs_and_appimages():
    runner = "/run/current-system/sw/bin/tulsi-run"
    assert run_anyway_command("/home/a/tool", "binary", runner) == [runner, "/home/a/tool"]
    assert run_anyway_command("/home/a/App.AppImage", "appimage", runner) == [runner, "/home/a/App.AppImage"]
    # A .deb or an archive needs installing or unpacking, not running.
    assert run_anyway_command("/home/a/x.deb", "deb", runner) is None
    assert run_anyway_command("/home/a/x.tar.gz", "archive", runner) is None
    # Without tulsi-run (tulsi.adopt.runAnyway off), no button.
    assert run_anyway_command("/home/a/tool", "binary", None) is None
    assert file_kind("/home/a/Obsidian-1.6.7.AppImage") == "appimage"


def test_run_automatically_is_a_file_in_the_persons_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    marker = tmp_path / "tulsi" / "run-anyway-automatically"
    assert automatic_marker() == str(marker)
    assert not automatic_enabled()
    set_automatic(True)
    assert marker.exists() and automatic_enabled()
    set_automatic(True)  # twice is fine
    set_automatic(False)
    assert not marker.exists() and not automatic_enabled()
    set_automatic(False)  # already off


def test_elf_class(tmp_path):
    def write(name, data):
        p = tmp_path / name
        p.write_bytes(data)
        return str(p)

    assert elf_class(write("x64", b"\x7fELF\x02\x01\x01" + b"\0" * 57)) == 64
    assert elf_class(write("x86", b"\x7fELF\x01\x01\x01" + b"\0" * 45)) == 32
    assert elf_class(write("script", b"#!/bin/sh\necho hi\n")) is None
    assert elf_class(write("short", b"\x7fEL")) is None
    assert elf_class(str(tmp_path / "missing")) is None


def test_apt_install_with_flags_and_versions():
    r = parse_shim("apt", ["install", "-y", "vlc", "gimp=2.10", "--no-install-recommends"])
    assert (r.action, r.names, r.tool) == ("install", ["vlc", "gimp"], "apt")
    assert r.command == "apt install -y vlc gimp=2.10 --no-install-recommends"


def test_other_distributions():
    assert parse_shim("dnf", ["install", "htop"]).names == ["htop"]
    assert parse_shim("yum", ["-y", "install", "htop"]).action == "install"
    assert parse_shim("zypper", ["in", "htop"]).action == "install"
    assert parse_shim("brew", ["install", "wget@1"]).names == ["wget"]
    assert parse_shim("snap", ["install", "spotify"]).names == ["spotify"]
    assert parse_shim("apt-get", ["purge", "x"]).action == "remove"
    assert parse_shim("apt", ["search", "cow"]).action == "search"
    assert parse_shim("apt", ["update"]).action == "other"


def test_pacman_flags():
    assert parse_shim("pacman", ["-S", "firefox"]).action == "install"
    assert parse_shim("pacman", ["-Syu", "firefox"]).action == "install"
    assert parse_shim("pacman", ["-Ss", "fire"]).action == "search"
    assert parse_shim("pacman", ["-Rns", "firefox"]).action == "remove"


def test_installing_a_downloaded_deb_with_apt():
    r = parse_shim("apt", ["install", "./Downloads/code_1.95_amd64.deb"])
    assert r.file == "./Downloads/code_1.95_amd64.deb" and r.kind == "deb" and r.names == []


def test_file_kinds_and_names():
    assert file_kind("x.AppImage") == "appimage"
    assert file_kind("x.tar.xz") == "archive"
    assert file_kind("notes.txt") == ""
    assert name_from_file("/home/a/Downloads/vlc_3.0.21-1_amd64.deb") == "vlc"
    assert name_from_file("frob-1.0.tar.gz") == "frob"
    assert name_from_file("Obsidian-1.6.7.AppImage") == "obsidian"
    assert name_from_file("foo-bar-linux-x86_64.tar.xz") == "foo-bar"
    assert name_from_file("installer.run") == "installer"


def test_terminal_text_points_to_the_tulsios_way():
    text = terminal_text(parse_shim("apt", ["install", "vlc"]))
    assert "does not install software with apt" in text
    assert "tulsi install vlc" in text


def test_terminal_text_offers_the_home_system():
    """ADR 0064: with tulsi-home installed, other systems' install commands also
    point to installing it just for the person, from Arch Linux or the AUR."""
    text = terminal_text(parse_shim("pacman", ["-S", "neofetch"]), home=True)
    assert "  tulsi home install neofetch\n" in text + "\n"
    text = terminal_text(parse_shim("apt", ["install", "vlc"]), home=True)
    assert "tulsi home install vlc   # Arch's names can differ" in text
    assert "tulsi home" not in terminal_text(parse_shim("apt", ["install", "vlc"]), home=False)
    # Language installers' names aren't Arch's.
    assert "tulsi home" not in terminal_text(parse_shim("pip", ["install", "requests"]), home=True)


def test_shim_hands_the_command_to_the_window(monkeypatch, capsys):
    """The shim opens the window in a new process; the tool and command must reach it."""
    import subprocess

    import ocimum_software_center.adopt as adopt

    launched = []
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **_kw: launched.append(cmd))
    assert adopt.main(["shim", "apt", "install", "-y", "hello"]) == 1
    (cmd,) = launched
    seen = []
    monkeypatch.setattr(adopt, "run_gui", lambda req: seen.append(req) or 0)
    assert adopt.main(cmd[1:]) == 0
    (req,) = seen
    assert (req.tool, req.command, req.names) == ("apt", "apt install -y hello", ["hello"])
    assert "I tried to install it with: apt install -y hello" in assistant_prompt(req)


def test_language_installers():
    r = parse_shim("pip", ["install", "--user", "requests[socks]>=2", "-r", "reqs.txt", "Flask"])
    assert (r.action, r.names) == ("install", ["requests", "Flask"])
    assert parse_shim("pip3", ["install", "./local-dir"]).names == []
    assert parse_shim("pipx", ["install", "black==24.1"]).names == ["black"]
    assert parse_shim("npm", ["install", "-g", "@scope/tool@2", "prettier@3"]).names == [
        "@scope/tool", "prettier"]
    # npm install in a project is not a system install.
    assert parse_shim("npm", ["install", "left-pad"]).action == "other"
    assert parse_shim("npm", ["i", "--global", "x"]).action == "install"
    assert parse_shim("cargo", ["install", "--git", "https://x/y", "ripgrep"]).names == ["ripgrep"]
    assert parse_shim("go", ["install", "golang.org/x/tools/gopls@latest"]).names == ["gopls"]
    assert parse_shim("go", ["install", "github.com/x/tool/v2@v2.1"]).names == ["tool"]
    assert parse_shim("gem", ["install", "rails"]).names == ["rails"]
    r = parse_shim("flatpak", ["install", "--user", "flathub", "org.videolan.VLC"])
    assert (r.action, r.names) == ("install", ["vlc"])
    r = parse_shim("flatpak", ["install", "./spotify.flatpakref"])
    assert (r.file, r.kind) == ("./spotify.flatpakref", "flatpakref")


def test_match_hint_uses_what_the_file_says():
    req = Request("install", [], file="/home/a/download.deb", kind="deb")
    info = {"kind": "deb", "name": "frob", "programs": ["frob", "frobctl"], "provides": ["x"]}
    assert match_hint(req, info) == {
        "names": ["frob"], "programs": ["frob", "frobctl"], "provides": ["x"], "tool": ""}
    # Without an inspection: the name from the file name.
    assert match_hint(req)["names"] == ["download"]
    binary = Request("install", ["tool"], file="/opt/x/tool-bin", kind="binary")
    assert match_hint(binary)["programs"] == ["tool-bin"]


def test_terminal_text_lists_matches():
    req = parse_shim("apt", ["install", "python3-requests", "openssh-server"])
    candidates = [
        {"kind": "package", "attr": "python3Packages.requests",
         "reason": "`python3-requests` is a Python package"},
        {"kind": "service", "name": "openssh", "enabled": False,
         "reason": "`openssh-server` is the openssh service on TulsiOS"},
    ]
    text = terminal_text(req, candidates, looked_up=True)
    assert "tulsi install python3Packages.requests" in text
    assert "tulsi service enable openssh" in text
    # When tulsid could not be asked, say so instead of pretending nothing matched.
    assert "could not be asked" in terminal_text(req, None, looked_up=True)


def test_assistant_prompt_carries_the_file_in_the_store():
    req = Request("install", [], tool="", file="/home/a/frob-1.0.tar.gz", kind="archive")
    prompt = assistant_prompt(req, store_path="/nix/store/abc-frob-1.0.tar.gz",
                              file_hash="sha256-xyz")
    assert '"frob"' in prompt and "requireFile" in prompt and "sha256-xyz" in prompt


def test_terminal_text_for_a_downloaded_deb():
    """ADR 0064 milestone 3: `apt install ./x.deb` can go in the home system as it is."""
    req = parse_shim("apt", ["install", "./Downloads/my app_1.0_amd64.deb"])
    text = terminal_text(req, home=True)
    assert "  tulsi home install './Downloads/my app_1.0_amd64.deb'" in text, text
    assert "tulsi home" not in terminal_text(req, home=False)
