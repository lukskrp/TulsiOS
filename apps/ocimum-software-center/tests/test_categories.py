import json

from ocimum_software_center import categories, featured


def test_categories_load_and_are_well_formed():
    cats = categories.load()
    ids = [c.id for c in cats]
    assert len(ids) == len(set(ids)) and len(ids) >= 8
    for c in cats:
        assert c.page == f"cat-{c.id}"
        assert c.title and c.icon and c.apps
        attrs = [a.attr for a in c.apps]
        assert len(attrs) == len(set(attrs)), f"{c.id} lists an app twice"
        for a in c.apps:
            assert a.name and a.blurb.endswith("."), a.attr


def test_featured_apps_have_a_category():
    """Every app Featured recommends can also be found by browsing."""
    in_categories = set(categories.attrs(categories.load()))
    missing = set(featured.attrs(featured.load())) - in_categories
    assert not missing, f"featured but in no category: {sorted(missing)}"


def test_load_keeps_order_and_defaults():
    text = json.dumps({"categories": [{"id": "x", "title": "X", "apps": [
        {"attr": "b", "name": "B", "blurb": "b."},
        {"attr": "a", "name": "A", "blurb": "a."},
    ]}]})
    [c] = categories.load(text)
    assert [a.attr for a in c.apps] == ["b", "a"]
    assert c.icon == "applications-other" and c.intro == ""


def test_needs_variants_and_unfree():
    """ADR 0053/0054: what an engine needs, its graphics builds, the Unfree category."""
    text = json.dumps({"categories": [
        {"id": "ai", "title": "AI", "apps": [
            {"attr": "eng", "name": "Eng", "blurb": "e.", "needs": "A card",
             "variants": {"nvidia": "eng-cuda", "amd": "eng-rocm"}},
            {"attr": "plain", "name": "Plain", "blurb": "p."},
        ]},
        {"id": "unfree", "title": "Unfree", "unfree": True, "apps": [
            {"attr": "prop", "name": "Prop", "blurb": "p."},
        ]},
    ]})
    ai, unfree = categories.load(text)
    eng, plain = ai.apps
    assert eng.needs == "A card" and plain.needs == "" and plain.variants == {}
    assert eng.attr_for("nvidia") == "eng-cuda"
    assert eng.attr_for("amd") == "eng-rocm"
    assert eng.attr_for("other-gpu") == "eng" and eng.attr_for("") == "eng"
    assert not ai.unfree and unfree.unfree
    assert categories.attrs([ai]) == ["eng", "eng-cuda", "eng-rocm", "plain"]


def test_unknown_graphics_is_refused():
    text = json.dumps({"categories": [{"id": "x", "title": "X", "apps": [
        {"attr": "e", "name": "E", "blurb": "e.", "variants": {"intel-arc": "e-sycl"}},
    ]}]})
    try:
        categories.load(text)
    except ValueError as error:
        assert "intel-arc" in str(error)
    else:
        raise AssertionError("an unknown graphics kind was accepted")


def test_local_ai_and_unfree_categories():
    cats = {c.id: c for c in categories.load()}
    local = cats["local-ai"]
    assert not local.unfree
    names = {a.attr for a in local.apps}
    assert {"ollama", "llama-cpp", "strata", "basalt-llm", "radiance-llm", "unsloth-desktop"} <= names
    # The Unfree section is last, and the only unfree category.
    assert list(cats)[-1] == "unfree" and cats["unfree"].unfree
    assert [c.id for c in cats.values() if c.unfree] == ["unfree"]
    assert "iron-jarvis" in {a.attr for a in cats["unfree"].apps}


def test_paging():
    assert categories.page_count(0) == 1
    assert categories.page_count(50) == 1
    assert categories.page_count(51) == 2
    assert categories.page_label(0, 25077) == "Page 1 of 502"
    assert categories.page_label(100, 25077) == "Page 3 of 502"
    assert categories.previous_offset(30) == 0
    assert categories.previous_offset(120) == 70
    assert categories.next_offset(0, 120) == 50
    assert categories.next_offset(100, 120) is None
    assert categories.LETTERS[0] == "A" and categories.LETTERS[-1] == "Z"
