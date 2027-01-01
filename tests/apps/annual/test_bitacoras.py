import re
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
    assert Bitacora.objects.count() == 8
    assert BitacoraEntry.objects.count() == sum(len(row[3]) for row in BITACORAS)
    assert BitacoraArticle.objects.count() == 30
    assert seed_bitacoras() == []
    assert BitacoraArticle.objects.count() == 30

    index = reverse("annual-bitacoras")
    assert index == "/1967/bitacoras"
    page = client.get(index)
    assert page.status_code == 200 and client.post(index).status_code == 405
    assert "Alfonso García Robles" in page.content.decode()
    assert "Pablo VI" in page.content.decode()
    assert "Alípio Cristiano de Freitas" in page.content.decode()
    assert "Atenágoras I" in page.content.decode()
    assert "Alva Myrdal" in page.content.decode()
    assert "U Thant" in page.content.decode()
    assert "Carl Sagan" in page.content.decode()
    assert "Frank Drake" in page.content.decode()
    assert "<h2>Bitácoras de Terminal</h2>" in page.content.decode()
    for person in Bitacora.objects.all():
        assert reverse("annual-bitacora", args=(person.slug,)) in page.content.decode()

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
    assert "Bitácoras de Terminal" in detail
    assert log.summary in detail
    assert "Las cronologías son retrospectivas" not in detail
    assert "Las fechas de documentos y sucesos" not in detail
    assert 'class="era"' not in detail
    assert "Antes de 1967" not in detail and "Después de 1967" not in detail
    assert 'id="populorum" class="in1967"' in detail
    assert "Fuente documental" in detail and "Concesio, Italia" in detail
    for path in ("/1967", "/1967/03/28"):
        paper = client.get(path).content.decode()
        assert re.search(
            r'<a id="atlas-link"[^>]*>Atlas del Anillo Dorado</a>\s*'
            r'<a id="bitacoras-link" href="/1967/bitacoras">Bitácoras de Terminal</a>',
            paper,
        )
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
    assert reverse("annual-bitacora", args=("pablo-vi",)) not in client.get(reverse("annual-bitacoras")).content.decode()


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

@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_atenagoras_and_paul_share_documented_encounters_and_news(client):
    call_command("seed_annual")
    call_command("seed_bitacoras")
    ath = Bitacora.objects.get(slug="atenagoras-i")
    paul = Bitacora.objects.get(slug="pablo-vi")
    assert ath.entries.count() == 25
    for target, counterpart in (("jerusalen-1964", "jerusalen-atenagoras"),
                                ("encolpion", "jerusalen-segundo"),
                                ("declaracion-1965", "declaracion-catolica-ortodoxa"),
                                ("roma-1967", "atenagoras-roma"),
                                ("roma-declaracion", "atenagoras-declaracion-roma")):
        a, b = ath.entries.get(slug=target), paul.entries.get(slug=counterpart)
        assert a.start == b.start and a.source == b.source
    july = next(item for item in entries_for(ath) if item.slug == "estambul-1967")
    assert july.links[0]["url"] == "/1967/07/25#nota-862-1967-07-25-0"
    links = links_for_reader()["nota-862-1967-07-25-0"]
    assert {link["url"] for link in links} == {"/1967/bitacoras/atenagoras-i#estambul-1967",
                                             "/1967/bitacoras/pablo-vi#estambul"}
    assert not ath.entries.get(slug="roma-1967").article_links.exists()
    detail = client.get(reverse("annual-bitacora", args=(ath.slug,))).content.decode()
    assert "06/01/1964" in detail and "25/07/1967" in detail and "28/10/1967" in detail
    assert "encolpion" in detail
    assert seed_bitacoras() == [] and ath.entries.count() == 25

