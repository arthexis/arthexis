from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse

from apps.annual.bitacoras import BITACORAS, entries_for, links_for_reader, seed_bitacoras
from apps.annual.feed import edition
from apps.annual.models import Article, Bitacora, BitacoraArticle, BitacoraEntry, Revision, Source


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_curated_bitacoras_are_seeded_and_linked_without_altering_the_paper(client):
    old = edition()
    call_command("seed_annual")
    call_command("seed_bitacoras")
    assert edition() == old
    assert Bitacora.objects.count() == 3
    assert BitacoraEntry.objects.count() == sum(len(row[3]) for row in BITACORAS)
    assert BitacoraArticle.objects.count() == 17
    assert seed_bitacoras() == []
    assert BitacoraArticle.objects.count() == 17

    index = reverse("annual-bitacoras")
    assert index == "/1967/bitacoras"
    page = client.get(index)
    assert page.status_code == 200 and client.post(index).status_code == 405
    assert "Alfonso García Robles" in page.content.decode()
    assert "Pablo VI" in page.content.decode()
    assert "Alípio Cristiano de Freitas" in page.content.decode()
    assert reverse("annual-bitacora", args=("pablo-vi",)) in page.content.decode()

    log = Bitacora.objects.get(slug="pablo-vi")
    items = list(entries_for(log))
    assert [entry.start for entry in items] == sorted(entry.start for entry in items)
    assert {entry.era for entry in items} >= {"Antes de 1967", "1967", "Después de 1967"}
    encyclical = log.entries.get(slug="populorum")
    assert encyclical.start == date(1967, 3, 26)
    linked = next(item for item in items if item.slug == "populorum").links[0]
    assert linked["date"] == date(1967, 3, 28)
    assert linked["url"] == "/1967/03/28#nota-862-1967-03-28-0"
    detail = client.get(reverse("annual-bitacora", args=(log.slug,))).content.decode()
    assert linked["url"] in detail and "26/03/1967" in detail
    assert detail.index('id="nacimiento"') < detail.index('id="populorum"') < detail.index('id="canonizacion"')
    assert "Bitácoras" in client.get("/1967").content.decode()
    links = links_for_reader()
    assert links["nota-862-1967-03-28-0"][0]["url"] == "/1967/bitacoras/pablo-vi#populorum"
    assert "bitacora-links" in client.get("/1967/03/28").content.decode()


@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_unpublished_superseded_and_unreviewed_links_are_not_public(client):
    call_command("seed_annual")
    call_command("seed_bitacoras")
    log = Bitacora.objects.get(slug="pablo-vi")
    event = log.entries.get(slug="populorum")
    link = event.article_links.get()
    old_source = link.revision
    # Invalid/unreviewed relationships cannot be added even by the normal ORM.
    revision = Revision.objects.create(article=old_source.article, number=2, title="NO PUBLICAR",
        body="Borrador privado", place=old_source.place, category=old_source.category, provenance="Prueba")
    with pytest.raises(ValidationError):
        BitacoraArticle.objects.create(entry=event, revision=revision)

    # A changed publication pointer no longer attests the reviewed relationship.
    Article.objects.filter(pk=old_source.article_id).update(version=2, published=2)
    assert not next(e for e in entries_for(log) if e.slug == event.slug).links
    assert "nota-862-1967-03-28-0" not in links_for_reader()
    log.published = False
    log.save()
    assert client.get(reverse("annual-bitacora", args=(log.slug,))).status_code == 404
    assert "Pablo VI" not in client.get(reverse("annual-bitacoras")).content.decode()


@pytest.mark.django_db
def test_seed_preserves_edited_chronology_and_validates_dates():
    call_command("seed_annual")
    call_command("seed_bitacoras")
    log = Bitacora.objects.get(slug="alfonso-garcia-robles")
    event = log.entries.get(slug="subsecretaria")
    assert event.date_label == "1964–1970" and event.era == "Abarca 1967"
    event.summary = "Texto corregido por el editor."
    event.save()
    assert seed_bitacoras() == []
    event.refresh_from_db()
    assert event.summary == "Texto corregido por el editor."
    with pytest.raises(ValidationError):
        BitacoraEntry.objects.create(bitacora=log, slug="bad-month", start=date(1967, 2, 2),
            end=date(1967, 2, 28), precision=BitacoraEntry.MONTH,
            title="Fecha incorrecta", summary="Prueba", source=event.source, evidence="Fuente")
    with pytest.raises(ValidationError):
        BitacoraEntry.objects.create(bitacora=log, slug="bad-source", start=date(1967, 1, 1),
            end=date(1967, 1, 1), precision=BitacoraEntry.DAY,
            title="Fuente incorrecta", summary="Prueba", source=Source.objects.create(url="http://example.com/"),
            evidence="Fuente")
    # The chronological index does not invent a date for year-only events.
    assert log.entries.get(slug="nobel").date_label == "1982"

@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_alipio_timeline_documents_the_asylum_without_inventing_connections(client):
    call_command("seed_annual")
    call_command("seed_bitacoras")
    acf = Bitacora.objects.get(slug="alipio-cristiano-de-freitas")
    agr = Bitacora.objects.get(slug="alfonso-garcia-robles")
    assert acf.entries.count() == 19
    asylum = acf.entries.get(slug="asilo-mexicano")
    assert asylum.precision == "month" and asylum.date_label == "abril de 1964"
    assert acf.entries.get(slug="ventana-botafogo").start == date(1964, 4, 16)
    report = acf.entries.get(slug="informe-agr")
    assert report.start == date(1964, 4, 17)
    assert report.source == agr.entries.get(slug="informe-alipio").source
    context = next(item for item in entries_for(acf) if item.slug == "costa-e-silva")
    assert context.context and context.links[0]["date"] == date(1967, 3, 15)
    assert context.links[0]["url"] == "/1967/03/15#nota-862-1967-03-15-0"
    assert any(link["url"] == "/1967/bitacoras/alipio-cristiano-de-freitas#costa-e-silva"
               for link in links_for_reader()["nota-862-1967-03-15-0"])
    detail = client.get(reverse("annual-bitacora", args=(acf.slug,))).content.decode()
    assert "16/04/1964" in detail and "17/04/1964" in detail and "15/03/1967" in detail
    assert seed_bitacoras() == [] and acf.entries.count() == 19
