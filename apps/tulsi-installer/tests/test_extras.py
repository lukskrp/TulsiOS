"""The installer's Extra software page stays in one piece (ADR 0047).

The ticked ids (render.EXTRAS), the online check's names (ONLINE_EXTRAS), the
Calamares page (packagechooser-extras.conf) and the cache manifests
(nix/lib/extras-closures.nix) all list the same extras; every item shows its
download size. Pure file checks: no network, no builds.
"""

import ast
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[3]
CONF = ROOT / "installer/calamares/config/modules/packagechooser-extras.conf"
ONLINE = ROOT / "installer/calamares/modules/tulsios-online/main.py"
CLOSURES = ROOT / "nix/lib/extras-closures.nix"

# The package's own build (nix/packages/tulsi-installer.nix) has only this app's
# folder, not the rest of the repository: run these from a checkout
# (`pytest apps/tulsi-installer/tests/test_extras.py`).
pytestmark = pytest.mark.skipif(
    not all(p.exists() for p in (CONF, ONLINE, CLOSURES)),
    reason="needs the whole TulsiOS repository",
)


def conf_ids():
    return re.findall(r"^    - id: ([\w-]+)", CONF.read_text(), re.MULTILINE)


def online_keys():
    tree = ast.parse(ONLINE.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "ONLINE_EXTRAS":
            return set(ast.literal_eval(node.value))
    raise AssertionError("ONLINE_EXTRAS not found")


def closure_ids():
    text = CLOSURES.read_text()
    block = text.split("roots = {", 1)[1].split("};", 1)[0]
    return set(re.findall(r"^\s{4}([\w-]+) = \[", block, re.MULTILINE))


def test_extra_ids_match_everywhere():
    from tulsi_installer import render

    ids = list(render.EXTRAS)
    assert conf_ids() == ids, (conf_ids(), ids)
    assert online_keys() == set(ids), online_keys()
    assert closure_ids() == set(ids), closure_ids()
    assert set(render.PACKAGE_EXTRAS) <= set(ids), render.PACKAGE_EXTRAS


def test_every_extra_shows_its_download_size():
    text = CONF.read_text()
    for extra in conf_ids():
        block = re.search(
            r"    - id: {}\n.*?(?=^    - id: |\Z)".format(re.escape(extra)), text,
            re.MULTILINE | re.DOTALL,
        ).group(0)
        m = re.search(r"\(download: about ([^)]*)\)", block)
        assert m, extra
