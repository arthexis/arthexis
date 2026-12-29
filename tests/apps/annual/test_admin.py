import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.annual.almanac import is_gazette
from apps.annual.feed import edition
from apps.annual.models import Article, Campaign, DayReview
from apps.governance.services import bootstrap_owner

pytestmark = pytest.mark.django_db
DAYS = "/workbench/annual/edition/"
ARTICLES = "/workbench/annual/article/"


@pytest.fixture
def owner(client, django_user_model, settings):
    settings.PUBLIC_WEB = True
    user = django_user_model.objects.create_superuser(username="editor")
    state = bootstrap_owner(actor=user)
    call_command("seed_annual")
    client.force_login(user)
    return state


def test_review(client, owner):
    assert reverse("admin:annual_edition_changelist") == DAYS
    before = edition()
    assert client.get(DAYS).context["cl"].result_count == 365
    for value, count in (("solo", 19), ("dos", 88), ("pocas", 236), ("sin", 209)):
        page = client.get(DAYS, {"densidad": value})
        assert page.context["cl"].result_count == count
    assert not is_gazette({"section": "Publicación oficial", "refs": ["https://dof.gob.mx.example/"]})
    url = DAYS + "1967-01-01/edit/"
    assert client.get(url).status_code == 200
    data = {"expected": 0, "status": "expand", "notes": "Nota reservada", "next": "1"}
    assert client.post(url, data).url == DAYS + "1967-01-02/edit/"
    assert client.post(url, data).status_code == 409
    assert client.get(DAYS, {"lectura": "expand"}).context["cl"].result_count == 1
    assert DayReview.objects.get().version == 1
    assert edition() == before
    assert b"Nota reservada" not in client.get("/1967").content
    assert client.get(ARTICLES, {"edition__day__exact": "1967-01-01"}).context["cl"].result_count == 2


def sample():
    return dict(action="draft", expected=0, day="1967-01-03", category="Diario Oficial",
                place="México", title="Prueba aislada", body="Un texto <script>alert(1)</script>",
                sources="https://dof.gob.mx/", provenance="Prueba de laboratorio")


def test_draft_review_restore(client, owner):
    before = edition()
    url = ARTICLES + "new/"
    assert client.get(url).status_code == 200
    for changes in [dict(day="1967-02-29"), dict(category=""), dict(sources="javascript:void(0)")]:
        assert client.post(url, {**sample(), **changes}).context["form"].errors
    assert b"&lt;script&gt;" in client.post(url, {**sample(), "action": "preview"}).content
    assert Article.objects.count() == 497
    target = client.post(url, sample()).url
    assert edition() == before
    assert client.get(ARTICLES, {"q": "Prueba aislada", "estado": "draft"}).context["cl"].result_count == 1
    assert client.get(target).context["publish"]
    review = dict(action="publish", expected=1, review="Verificado en prueba")
    assert client.post(target, review).context["publish"].errors
    assert edition() == before
    assert client.post(target, dict(review, confirm="on")).status_code == 302
    assert edition()["days"]["01-03"][-1]["title"] == sample()["title"]
    second = dict(sample(), title="Corrección", expected=1)
    assert client.post(target, second).status_code == 302
    assert client.post(target, second).status_code == 409
    assert client.get(target+"?restore=1").context["form"].initial["title"] == sample()["title"]
    assert client.post(target+"?restore=1", dict(sample(), expected=2)).status_code == 302
    assert Article.objects.get(seed=None).revision_set.count() == 3


def test_variant(client, owner, admin_user):
    before = edition()
    source = Article.objects.order_by("pk").first()
    revision = source.revision_set.get()
    campaign = Campaign.objects.create(name="Prueba", owner=owner.owner, epoch=owner.epoch)
    hidden = Campaign.objects.create(name="Fuera de ámbito", owner=admin_user, epoch=owner.epoch)
    url = ARTICLES + f"{source.pk}/variant/"
    assert client.get(url).status_code == 200
    data = dict(sample(), campaign=campaign.pk, basis=revision.pk,
                body="Cambio [[anterior|privado]]")
    assert client.post(url, dict(data, campaign=hidden.pk)).context["form"].errors
    assert client.post(url, dict(data, basis=0)).status_code == 409
    target = client.post(url, data).url
    variant = Article.objects.get(campaign=campaign)
    assert variant.original == revision and variant.edition_id == source.edition_id
    assert client.post(target, dict(action="publish", expected=1, confirm="on", review="Privada")).status_code == 302
    assert edition() == before
    assert edition(campaign) != before
    assert b"privado" not in client.get("/1967").content
    client.force_login(admin_user)
    for path in (url, target, DAYS, ARTICLES):
        assert client.get(path).status_code in (302, 403)


def test_new_campaign_requires_explicit_save(client, owner):
    source = Article.objects.order_by("pk").first()
    url = ARTICLES + f"{source.pk}/variant/"
    data = dict(sample(), new_campaign="Privada", basis=source.revision_set.get().pk)
    assert client.post(url, dict(data, action="preview")).status_code == 200
    assert not Campaign.objects.exists()
    assert client.post(url, data).status_code == 302
    assert Campaign.objects.get().owner == owner.owner
    assert client.post(url, data).status_code == 409


def test_admin_access_and_csrf(client, owner):
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    strict.force_login(owner.owner)
    assert strict.post(ARTICLES + "new/", sample()).status_code == 403
    assert "no-store" in client.get(DAYS)["Cache-Control"]
    assert b"Revisar las 365" in client.get("/workbench/").content
    client.logout()
    assert client.get(DAYS).status_code == 302


def test_next_pending_with_filter(client, owner):
    url = DAYS + "1967-01-12/edit/?_changelist_filters=densidad%3Dsolo"
    result = client.post(url, dict(expected=0, status="reviewed", notes="", next="1"))
    assert result.url == DAYS + "1967-02-16/edit/?_changelist_filters=densidad%3Dsolo"
    assert client.get(ARTICLES + "new/?day=1967-01-12").context["form"].initial["day"] == "1967-01-12"


def test_raw_model_writes_stay_disabled(client, owner):
    item = Article.objects.first()
    for path in ("add/", f"{item.pk}/change/", f"{item.pk}/delete/"):
        assert client.post(ARTICLES + path, sample()).status_code == 403
    assert client.get(ARTICLES + f"{item.pk}/change/").url == ARTICLES + f"{item.pk}/edit/"
    assert Article.objects.count() == 497
