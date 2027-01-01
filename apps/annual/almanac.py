"""Read-only public desk. No campaign, unpublished revision or network inputs."""

import json
from datetime import date, timedelta
from importlib.resources import files

from .chronicle import chronicle
from .markets import QUOTES, selection
from .sky1967 import sky
from .sports1967 import SOURCES, sports


def _load(name):
    return json.loads(files("arthexis").joinpath(name).read_text(encoding="utf8"))


def almanac():
    """Expand reviewed series and clearly distinguish windows from dated openings."""
    data = _load("almanac1967.json")
    result = chronicle()
    for code in ("memory", "births", "games"):
        for key, entry in data[code].items():
            result[key][code] = entry
    for key, feast in data["feast"].items():
        # The reference calendar does not establish the readings used locally in 1967.
        result[key]["feast"] = {"summary": feast["summary"]}
    for key, film in data["openings"].items():
        start = date.fromisoformat("1967-" + key)
        for offset in range(14):
            day = start + timedelta(days=offset)
            if day.year == 1967:
                result[day.strftime("%m-%d")].setdefault("films", []).append(
                    dict(film, estimated=bool(offset))
                )
    previous = None
    for offset, (key, row) in enumerate(result.items()):
        day = date.fromisoformat("1967-" + key)
        row.update(market=selection(day), sky=sky(day), sports=sports(day))
        available = [k for k, v in sorted(data["cards"].items()) if v["first"] <= key]
        if available:
            choice = available[offset % len(available)]
            if choice == previous:
                choice = available[(offset + 1) % len(available)]
            row["ad"] = previous = choice
    return {"calendar": result, "quotes": QUOTES, "sportsSources": SOURCES, "stations": _load("weather1967.json"), "cards": data["cards"]}


def coverage(public, desk):
    """Yield dated density, separating reference items from public reporting."""
    for key, row in desk["calendar"].items():
        stories = public["days"][key]
        profiles = sum(item["section"] == "Semblanza reconstruida" for item in stories)
        yield {
            "fecha": "1967-" + key, "noticias": len(stories) - profiles,
            "semblanzas": profiles, "guia_diaria": len(public["agenda"].get(key, [])),
            "en_curso": len(row["events"]), "partes": sum(bool(v["update"]) for v in row["events"]),
            "efemerides": int("memory" in row), "nacimientos": len(row.get("births", [])),
            "santoral_dhh": int("feast" in row), "luna_pct": row["moon"],
            "peliculas": len(row.get("films", [])),
            "estrenos": sum(not f["estimated"] for f in row.get("films", [])),
            "anuncio": row.get("ad", ""), "juegos": int("games" in row),
            **{s["code"]: int(s["days"][key] is not None) for s in desk["stations"]},
        }
