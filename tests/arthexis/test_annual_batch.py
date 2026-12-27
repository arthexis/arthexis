import json
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def test_review_batch_is_separate_and_covers_thin_dates():
    base = json.loads(Path("arthexis/annual.json").read_text(encoding="utf8"))
    batch = json.loads(Path("docs/annual/april.json").read_text(encoding="utf8"))
    thin = {day for day, rows in base["days"].items()
            if len(rows) == 1 and "dof.gob.mx" in rows[0]["refs"][0]}
    assert len(thin) == 19
    assert thin <= batch["days"].keys() | batch["agenda"].keys()
    assert [sum(map(len, batch[k].values())) for k in ("days", "agenda")] == [21, 33]
    for section in ("days", "agenda"):
        for key, items in batch[section].items():
            day = date.fromisoformat("1967-" + key)
            assert key in base["days"]
            seen = set()
            for row in base[section].get(key, []) + items:
                if section == "days":
                    identity = row["title"].casefold()
                    urls = row["refs"]
                    assert row["body"] and row["section"] and row["place"]
                    first = urlsplit(urls[0])
                    if first.hostname == "dof.gob.mx":
                        assert parse_qs(first.query) == {
                            "year": ["1967"], "month": [day.strftime("%m")],
                            "day": [day.strftime("%d")]}
                else:
                    identity = (row["m"], row["t"].casefold(), row["h"])
                    urls = [row["u"]]
                    if "mia.revista" in row["u"] and row in items:
                        assert day.month == 4 and row["v"].startswith("Anuncio")
                assert identity not in seen
                seen.add(identity)
                assert urls and all(urlsplit(url).scheme == "https" for url in urls)
    for key, hour in (("04-12", "21:00"), ("04-16", "16:30")):
        assert [r["h"] for r in batch["agenda"][key]
                if r["t"].startswith("La carta de Don Juan")] == [hour]
