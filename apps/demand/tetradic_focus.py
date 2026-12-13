"""Tetradic current-focus presentation, independent of private portfolio models."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from .quadrant_layout import Bubble, Region, pack_bubbles

# The quadrant rotation preserves the opposite pairs of the canonical Tetrad.
# Positioning is a presentation choice, not an additional canonical meaning.
SUITS = {"velo": "♦", "daga": "♠", "hilo": "♣", "copa": "♥"}
REGIONS = {
    "velo": Region(58, 70, 234, 112),
    "daga": Region(308, 70, 234, 112),
    "hilo": Region(58, 198, 234, 112),
    "copa": Region(308, 198, 234, 112),
}
LABELS = {
    "velo": (75, 61), "daga": (525, 61),
    "hilo": (75, 333), "copa": (525, 333),
}
REPO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}", re.ASCII)
MAX_FOCUS = 12


@dataclass(frozen=True)
class FocusSelection:
    """Exact owner-approved publication selection, not a provider observation."""

    repository_id: int
    full_name: str
    polarity: str
    weight: int = 100


@dataclass(frozen=True)
class VisibilityEvidence:
    """Trusted provider evidence; absence or expiry is not public visibility."""

    repository_id: int
    full_name: str
    visibility: str
    observed_at: datetime
    archived: bool


def _valid_name(name):
    return (isinstance(name, str) and REPO_NAME.fullmatch(name)
            and name.split("/")[1] not in (".", ".."))


def public_focus_context(
    selections: list[FocusSelection],
    evidence: list[VisibilityEvidence],
    *,
    now: datetime,
    max_age: timedelta = timedelta(hours=1),
) -> dict:
    """Build only a public render context from the approved current selection.

    The caller must supply owner-governed selections and authenticated GitHub
    visibility evidence. This pure adapter does not grant publication authority,
    query GitHub or infer current work from issue counts.
    """
    if now.utcoffset() is None or not timedelta(0) < max_age <= timedelta(hours=24):
        raise ValueError("A bounded timezone-aware visibility window is required")
    if len(selections) > MAX_FOCUS:
        raise ValueError("Too many focus selections")
    ids = set()
    names = set()
    for selection in selections:
        if (type(selection.repository_id) is not int or selection.repository_id <= 0
                or not _valid_name(selection.full_name) or selection.polarity not in SUITS
                or type(selection.weight) is not int or not 1 <= selection.weight <= 100):
            raise ValueError("Invalid focus selection")
        if selection.repository_id in ids or selection.full_name.casefold() in names:
            raise ValueError("Duplicate focus selection")
        ids.add(selection.repository_id)
        names.add(selection.full_name.casefold())
    by_id = {}
    duplicates = set()
    for item in evidence:
        if item.repository_id not in ids:
            continue
        if item.repository_id in by_id:
            duplicates.add(item.repository_id)
        by_id[item.repository_id] = item

    accepted = []
    for selection in selections:
        item = by_id.get(selection.repository_id)
        if (item is None or selection.repository_id in duplicates
                or item.full_name != selection.full_name or item.visibility != "public"
                or item.archived is not False or item.observed_at.utcoffset() is None
                or not timedelta(0) <= now - item.observed_at <= max_age):
            continue
        accepted.append(selection)

    return focus_geometry(accepted)


def focus_geometry(accepted: list[FocusSelection]) -> dict:
    """Render trusted, already authorized selections without visibility decisions."""
    points = []
    for polarity, region in REGIONS.items():
        group = [item for item in accepted if item.polarity == polarity]
        geometry = pack_bubbles(
            [Bubble(str(item.repository_id), item.weight) for item in group], region,
        )
        for item in sorted(group, key=lambda item: str(item.repository_id)):
            marker = geometry[str(item.repository_id)]
            label = item.full_name.split("/")[1]
            points.append({
                **marker, "label": label, "href": "https://github.com/" + item.full_name,
                "color": "currentColor", "fill_opacity": ".12", "outline": True,
                "label_dy": ".35em",
                "label_width": min(round(marker["radius"] * 1.65, 2), len(label) * 6),
            })
    return {
        "map_label": "Current focus",
        "regions": {"cx": 300, "cy": 190},
        "region_labels": [
            {"cx": LABELS[key][0], "cy": LABELS[key][1], "label": suit}
            for key, suit in SUITS.items()
        ],
        "points": points,
    }
