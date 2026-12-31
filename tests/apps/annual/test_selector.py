import json
from itertools import combinations, permutations
from pathlib import Path

import pytest
from django.core.management import call_command
from django.test import Client

from apps.annual.models import Article, Campaign
from apps.annual.selector import (
    CARDS,
    SNAPSHOT,
    live_records,
    lookup,
    normalize,
    private_index,
    records,
)
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner, recover_owner_locally


def registry():
    terms = dict.fromkeys(CARDS, ())
    terms.update(DA=["faros"], D2=["vez"], D3=["balizas"])
    return {"snapshot": SNAPSHOT, "terms": terms, "reviewed": {}}


def test_physical_keys():
    assert len(set(CARDS)) == 56 and {"CQ-2", "C9"} <= set(CARDS)
    assert len([c for c in CARDS if c.startswith("JOKER-")]) == 4
    count = 0
    for key in combinations(CARDS, 3):
        count += 1
        assert all(normalize(order) == key for order in permutations(key))
    assert count == 27720
    for bad in [(), CARDS[:2], CARDS[:4], ("DA", "DA", "D2"), ("CQ-1", "D2", "D3")]:
        with pytest.raises(ValueError):
            normalize(bad)


def test_scores_and_precision():
    with pytest.raises(ValueError):
        private_index("other", registry()["terms"], [])
    with pytest.raises(ValueError):
        private_index(
            SNAPSHOT,
            registry()["terms"],
            [(CARDS[:3], "01-01.0"), (CARDS[:3], "01-01.1")],
        )
    index = registry()
    docs = {k: {"title": "Faros vez", "copy": "balizas"} for k in "edcba"}
    result = lookup(CARDS[:3], index, docs)
    assert result["ambiguous"] and result["total"] == 5
    assert [(r["code"], r["score"]) for r in result["ranked"]] == [
        ("a", 8),
        ("b", 8),
        ("c", 8),
    ]
    index["terms"]["D2"] = ["faros"]
    assert not lookup(CARDS[:3], index, docs)["ranked"]
    index["reviewed"]["DA|D2|D3"] = "absent"
    assert lookup(CARDS[:3], index, docs)["unavailable"]
    index["terms"]["DA"] = ["faros", "balizas"]
    index["terms"]["D3"] = ["vez"]
    assert lookup(CARDS[:3], index, docs)["total"] == 5


def test_review_batch_ids():
    original = dict(
        records(json.loads(Path("arthexis/annual.json").read_text()), "862")
    )
    batch = dict(records(json.loads(Path("docs/annual/april.json").read_text()), "871"))
    assert len(original.keys() & batch.keys()) == 19
    assert sum(d["listing"] for d in batch.values()) == 33
    assert (
        len(
            {
                d["uid"].split("/")[1]
                for group in (original, batch)
                for d in group.values()
            }
        )
        == 523 + 54
    )


@pytest.mark.django_db
def test_private_read_only_view(settings, client, django_user_model, admin_user):
    settings.PUBLIC_WEB = True
    call_command("seed_annual")
    # The frozen selector excludes second printings until separately reviewed.
    original = dict(
        records(json.loads(Path("arthexis/annual.json").read_text()), "862")
    )
    assert live_records().keys() == original.keys() - {"02-12.0", "02-14.0"}
    owner = django_user_model.objects.create_superuser(username="editor")
    bootstrap_owner(actor=owner)
    state = OwnerState.objects.get()
    campaign = Campaign.objects.create(owner=owner, epoch=state.epoch, name="Prueba")
    path = f"/1967/mesa/{campaign.pk}/destinos"
    client.force_login(owner)
    assert client.get(path).status_code == 404
    settings.ANNUAL_VISIBLE_INDEX = index = registry()
    assert Client().get(path).status_code == 404
    client.force_login(admin_user)
    assert client.get(path).status_code == 404
    client.force_login(owner)
    secure = Client(enforce_csrf_checks=True)
    secure.force_login(owner)
    form = {"card": CARDS[:3]}
    assert secure.post(path, form).status_code == 403
    assert client.get(path + "?card=DA").status_code == 404
    assert client.post(path, {**form, "extra": "X"}).status_code == 400
    assert client.post(path, {"card": CARDS[:2]}).status_code == 400
    response = client.post(path, form)
    assert (
        "no-store" in response["Cache-Control"]
        and response["Referrer-Policy"] == "no-referrer"
    )
    assert b"Faros en vez de balizas" in response.content
    assert b"JOKER-1" not in client.get("/1967").content
    monthly = next(k for k, d in live_records().items() if len(d["period"]) == 2)
    index["reviewed"]["DA|D2|D3"] = monthly
    assert b"sin d" in client.post(path, form).content
    index["reviewed"]["DA|D2|D3"] = "01-01.0"
    Article.objects.filter(seed="862/1967-01-01/0").update(version=2, published=2)
    page = client.post(path, form)
    assert (
        b"Faros en vez de balizas" not in page.content
        and b"no disponible" in page.content
    )
    recover_owner_locally(owner_id=admin_user.pk, expected_epoch=state.epoch)
    assert client.post(path, form).status_code == 404
    client.force_login(admin_user)
    assert client.get(path).status_code == 404
