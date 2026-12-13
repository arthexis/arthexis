"""Rendering contract for the shared quadrant component."""

from xml.etree import ElementTree

from django.template.loader import render_to_string


def _render(**context):
    html = render_to_string(
        "demand/components/quadrant_map.html",
        {"map_label": "Quadrant map", "regions": {"cx": 300, "cy": 190}, **context},
    )
    return ElementTree.fromstring(html.strip())


def _point(**overrides):
    return {
        "cx": 175, "cy": 110, "radius": 32, "left": 143, "top": 78,
        "diameter": 64, "color": "#688c50", "label": "example",
        **overrides,
    }


def test_shared_map_renders_symbolic_regions_without_portfolio_metadata():
    root = _render(
        region_labels=[
            {"cx": 75, "cy": 65, "label": "♦"},
            {"cx": 525, "cy": 65, "label": "♠"},
            {"cx": 75, "cy": 325, "label": "♣"},
            {"cx": 525, "cy": 325, "label": "♥"},
        ],
        points=[_point(
            href="https://github.com/example/repo",
            label="example & repo", label_dy=".35em",
            private_note="must not render",
        )],
    )
    assert root.attrib["aria-label"] == "Quadrant map"
    assert [node.text for node in root.findall("text")] == ["♦", "♠", "♣", "♥"]
    link = root.find("a")
    assert link.attrib["href"] == "https://github.com/example/repo"
    assert link.find("text").text == "example & repo"
    assert link.find("text").attrib["dy"] == ".35em"
    assert link.find("circle/title").text == "example & repo"
    assert "must not render" not in ElementTree.tostring(root, encoding="unicode")
    assert root.find("line") is None


def test_shared_map_preserves_analytical_axes_markers_and_history():
    root = _render(
        x_label="effort (0–100)", y_label="value (0–100)",
        points=[_point(
            square=True, size_unknown=True, title="example: 25, 75",
            href="?snapshot_id=1&alternate_policy_id=&item_id=2&offset=0",
        )],
        trail_edges=[{"x1": 100, "y1": 100, "x2": 175, "y2": 110}],
        trail_points=[{"cx": 100, "cy": 100, "title": "Historical snapshot 1, policy 2"}],
    )
    assert [node.text for node in root.findall("text")] == [
        "effort (0–100)", "value (0–100)",
    ]
    assert root.find("line").attrib["x2"] == "175"
    assert root.find("circle/title").text == "Historical snapshot 1, policy 2"
    link = root.find("a")
    assert link.attrib["href"] == "?snapshot_id=1&alternate_policy_id=&item_id=2&offset=0"
    assert link.find("rect").attrib["stroke-dasharray"] == "3 2"
    assert link.find("rect/title").text == "example: 25, 75"


def test_shared_map_allows_empty_regions_and_noninteractive_markers():
    root = _render(points=[_point()])
    assert root.find("a") is None
    assert root.find("g/circle") is not None
    assert _render().find("circle") is None