@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_myrdal_and_garcia_robles_share_a_documented_diplomatic_encounter(client):
    call_command("seed_annual")
    call_command("seed_bitacoras")
    alva = Bitacora.objects.get(slug="alva-myrdal")
    agr = Bitacora.objects.get(slug="alfonso-garcia-robles")
    assert alva.entries.count() == 21
    a, b = alva.entries.get(slug="garcia-robles"), agr.entries.get(slug="myrdal-ginebra")
    assert a.start == b.start == date(1969, 3, 25) and a.source == b.source
    assert alva.entries.get(slug="presidencia-ginebra").start == date(1967, 6, 6)
    assert alva.entries.get(slug="intervencion-junio").start == date(1967, 6, 29)
    feb = next(item for item in entries_for(alva) if item.slug == "ginebra-febrero")
    dec = next(item for item in entries_for(alva) if item.slug == "asamblea-ensayos")
    assert feb.context and dec.context
    assert feb.links[0]["date"] == date(1967, 2, 21)
    assert dec.links[0]["date"] == date(1967, 12, 19)
    detail = client.get(reverse("annual-bitacora", args=(alva.slug,))).content.decode()
    assert "25/03/1969" in detail and "Alfonso García Robles" in detail
    assert seed_bitacoras() == [] and alva.entries.count() == 21

@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_u_thant_and_paul_share_documented_visits_and_1967_news(client):
    call_command("seed_annual")
    call_command("seed_bitacoras")
    thant = Bitacora.objects.get(slug="u-thant")
    paul = Bitacora.objects.get(slug="pablo-vi")
    assert thant.entries.count() == 26
    for target, counterpart in (("pablo-vi-onu", "onu-thant"),
                                ("regalos-pablo-vi", "regalos-onu"),
                                ("telegramas-pablo-vi", "telegrama-thant"),
                                ("roma-pablo", "thant-roma")):
        a, b = thant.entries.get(slug=target), paul.entries.get(slug=counterpart)
        assert a.start == b.start and a.source == b.source
    assert thant.entries.get(slug="pablo-vi-onu").start == date(1965, 10, 4)
    items = list(entries_for(thant))
    assert sum(len(item.links) for item in items) == 6
    agenda = next(item for item in items if item.slug == "tlatelolco-agenda")
    assert agenda.links[0]["date"] == date(1967, 7, 11)
    assert any(link["url"] == "/1967/bitacoras/u-thant#tlatelolco-agenda"
               for group in links_for_reader().values() for link in group)
    detail = client.get(reverse("annual-bitacora", args=(thant.slug,))).content.decode()
    assert "04/10/1965" in detail and "Pablo VI" in detail
    assert seed_bitacoras() == [] and thant.entries.count() == 26

@pytest.mark.django_db
@override_settings(PUBLIC_WEB=True, ALLOWED_HOSTS=["testserver"])
def test_sagan_and_drake_share_green_bank_and_interstellar_message_evidence(client):
    call_command("seed_annual")
    call_command("seed_bitacoras")
    sagan = Bitacora.objects.get(slug="carl-sagan")
    drake = Bitacora.objects.get(slug="frank-drake")
    assert sagan.entries.count() == 26 and drake.entries.count() == 22
    for slug in ("green-bank", "pioneer-articulo", "pioneer-10", "arecibo",
                 "disco-oro", "voyager-2", "voyager-1"):
        a, b = sagan.entries.get(slug=slug), drake.entries.get(slug=slug)
        assert a.start == b.start and a.end == b.end and a.source == b.source
    assert sagan.entries.get(slug="green-bank").end == date(1961, 11, 2)
    assert drake.entries.get(slug="pioneer-articulo").start == date(1972, 2, 25)
    assert drake.entries.get(slug="radiofuentes").start == date(1967, 9, 30)
    assert sagan.entries.get(slug="apollo-biologia").precision == "year"
    assert {item.slug for item in entries_for(sagan) if item.links} == {"oleary", "venus-observaciones"}
    assert {item.slug for item in entries_for(drake) if item.links} == {"cuasar"}
    assert all(item.context for log in (sagan, drake) for item in entries_for(log) if item.links)
    detail = client.get(reverse("annual-bitacora", args=(sagan.slug,))).content.decode()
    assert "25/02/1972" in detail and "Frank Drake" in detail
    assert seed_bitacoras() == []
