"""Read-only public desk. No campaign, unpublished revision or network inputs."""

import json
from datetime import date, timedelta
from importlib.resources import files
from urllib.parse import urlencode, urlsplit

from .chronicle import chronicle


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
        query = urlencode({"search": feast["passages"], "version": "DHH"})
        result[key]["feast"] = dict(feast, url="https://www.biblegateway.com/passage/?" + query)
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
        available = [k for k, v in sorted(data["cards"].items()) if v["first"] <= key]
        if available:
            choice = available[offset % len(available)]
            if choice == previous:
                choice = available[(offset + 1) % len(available)]
            row["ad"] = previous = choice
    return {"calendar": result, "stations": _load("weather1967.json"), "cards": data["cards"]}


def is_gazette(story):
    """Recognize only an official category backed by an actual DOF citation."""
    return story["section"] in {"Diario Oficial", "Publicación oficial"} and any(
        urlsplit(url).hostname in {"dof.gob.mx", "www.dof.gob.mx"} for url in story["refs"]
    )


def coverage(public, desk):
    """Yield dated density, separating reference items from public reporting."""
    for key, row in desk["calendar"].items():
        stories = public["days"][key]
        profiles = sum(item["section"] == "Semblanza reconstruida" for item in stories)
        gazette = sum(map(is_gazette, stories))
        yield {
            "dof": gazette, "otras": len(stories) - profiles - gazette,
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
