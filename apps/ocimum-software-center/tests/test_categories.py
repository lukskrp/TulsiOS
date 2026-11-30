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
