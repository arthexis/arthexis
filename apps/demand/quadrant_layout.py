"""Deterministic, presentation-only bubble packing in rectangular regions."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Bubble:
    key: str
    weight: int = 100


@dataclass(frozen=True)
class Region:
    left: float
    top: float
    width: float
    height: float


def pack_bubbles(bubbles: list[Bubble], region: Region) -> dict[str, dict]:
    """Fit weighted circles into a bounded grid, never moving across regions.

    A stable key determines order; weight is a declared relative area (1–100).
    Raise rather than hide bubbles if the region cannot fit readable markers.
    This is a categorical layout, not a quantitative coordinate transformation.
    """
    if not all(isfinite(v) for v in (region.left, region.top, region.width, region.height)):
        raise ValueError("Region coordinates must be finite")
    if region.width <= 0 or region.height <= 0:
        raise ValueError("Region dimensions must be positive")
    if len(bubbles) > 64:
        raise ValueError("At most 64 bubbles per region")
    if any(not isinstance(b.key, str) or not b.key or type(b.weight) is not int
           or not 1 <= b.weight <= 100 for b in bubbles):
        raise ValueError("Bubble requires a stable key and integer weight in 1–100")
    if len({b.key for b in bubbles}) != len(bubbles):
        raise ValueError("Duplicate bubble key")
    ordered = sorted(bubbles, key=lambda b: b.key)
    count = len(ordered)
    if not count:
        return {}
    gap = 6
    candidates = []
    for cols in range(1, count + 1):
        rows = (count + cols - 1) // cols
        cell_w, cell_h = region.width / cols, region.height / rows
        radius = min(48, (min(cell_w, cell_h) - gap) / 2)
        candidates.append((radius, -abs(cols - rows), -cols, cols, rows))
    maximum, _, _, cols, rows = max(candidates)
    if maximum < 14:
        raise ValueError("Region cannot fit readable bubbles")
    cell_w, cell_h = region.width / cols, region.height / rows
    result = {}
    for index, bubble in enumerate(ordered):
        row, col = divmod(index, cols)
        row_count = min(cols, count - row * cols)
        cx = region.left + region.width / 2 + (col - (row_count - 1) / 2) * cell_w
        cy = region.top + (row + .5) * cell_h
        radius = max(14, maximum * (bubble.weight / 100) ** .5)
        result[bubble.key] = {
            "cx": round(cx, 3), "cy": round(cy, 3), "radius": round(radius, 3),
            "left": round(cx - radius, 3), "top": round(cy - radius, 3),
            "diameter": round(2 * radius, 3),
        }
    return result
