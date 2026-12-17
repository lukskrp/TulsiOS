import json
import os
import shutil
import subprocess

import pytest

from tulsi_installer import render
from tulsi_installer.render import Choices, InvalidChoice, User


def choices(**kw):
    base = dict(desktop="dwm", hostname="box", users=[User("alice", "Alice A")], state_version="26.05")
    base.update(kw)
    return Choices(**base)


def nix_parses(text, tmp_path):
    """nix-instantiate --parse, when Nix is around (it is in the package's checks)."""
    if shutil.which("nix-instantiate") is None:
        pytest.skip("nix-instantiate not available")
    env = dict(os.environ, NIX_STATE_DIR=str(tmp_path / "state"), NIX_STORE_DIR=str(tmp_path / "store"))
    f = tmp_path / "x.nix"
    f.write_text(text)
    subprocess.run(["nix-instantiate", "--parse", str(f)], check=True, capture_output=True, env=env)


def test_uefi_dwm_configuration(tmp_path):
    text = render.configuration_nix(
        choices(timezone="Europe/Stockholm", locale="sv_SE.UTF-8", keyboard_layout="se", console_keymap="sv-latin1")
    )
    assert 'tulsi.desktop.session = "dwm";' in text
    assert "boot.loader.systemd-boot.enable = true;" in text
    assert 'networking.hostName = "box";' in text
    assert 'time.timeZone = "Europe/Stockholm";' in text
    assert 'services.xserver.xkb.layout = "se";' in text
    assert 'console.keyMap = "sv-latin1";' in text
    assert 'users.users."alice" = {' in text and 'description = "Alice A";' in text
    assert 'system.stateVersion = "26.05";' in text
    # No imports or paths: those belong to the flake (and ADR 0014 treats them as code).
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert "import" not in code and "./" not in code, code
    nix_parses(text, tmp_path)


def test_bios_grub_with_encrypted_boot(tmp_path):
    text = render.configuration_nix(
        choices(
            desktop="ocimum",
            boot="bios",
            bios_device="/dev/sda",
            root_is_btrfs=True,
            grub_crypt_mappers=["luks-1234"],
            luks_swap={"luks-swap": "abcd-12"},
        )
    )
    assert 'boot.loader.grub.device = "/dev/sda";' in text
    assert 'boot.loader.grub.fsIdentifier = "provided";' in text
    assert "boot.loader.grub.enableCryptodisk = true;" in text
    assert 'boot.initrd.luks.devices."luks-1234".keyFile = "/boot/crypto_keyfile.bin";' in text
    assert 'boot.initrd.luks.devices."luks-swap".device = "/dev/disk/by-uuid/abcd-12";' in text
    nix_parses(text, tmp_path)


def test_strings_are_escaped(tmp_path):
    text = render.configuration_nix(choices(users=[User("bob", 'Bob "${builtins.abort 1}" \\')]))
    assert r'description = "Bob \"\${builtins.abort 1}\" \\";' in text
    nix_parses(text, tmp_path)


@pytest.mark.parametrize(
    "kw",
    [
        dict(desktop="gnome"),
        dict(hostname="bad host"),
        dict(hostname="x;rm"),
        dict(users=[]),
        dict(users=[User("root")]),
        dict(users=[User("Alice")]),
        dict(users=[User("a"), User("a")]),
        dict(state_version="unstable"),
        dict(boot="bios"),
        dict(boot="bios", bios_device="/dev/sda; true"),
        dict(timezone='Europe/"x"'),
        dict(locale="en_US.UTF-8\n"),
        dict(extra_locale={"LANG": "C"}),
        dict(keyboard_layout='se"'),
        dict(autologin="mallory"),
        dict(grub_crypt_mappers=["luks-1"]),  # needs boot = bios
    ],
)
def test_invalid_choices_are_refused(kw):
    with pytest.raises(InvalidChoice):
        render.configuration_nix(choices(**kw))


def test_extra_locale_only_when_different():
    text = render.configuration_nix(
        choices(locale="en_US.UTF-8", extra_locale={"LC_TIME": "sv_SE.UTF-8", "LC_PAPER": "en_US.UTF-8"})
    )
    assert 'LC_TIME = "sv_SE.UTF-8";' in text
    assert "LC_PAPER" not in text


