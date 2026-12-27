import json
from pathlib import Path


def test_review_only_dispatches():
    base = json.loads(Path("arthexis/annual.json").read_text())["days"]
    prior = json.loads(Path("docs/annual/april.json").read_text())["days"]
    batch = json.loads(Path("docs/annual/dispatches.json").read_text())
    assert len(batch) == len({r["title"] for r in batch.values()}) == 50
    assert {
        k
        for k, rows in base.items()
        if len(rows) == 1 and "dof.gob.mx" in rows[0]["refs"][0]
    } <= batch.keys()
    for key, row in batch.items():
        assert all(
            row["title"] != r["title"] and row["body"] != r["body"]
            for r in base[key] + prior.get(key, [])
        )
        assert all(url.startswith("https://") for url in row["refs"])
        if row["section"] == "Diario Oficial":
            assert f"fecha={key[3:]}/{key[:2]}/1967" in row["refs"][0]
