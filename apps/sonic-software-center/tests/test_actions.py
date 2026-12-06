"""org.gtk.Actions: the same names and parameters as the GTK Gtk.Application."""

import pytest

from sonic_software_center import actions
from sonic_software_center.app import requested


def test_parameters():
    assert actions.parameter("install", ["cowsay"]) == "cowsay"
    assert actions.parameter("undo", []) is None
    for name, params in (("install", []), ("install", [1]), ("nope", []), ("search", ["a", "b"])):
        with pytest.raises(ValueError):
            actions.parameter(name, params)


def test_every_gtk_action_is_known():
    # app.py of the GTK version (ocimum_software_center): keep these in step.
    gtk = {"install", "remove", "service", "add-extension", "apply-ops", "install-file", "search",
           "show-page", "undo", "undo-change", "history", "upgrade", "quit"}
    assert set(actions.ACTIONS) == gtk


def test_plain_variants():
    assert actions.variants(["ai"]) == ["ai"]
    assert actions.variants(None) == []


def test_command_line():
    assert requested(["x", "--page", "ai"]) == ("show-page", "ai")
    assert requested(["x", "--history"]) == ("history", None)
    assert requested(["x", "--upgrade"]) == ("upgrade", None)
    assert requested(["x"]) is None