def test_flake_from_the_shared_template(tmp_path):
    template = os.environ.get("TULSI_FLAKE_TEMPLATE")
    if not template:
        pytest.skip("TULSI_FLAKE_TEMPLATE not set")
    text = render.flake_nix(open(template).read(), "github:lukskrp/TulsiOS/stable", "box")
    assert 'inputs.tulsi.url = "github:lukskrp/TulsiOS/stable";' in text
    assert 'nixosConfigurations."box"' in text
    assert '"${tulsi}/nix/hosts/desktop"' in text
    assert "hardware-configuration.nix" in text
    nix_parses(text, tmp_path)


def test_unknown_placeholder_is_an_error():
    with pytest.raises(InvalidChoice):
        render.flake_nix("@tulsiUrl@ @surprise@", "/s", "h")


# TulsiOS's own flake.lock, shaped as it is: Starah's nixpkgs follows the root's.
SOURCE_LOCK = {
    "nodes": {
        "nixpkgs": {
            "locked": {"narHash": "sha256-N", "owner": "lukskrp", "repo": "tulsipkgs", "rev": "1" * 40, "type": "github"},
            "original": {"owner": "lukskrp", "ref": "tulsi-unstable", "repo": "tulsipkgs", "type": "github"},
        },
        "root": {"inputs": {"nixpkgs": "nixpkgs", "starah": "starah"}},
        "starah": {
            "inputs": {"nixpkgs": ["nixpkgs"]},
            "locked": {"narHash": "sha256-S", "owner": "lukskrp", "repo": "starah", "rev": "2" * 40, "type": "github"},
            "original": {"owner": "lukskrp", "repo": "starah", "type": "github"},
        },
    },
    "root": "root",
    "version": 7,
}


def test_flake_lock_pins_the_carried_source_to_the_release_branch():
    lock = json.loads(
        render.flake_lock(SOURCE_LOCK, "github:lukskrp/TulsiOS/stable", "a" * 40, "sha256-T", 1795124079)
    )
    nodes = lock["nodes"]
    assert lock["root"] == "root" and lock["version"] == 7
    assert nodes["root"] == {"inputs": {"tulsi": "tulsi"}}
    assert nodes["tulsi"]["locked"] == {
        "lastModified": 1795124079,
        "narHash": "sha256-T",
        "owner": "lukskrp",
        "repo": "TulsiOS",
        "rev": "a" * 40,
        "type": "github",
    }
    assert nodes["tulsi"]["original"] == {"owner": "lukskrp", "ref": "stable", "repo": "TulsiOS", "type": "github"}
    # TulsiOS's inputs come along, and follows paths now start at `tulsi`.
    assert nodes["tulsi"]["inputs"] == {"nixpkgs": "tulsi-nixpkgs", "starah": "tulsi-starah"}
    assert nodes["tulsi-nixpkgs"]["locked"]["narHash"] == "sha256-N"
    assert nodes["tulsi-starah"]["inputs"] == {"nixpkgs": ["tulsi", "nixpkgs"]}
    # Every node a lock refers to exists: Nix would otherwise rewrite the lock.
    for node in nodes.values():
        for ref in node.get("inputs", {}).values():
            if isinstance(ref, str):
                assert ref in nodes


@pytest.mark.parametrize(
    "upstream,rev,nar",
    [
        ("path:/nix/store/x", "a" * 40, "sha256-T"),
        ("github:lukskrp/TulsiOS", "a" * 40, "sha256-T"),
        ("github:lukskrp/TulsiOS/stable", "dirty", "sha256-T"),
        ("github:lukskrp/TulsiOS/stable", "a" * 40, "md5-x"),
    ],
)
def test_flake_lock_rejects_bad_input(upstream, rev, nar):
    with pytest.raises(InvalidChoice):
        render.flake_lock(SOURCE_LOCK, upstream, rev, nar, 1)


