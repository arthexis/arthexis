from datetime import datetime, timedelta, timezone
from itertools import combinations
from math import hypot

import pytest
from django.template.loader import render_to_string

from apps.demand.quadrant_layout import Bubble, Region, pack_bubbles
from apps.demand.tetradic_focus import (
    FocusSelection,
    VisibilityEvidence,
    public_focus_context,
)

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


@pytest.mark.parametrize("count", [1, 2, 3, 4, 7, 12])
def test_packing_is_order_independent_and_inside_region(count):
    region = Region(58, 70, 234, 112)
    bubbles = [Bubble(str(i), 1 + i * 8) for i in range(count)]
    markers = pack_bubbles(bubbles, region)
    assert markers == pack_bubbles(list(reversed(bubbles)), region)
    assert len(markers) == count
    for marker in markers.values():
        x, y, r = marker["cx"], marker["cy"], marker["radius"]
        assert region.left <= x - r <= x + r <= region.left + region.width
        assert region.top <= y - r <= y + r <= region.top + region.height
    for a, b in combinations(markers.values(), 2):
        assert hypot(a["cx"] - b["cx"], a["cy"] - b["cy"]) >= a["radius"] + b["radius"]


def test_packing_rejects_invalid_and_overcrowded_inputs():
    region = Region(0, 0, 100, 100)
    assert pack_bubbles([], region) == {}
    with pytest.raises(ValueError):
        pack_bubbles([Bubble("same"), Bubble("same")], region)
    with pytest.raises(ValueError):
        pack_bubbles([Bubble("invalid", 0)], region)
    with pytest.raises(ValueError):
        pack_bubbles([Bubble("a")], Region(0, 0, 10, 10))
    with pytest.raises(ValueError):
        pack_bubbles([], Region(float("nan"), 0, 10, 10))


def _evidence(i, name, visibility="public", observed_at=NOW, archived=False):
    return VisibilityEvidence(i, name, visibility, observed_at, archived)


def test_public_focus_uses_only_exact_fresh_approved_public_repositories():
    selected = [
        FocusSelection(1, "example/active", "daga"),
        FocusSelection(2, "example/private", "hilo"),
        FocusSelection(3, "example/unknown", "velo"),
        FocusSelection(4, "example/stale", "copa"),
        FocusSelection(5, "example/renamed", "copa"),
        FocusSelection(6, "example/archived", "copa"),
        FocusSelection(7, "example/future", "copa"),
        FocusSelection(8, "example/ambiguous", "copa"),
    ]
    evidence = [
        _evidence(1, "example/active"),
        _evidence(2, "example/private", "private"),
        _evidence(4, "example/stale", observed_at=NOW - timedelta(hours=2)),
        _evidence(5, "example/new-name"),
        _evidence(6, "example/archived", archived=True),
        _evidence(7, "example/future", observed_at=NOW + timedelta(seconds=1)),
        _evidence(8, "example/ambiguous"),
        _evidence(8, "example/ambiguous", "private"),
        _evidence(9, "example/not-selected"),
    ]
    context = public_focus_context(selected, evidence, now=NOW)
    assert set(context) == {"map_label", "regions", "region_labels", "points"}
    assert {r["label"] for r in context["region_labels"]} == {"♠", "♣", "♦", "♥"}
    assert [p["label"] for p in context["points"]] == ["active"]
    assert context["points"][0]["cx"] > 300
    html = render_to_string("demand/components/quadrant_map.html", context)
    assert "https://github.com/example/active" in html
    assert 'textLength=' in html
    assert 'fill-opacity=".12"' in html
    for name in ("private", "unknown", "stale", "renamed", "new-name",
                 "archived", "future", "ambiguous", "not-selected"):
        assert "example/" + name not in html


@pytest.mark.parametrize("name", ["example/..", "example/.", "x/a/b", "https://evil.test"])
def test_public_focus_rejects_invalid_link_components(name):
    with pytest.raises(ValueError):
        public_focus_context([FocusSelection(1, name, "daga")], [], now=NOW)


def test_empty_focus_and_duplicate_selection():
    assert public_focus_context([], [], now=NOW)["points"] == []
    with pytest.raises(ValueError):
        public_focus_context(
            [FocusSelection(1, "example/a", "daga"), FocusSelection(2, "example/A", "copa")],
            [], now=NOW,
        )
