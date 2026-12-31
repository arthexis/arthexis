"""Projection of the same public edition and canonical fragments as the reader."""

from datetime import date

from django.core.paginator import Paginator

from .archive import bundled
from .feed import anchor, public_revisions
from .focus_v1 import reviewed


def _published():
    rows = list(public_revisions().values_list(
        "article__edition_id", "article__seed", "article_id", "title", "place__name",
        "focus__canonical", "focus__latitude", "focus__longitude",
    ))
    if len({row[0] for row in rows}) == 365:
        return rows
    # The reader uses the entire bundled year on an incomplete installation.
    result = []
    for seed, (day, item, version) in bundled()[1].items():
        place, title = item["place"], item["title"]
        data = reviewed(seed, version, place, title, item["body"]) or {}
        result.append((date.fromisoformat("1967-" + day), seed, None, title, place,
                       data.get("canonical"), data.get("latitude"), data.get("longitude")))
    return result


def news_map(page):
    """Group only city-level points. Keep the remaining index paginated."""
    groups, outside, unplaced = {}, [], []
    rows = sorted(_published(), key=lambda row: (row[0], row[3], row[2] or 0))
    for day, seed, pk, title, place, canonical, lat, lon in rows:
        story = dict(day=day, title=title, place=canonical or place, fragment=anchor(seed, pk))
        if lat is None or lon is None:
            unplaced.append(story)
            continue
        x, y = (float(lon) + 123) / 68, (39 - float(lat)) / 39
        if not (0 <= x <= 1 and 0 <= y <= 1):
            outside.append(story)
            continue
        key = (canonical, x, y)
        group = groups.setdefault(key, dict(name=canonical, x=f"{100*x:.4f}",
                                            y=f"{100*y:.4f}", stories=[]))
        group["stories"].append(story)
    return dict(cities=sorted(groups.values(), key=lambda g: g["name"]),
                placed=sum(len(g["stories"]) for g in groups.values()),
                outside=outside, rest=Paginator(unplaced, 16).get_page(page))