def test_btrfs_subvolumes_fixed():
    # As nixos-generate-config writes it.
    hw = """
  fileSystems."/" =
    { device = "/dev/disk/by-uuid/1";
      fsType = "btrfs";
    };

  fileSystems."/home" =
    { device = "/dev/disk/by-uuid/1";
      fsType = "btrfs";
      options = [ "subvol=/home" ];
    };

  fileSystems."/nix" =
    { device = "/dev/disk/by-uuid/1";
      fsType = "btrfs";
      options = [ "subvol=/nix" "compress=zstd" ];
    };
"""
    out = render.fix_btrfs_subvolumes(hw)
    assert '[ "subvol=home" ]' in out, out
    assert '[ "subvol=nix" "compress=zstd" ]' in out, out
    assert out.count("subvol=") == 2


def test_unfree_kernel_modules_dropped():
    hw = "  boot.extraModulePackages = [ config.boot.kernelPackages.broadcom_sta config.boot.kernelPackages.v4l2loopback ];\n"
    assert render.extra_module_packages(hw) == ["broadcom_sta", "v4l2loopback"]
    out = render.drop_extra_module_packages(hw, ["broadcom_sta"])
    assert out == "  boot.extraModulePackages = [ config.boot.kernelPackages.v4l2loopback ];\n"
    assert "[ ];" in render.drop_extra_module_packages(hw, ["broadcom_sta", "v4l2loopback"])


KBD = """# Generated
us	us	pc105	-	terminate:ctrl_alt_bksp
sv-latin1	se	pc105	-	terminate:ctrl_alt_bksp
de-latin1-nodeadkeys	de	pc105	nodeadkeys	terminate:ctrl_alt_bksp
de	de	pc105	-	terminate:ctrl_alt_bksp
"""


def test_console_keymap_from_layout():
    assert render.console_keymap_for("se", None, KBD) == "sv-latin1"
    assert render.console_keymap_for("de", "nodeadkeys", KBD) == "de-latin1-nodeadkeys"
    assert render.console_keymap_for("us", None, KBD) is None
    assert render.console_keymap_for("xx", None, KBD) is None


def test_sonic_is_a_desktop(tmp_path):
    text = render.configuration_nix(choices(desktop="sonic"))
    assert 'tulsi.desktop.session = "sonic";' in text


def test_codecs_and_microsoft_fonts_are_settings(tmp_path):
    text = render.configuration_nix(choices())
    assert "tulsi.codecs.enable = true;" in text
    assert "allowUnfree" not in text and "microsoft" not in text
    text = render.configuration_nix(choices(codecs=False, extras=["msfonts", "libreoffice"]))
    assert "tulsi.codecs.enable" not in text
    assert "tulsi.fonts.microsoft.enable = true;" in text
    assert "nixpkgs.config.allowUnfree = true;" in text
    nix_parses(text, tmp_path)
    # The fonts are a setting, not a package.
    initial = '{"version": 1, "packages": ["firefox"]}'
    state = json.loads(render.initial_state(initial, ["msfonts", "libreoffice"]))
    assert state["packages"] == ["firefox", "libreoffice"]
    # Lutris without its bundled Steam (unfree).
    assert json.loads(render.initial_state(initial, ["lutris"]))["packages"] == ["firefox", "lutris-free"]


def test_zram_only_when_chosen(tmp_path):
    assert "zram" not in render.configuration_nix(choices())
    text = render.configuration_nix(choices(zram=True))
    assert "tulsi.memory.zram.enable = true;" in text
    nix_parses(text, tmp_path)


def test_vlc_is_a_setting_that_makes_it_the_player(tmp_path):
    text = render.configuration_nix(choices(codecs=False, extras=["vlc"]))
    assert "tulsi.defaultApps.vlc.enable = true;" in text
    assert "allowUnfree" not in text  # VLC is free software
    nix_parses(text, tmp_path)
    assert "defaultApps" not in render.configuration_nix(choices())
    initial = '{"version": 1, "packages": ["firefox"]}'
    assert json.loads(render.initial_state(initial, ["vlc"]))["packages"] == ["firefox"]


