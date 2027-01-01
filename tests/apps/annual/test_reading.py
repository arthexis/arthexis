"""Reader-level evidence for curated links, independent of external websites."""

import json
import re
from urllib.parse import urlsplit

import pytest

from apps.annual.atlas import RESOURCES, contextual_links
from apps.annual.feed import edition
from apps.annual.reading import reading_links
from apps.annual.reading_catalog import MENTIONS, TARGETS


@pytest.mark.django_db
def test_edition_reading_links(client, settings):
    settings.PUBLIC_WEB = True
    response = client.get("/1967/01/01")
    assert response.status_code == 200
    html = response.content.decode()
    payload = re.search(r'<script id="context-links" type="application/json">(.*?)</script>', html)
    links = json.loads(payload[1])
    anchors = {}
    paper = edition(anchors=anchors)
    assert response.context["edition"] == paper
    assert len(anchors) == 365
    public = {key: day for day, keys in anchors.items() for key in keys}
    assert set(links) == public.keys()
    assert MENTIONS.keys() <= public.keys()
    assert {name for names in MENTIONS.values() for name in names} == TARGETS.keys()
    atlas = {card.slug: card for card in RESOURCES}
    prior = contextual_links()
    for day, keys in anchors.items():
        assert any(links.get(key, {}).get("text") for key in keys), day
        for key, article in zip(keys, paper["days"][day], strict=True):
            info = links.get(key, {})
            body = article["body"]
            first = 0
            seen = set()
            for start, name, url in info.get("text", []):
                assert start >= first and body.startswith(name, start)
                assert re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", body).start() == start
                first = start + len(name)
                assert url not in seen
                seen.add(url)
            assert set(prior.get(day, {}).get(article["title"], {}).values()) <= seen
            if "place" in info:
                assert info["place"] not in seen
                seen.add(info["place"])
            assert len(seen) <= 3
            for url in [*seen, *(url for label, url in info.get("sources", []))]:
                target = urlsplit(url)
                if url.startswith("/1967/"):
                    if target.path.endswith("/atlas"):
                        card = atlas[target.fragment]
                        assert card.known <= "1967-" + day
                        assert target.path == "/1967/" + day.replace("-", "/") + "/atlas"
                    else:
                        previous = public[target.fragment]
                        assert previous <= day and target.fragment != key
                        assert target.path == "/1967/" + previous.replace("-", "/")
                else:
                    assert target.scheme == "https" and target.hostname and not target.username
    flight, church, treaty = (links[k] for k in anchors["01-01"])
    assert flight["place"].endswith("/Ellington,_Connecticut")
    assert "cobertura posterior" in flight["sources"][0][0]
    assert flight["sources"][1][1].endswith("#" + anchors["01-01"][2])
    assert [x[1] for x in church["text"]] == ["indulgencias", "Pablo VI", "constitución sobre las indulgencias"]
    assert church["text"][2][2] in paper["days"]["01-01"][1]["refs"]
    assert treaty["text"][1][2].endswith(".pdf#page=57")
    assert treaty["sources"][0][1].endswith(".pdf#page=51")
    assert any(url.startswith("/1967/02/12#") for _, _, url in links["nota-862-1967-02-14-0"]["text"])
    for key in ("04-19-beisbol-04-19", "05-31-giusti-mets", "06-09-tres-jonrones"):
        assert not any("Lyndon" in url for _, _, url in links["nota-chronicle-1967-" + key].get("text", []))
    cinema = links["nota-chronicle-1967-09-23-cine-tlatelolco"]
    assert not any("/02/14#" in url for _, _, url in cinema.get("text", []))


def test_no_automatic_name_matching_or_private_precedents(monkeypatch):
    article = {"title": "Otra nota", "body": "Pablo VI y Johnson", "place": "", "refs": []}
    current = dict(article, body="Beulah")
    private = dict(article, kind="alternative", place="Roma")
    days = {"09-05": [private], "09-21": [current, article]}
    anchors = {"09-05": ["nota-862-1967-09-05-1"], "09-21": ["nota-chronicle-1967-09-21", "nota-nueva"]}
    assert reading_links(days, anchors, {}) == {}
    monkeypatch.setitem(MENTIONS, "nota-nueva", ("Pablo VI",))
    monkeypatch.setitem(TARGETS, "Pablo VI", "javascript:alert(1)")
    assert reading_links(days, anchors, {}) == {}
    monkeypatch.setitem(TARGETS, "Pablo VI", "https://example.org")
    article["body"] = "Pablo VII, Pablo VI y Pablo VI"
    assert reading_links(days, anchors, {})["nota-nueva"]["text"] == [(11, "Pablo VI", "https://example.org")]
