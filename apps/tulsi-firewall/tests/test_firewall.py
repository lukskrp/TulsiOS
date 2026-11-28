import argparse

import pytest

# These tests need no display; the prompt's module only imports GTK.

from tulsi_firewall import cli, config, known

BASE = """{ config, lib, pkgs, ... }:
{
  networking.hostName = "tulsi";
  # Your own line.
  services.openssh.enable = false;
}
"""


def test_no_rules_no_block():
    assert config.render(config.Settings()) == []
    assert config.with_settings(BASE, config.Settings()) == BASE


def test_rules_round_trip_and_keep_the_rest():
    s = config.Settings(rules=(
        config.Rule(name='Game "server"', port=27015, protocol="udp", profiles=("home", "public")),
        config.Rule(name="SSH", service="ssh"),
    ))
    text = config.with_settings(BASE, s)
    assert config.BEGIN in text and config.END in text
    assert '  tulsi.firewall.allowed = [\n    { name = "Game \\"server\\""; port = 27015; protocol = "udp"; profiles = [ "home" "public" ]; }' in text
    assert 'services.openssh.enable = false;' in text and "# Your own line." in text
    assert config.parse(text) == s
    # Replacing keeps one block, in place.
    again = config.with_settings(text, config.add(s, config.Rule(name="Web", port=8080)))
    assert again.count(config.BEGIN) == 1
    assert len(config.parse(again).rules) == 3
    # Removing everything removes the block.
    empty = config.with_settings(again, config.Settings())
    assert config.BEGIN not in empty
    assert empty.strip() == BASE.strip()


def test_off_is_written_and_read():
    text = config.with_settings(BASE, config.Settings(active=False))
    assert "tulsi.firewall.active = false;" in text
    assert config.parse(text).active is False
    assert config.parse(BASE).active is True


def test_rules_are_checked():
    with pytest.raises(ValueError):
        config.Rule(name="x")  # neither port nor service
    with pytest.raises(ValueError):
        config.Rule(name="x", port=80, service="http")
    with pytest.raises(ValueError):
        config.Rule(name="x", port=70000)
    with pytest.raises(ValueError):
        config.Rule(name="x", port=80, profiles=("office",))
    with pytest.raises(ValueError):
        config.Rule(name="x", service="ssh; rm -rf /")


def test_add_replaces_and_remove_matches_name_port_or_service():
    s = config.add(config.Settings(), config.Rule(name="A", port=8080))
    s = config.add(s, config.Rule(name="B", port=8080, profiles=("public",)))
    assert [r.name for r in s.rules] == ["B"]
    s = config.add(s, config.Rule(name="SSH", service="ssh"))
    assert [r.name for r in config.remove(s, "8080").rules] == ["SSH"]
    assert [r.name for r in config.remove(s, "8080/tcp").rules] == ["SSH"]
    assert [r.name for r in config.remove(s, "ssh").rules] == ["B"]
    assert [r.name for r in config.remove(s, "SSH").rules] == ["B"]


def test_summary_for_history():
    old = config.Settings()
    new = config.add(old, config.Rule(name="Web", port=8080))
    assert config.summary(old, new) == "Firewall: allowed Web (8080/tcp, home)"
    assert config.summary(new, config.Settings(active=False)) == "Firewall: turned off, no longer allowed Web (8080/tcp)"


def test_cli_ports_and_commands():
    assert cli.parse_port("8080") == (8080, "tcp")
    assert cli.parse_port("27015/UDP") == (27015, "udp")
    for bad in ("0", "70000", "80/sctp", "http"):
        with pytest.raises(argparse.ArgumentTypeError):
            cli.parse_port(bad)
    p = cli.build_parser()
    current = config.Settings()
    new = cli.new_settings(p.parse_args(["allow", "8080", "--everywhere", "--name", "Web"]), current)
    assert new.rules == (config.Rule(name="Web", port=8080, profiles=("home", "public")),)
    new = cli.new_settings(p.parse_args(["allow-app", "kdeconnect", "--public"]), current)
    assert new.rules == (config.Rule(name="KDE Connect / GSConnect", service="kdeconnect", profiles=("public",)),)
    assert cli.new_settings(p.parse_args(["off"]), current).active is False


def test_unclassified_networks_are_public_and_asked_once():
    from tulsi_firewall import system

    assert system.profile_of_zone("") == "unset"
    assert system.profile_of_zone("home") == "home"
    assert system.profile_of_zone("public") == "public"
    assert system.profile_of_zone("trusted") == "unset"  # not one of ours: ask
    assert system.split_terse(r"u-1:Café\: Free:802-11-wireless:wlan0") == ["u-1", "Café: Free", "802-11-wireless", "wlan0"]


def test_prompt_asks_only_about_unset_networks_not_asked_before():
    gi = pytest.importorskip("gi")
    try:
        gi.require_version("Gtk", "3.0")
    except ValueError:
        pytest.skip("GTK typelib not available")
    from tulsi_firewall import prompt, system

    nets = [
        system.Network("a", "Home Wi-Fi", "802-11-wireless", "wlan0", "home"),
        system.Network("b", "Café", "802-11-wireless", "wlan0", "unset"),
        system.Network("c", "Hotel", "802-11-wireless", "wlan0", "unset"),
    ]
    assert [n.uuid for n in prompt.to_ask(nets, set())] == ["b", "c"]
    assert [n.uuid for n in prompt.to_ask(nets, {"c"})] == ["b"]


def test_known_apps_are_firewalld_service_names():
    names = [a.service for a in known.KNOWN_APPS]
    assert len(names) == len(set(names))
    for a in known.KNOWN_APPS:
        config.Rule(name=a.name, service=a.service)  # valid as a rule
