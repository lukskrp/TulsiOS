"""The home system in the Software Center (ADR 0064), without GTK or tulsi-home."""

import json

from ocimum_software_center import home_model as hm
from ocimum_software_center.wizard import home_option

PLAN = {
    "targets": ["app"],
    "repo": [],
    "dependencies": ["gtk3", "qt6-base"],
    "buildTools": ["base-devel", "git"],
    "update": False,
    "builds": [
        {"base": "libfoo", "from": "aur", "explicit": [], "commit": "a" * 40, "pkgbuild": "pkgname=libfoo"},
        {"base": "app", "from": "aur", "explicit": ["app"], "commit": "b" * 40, "pkgbuild": "pkgname=app"},
        {"base": "mine", "from": "folder", "explicit": ["mine"], "commit": "", "pkgbuild": "pkgname=mine"},
    ],
}


def test_list_and_search():
    rows = hm.parse_list(json.dumps({"packages": [
        {"name": "neofetch", "version": "7.1.0-2", "from": "aur",
         "exports": {"desktop": [], "bin": ["neofetch"]}},
        {"name": "gimp", "version": "3.0-1", "from": "arch",
         "exports": {"desktop": ["tulsi-home-gimp.desktop"], "bin": ["gimp"]}}]}))
    assert [(r.name, r.where, r.commands) for r in rows] == [
        ("neofetch", "the AUR", ["neofetch"]), ("gimp", "Arch Linux", ["gimp"])]
    found = hm.parse_search(json.dumps({
        "arch": [{"name": "fastfetch", "version": "2.7", "repo": "extra"}],
        "aur": [{"name": "neofetch", "version": "7.1", "votes": 44, "outOfDate": True}]}))
    # Arch's (signed and checked by Arch) first.
    assert [r["name"] for r in found] == ["fastfetch", "neofetch"]
    assert hm.describe(found[0]) == "Arch Linux (extra)"
    assert hm.describe(found[1]) == "the AUR (44 votes, flagged out of date)"


def test_only_the_aurs_pkgbuilds_are_reviewed_and_exactly_those_built():
    assert [b["base"] for b in hm.needs_review(PLAN)] == ["libfoo", "app"]
    argv = hm.run_command(PLAN, prog="/bin/tulsi-home")
    assert argv == ["/bin/tulsi-home", "install", "app", f"--reviewed=libfoo@{'a' * 40},app@{'b' * 40}"]
    update = dict(PLAN, update=True, targets=[])
    assert hm.run_command(update, prog="th")[:2] == ["th", "update"]
    assert hm.run_command({"targets": ["figlet"], "repo": ["figlet"], "builds": []}, prog="th") == \
        ["th", "install", "figlet"]


def test_summary_says_what_will_happen():
    text = hm.summary(PLAN)
    assert "Built from the AUR: app (and libfoo, which it needs)." in text
    assert "Built from your PKGBUILD: mine." in text
    assert "Plus 2 packages from Arch Linux they need." in text
    assert hm.BUILD_TOOLS in text
    assert hm.summary({"repo": ["figlet"], "builds": []}) == "From Arch Linux: figlet."


def test_generations_and_check():
    kind, gens = hm.parse_generations(json.dumps({"kind": "btrfs", "generations": [
        {"n": 1, "time": 0, "before": "install figlet"}]}))
    assert kind == "btrfs" and gens[0]["before"] == "install figlet"
    assert hm.parse_check(json.dumps({"repo": ["glibc"], "aur": ["neofetch"]})) == ["glibc", "neofetch"]


def test_the_wizards_home_choice():
    assert home_option(None, False) == ("Looking in Arch Linux and the AUR…", False)
    assert home_option([], False)[1] is False
    text, usable = home_option([{"name": "google-chrome", "version": "131-1", "from": "aur",
                                 "votes": 2000, "description": "The browser"}], True)
    assert usable
    assert text.startswith("The AUR (2000 votes) has google-chrome 131-1: The browser.")
    assert "doesn't check it" in text and "not the file you downloaded" in text
    text, _ = home_option([{"name": "figlet", "version": "2.2.5-6", "from": "arch"}], False)
    assert text.startswith("Arch Linux has figlet 2.2.5-6. ")


def test_home_is_a_packaging_choice(tmp_path, monkeypatch):
    from ocimum_software_center import recipe_ui

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    recipe_ui.save_packaging_default("home")
    assert recipe_ui.packaging_default() == "home"


def test_the_wizards_home_choice_for_a_deb_or_rpm():
    text, usable = home_option(None, True, package_file=True)  # no lookup needed
    assert usable and "This file, made into an Arch package" in text
    assert "install scripts aren't run" in text


def test_package_files(tmp_path):
    deb = tmp_path / "app_1.0_amd64.DEB"
    deb.write_bytes(b"!<arch>\n")
    assert hm.is_package_file(str(deb))
    assert not hm.is_package_file(str(tmp_path / "missing.rpm"))
    assert not hm.is_package_file(str(tmp_path))


def test_a_deb_in_the_plan():
    plan = {"targets": ["/home/a/Downloads/app_1.0_amd64.deb"], "repo": [], "dependencies": ["libyaml"],
            "buildTools": [], "update": False,
            "builds": [{"base": "app-deb", "from": "deb", "explicit": ["app-deb"], "commit": "",
                        "file": "/home/a/Downloads/app_1.0_amd64.deb", "missing": ["libz.so.9"]},
                       {"base": "b-rpm", "from": "rpm", "explicit": ["b-rpm"], "commit": "",
                        "missing": ["libz.so.9", "liba.so.1"]}]}
    assert hm.needs_review(plan) == []  # the file was the person's choice
    assert hm.run_command(plan, prog="th") == ["th", "install", "/home/a/Downloads/app_1.0_amd64.deb"]
    assert hm.missing(plan) == ["liba.so.1", "libz.so.9"]
    text = hm.summary(plan)
    assert "Made into an Arch package from app_1.0_amd64.deb (app-deb)" in text, text
    assert "Plus 1 package from Arch Linux" in text