def test_lunduke_video_is_a_setting_too(tmp_path):
    text = render.configuration_nix(choices(extras=["lunduke-video"]))
    assert "tulsi.defaultApps.lundukeVideo.enable = true;" in text
    nix_parses(text, tmp_path)
    initial = '{"version": 1, "packages": []}'
    assert json.loads(render.initial_state(initial, ["lunduke-video"]))["packages"] == []


def test_appearance(tmp_path):
    # Dark unless the installer's sidebar switch said light (ADR 0069).
    text = render.configuration_nix(choices())
    assert 'tulsi.appearance = "dark";' in text
    nix_parses(text, tmp_path)
    text = render.configuration_nix(choices(appearance="light"))
    assert 'tulsi.appearance = "light";' in text and "Light, as the installer looked" in text
    nix_parses(text, tmp_path)
    with pytest.raises(InvalidChoice):
        render.validate(choices(appearance="purple"))


def test_one_toolkit_family(tmp_path):
    assert "tulsi.toolkit" not in render.configuration_nix(choices())
    text = render.configuration_nix(choices(one_toolkit=True))
    assert "tulsi.toolkit.only = true;" in text and "GTK only, nothing with Qt" in text
    nix_parses(text, tmp_path)
    assert render.toolkit_extras(["vlc"], "ocimum", True) == ["lunduke-video"]
    assert render.toolkit_extras(["vlc", "lunduke-video"], "dwm", True) == ["lunduke-video"]
    assert render.toolkit_extras(["vlc", "gimp"], "ocimum", False) == ["vlc", "gimp"]
    # SonicDE uses both toolkits (ADR 0067): "GTK only" changes nothing there, and
    # the module refuses tulsi.toolkit.only with it, so it never reaches the file.
    assert not render.gtk_only("sonic", True) and render.gtk_only("dwm", True)
    assert render.toolkit_extras(["vlc", "gimp", "lutris"], "sonic", True) == ["vlc", "gimp", "lutris"]
    with pytest.raises(InvalidChoice):
        render.validate(choices(desktop="sonic", one_toolkit=True))


def test_extras_are_known_and_go_into_the_initial_state():
    with pytest.raises(InvalidChoice):
        render.validate(choices(extras=["steam"]))
    render.validate(choices(extras=["libreoffice"]))
    initial = '{"version": 1, "packages": ["firefox"], "services": {}}'
    state = json.loads(render.initial_state(initial, ["libreoffice"]))
    assert state["packages"] == ["firefox", "libreoffice"]
    assert state["services"] == {}
    # GIMP is a package (gimp) in the initial state, with PhotoGIMP baked in.
    render.validate(choices(extras=["gimp"]))
    assert json.loads(render.initial_state(initial, ["gimp"]))["packages"] == ["firefox", "gimp"]
    # Xournal++ is a package too (its attribute is xournalpp).
    render.validate(choices(extras=["xournal"]))
    assert json.loads(render.initial_state(initial, ["xournal"]))["packages"] == ["firefox", "xournalpp"]
    # Solitaire, the one game, is AisleRiot.
    render.validate(choices(extras=["solitaire"]))
    assert json.loads(render.initial_state(initial, ["solitaire"]))["packages"] == ["firefox", "aisleriot"]
    # Nothing ticked: the initial state as it is; ticked twice: once.
    assert json.loads(render.initial_state(initial, []))["packages"] == ["firefox"]
    assert json.loads(render.initial_state(initial, ["libreoffice", "libreoffice"]))["packages"] == [
        "firefox", "libreoffice"]


@pytest.mark.parametrize("desktop,family", [
    ("ocimum", "gtk"),
    ("hyprland", "gtk"),
    ("cosmic", "gtk"),
    ("kde", "qt"),
    ("sonic", "qt"),
    ("dwm", "gtk"),
])
def test_wayland_desktops_render(desktop, family):
    assert render.toolkit_family(desktop) == family
    c = Choices(desktop=desktop, hostname="box", users=[User("alice")], state_version="25.05")
    cfg = render.configuration_nix(c)
    assert f'tulsi.desktop.session = "{desktop}";' in cfg
