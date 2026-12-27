"""Public sources, staged as historical drafts. No implicit approval."""

from datetime import date
from urllib.parse import quote

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.annual.models import (
    Article,
    Category,
    Citation,
    Edition,
    Place,
    PressCredit,
    PressIdentity,
    PressRecord,
    Revision,
    Source,
)

DIARY = "Diario de los Debates de la Cámara de Diputados"
TAYLOR = "The Taylor Daily Press"
SEP = "https://cronica.diputados.gob.mx/Debates/47/1er/Ord/19670919.html"
DEC = "https://cronica.diputados.gob.mx/Debates/47/1er/Ord/19671205-I.html"
TEXAS = "https://texashistory.unt.edu/ark:/67531/metapth1782188/m1/"
DIAZ = "Gustavo Díaz Ordaz"

# A dateline, a publication date and a referenced event can be different.
ROWS = [
    (
        "informe",
        "09-19",
        "09-12",
        "Acta de una discusión sobre el informe presidencial",
        "El Diario de los Debates recoge hoy el acta del día 12. En aquella sesión, varios diputados tomaron la palabra para examinar el informe que Gustavo Díaz Ordaz presentó al Congreso el primero de septiembre.",
        "Ciudad de México",
        "record",
        DIARY,
        "Núm. 20 · acta del 12",
        "",
        [SEP],
        [DIAZ],
        [],
    ),
    (
        "observer",
        "09-19",
        "09-19",
        "Un observador mexicano para la junta de Washington",
        "La Cámara nombra al diputado Francisco Guel Jiménez observador en la junta de cancilleres americanos. La invitación fija las reuniones del 22 al 24 de septiembre.",
        "Ciudad de México",
        "record",
        DIARY,
        "Núm. 20 · II",
        "",
        [SEP],
        ["Francisco Guel Jiménez"],
        [],
    ),
    (
        "zacatecas",
        "12-05",
        "12-05",
        "La Cámara acuerda investigar dos denuncias",
        "Manuel González Hinojosa denuncia ante la Cámara una agresión contra un diputado en las elecciones de Concepción del Oro, Zacatecas. Víctor Manzanilla Schaffer pide una investigación. Tras otra denuncia sobre Mérida, el pleno designa comisiones para indagar ambos asuntos.",
        "Ciudad de México",
        "record",
        DIARY,
        "Núm. 40 · IV a VII",
        "",
        [DEC],
        ["Manuel González Hinojosa", "Víctor Manzanilla Schaffer"],
        [],
    ),
    (
        "preparatoria",
        "12-05",
        "12-05",
        "Cien años de la Preparatoria en la tribuna",
        "El diputado Ezequiel Rodríguez Arcos conmemora en la Cámara el centenario de la Escuela Nacional Preparatoria. A la intervención se suma el homenaje de Manuel González Hinojosa a la ley que dio origen a la escuela.",
        "Ciudad de México",
        "record",
        DIARY,
        "Núm. 40 · III y IV",
        "",
        [DEC],
        ["Manuel González Hinojosa"],
        [],
    ),
    (
        "visit",
        "10-24",
        "10-26",
        "Washington prepara la recepción de Díaz Ordaz",
        "Según el programa de la Casa Blanca que refiere la prensa de Texas, Gustavo Díaz Ordaz y su esposa llegarían el jueves a Washington. Esa noche se prevé una cena de Estado.",
        "Washington",
        "forecast",
        TAYLOR,
        "Vol. 54, núm. 216 · pp. 1 y 8",
        "Spirit Which Builds Hailed by First Lady",
        [TEXAS + "1/", TEXAS + "8/"],
        [DIAZ],
        [("CONNIE SHERLEY", "Connie Sherley", False)],
    ),
    (
        "football",
        "10-24",
        "10-24",
        "Seis ausencias anunciadas en Michigan State",
        "La universidad confirma medidas disciplinarias contra seis jugadores de futbol americano. Según el entrenador, el equipo viajará a South Bend sin ellos para enfrentarse a Notre Dame.",
        "East Lansing",
        "report",
        TAYLOR,
        "Vol. 54, núm. 216 · p. 1",
        "Michigan State Drops 6 Players",
        [TEXAS + "1/"],
        [],
        [("AP", "Associated Press", True)],
    ),
]


def _identity(name, agency=False):
    wiki = (
        ""
        if name == "Connie Sherley"
        else "https://es.wikipedia.org/wiki/" + quote(name.replace(" ", "_"))
    )
    return PressIdentity.objects.get_or_create(
        name=name, agency=agency, wikipedia=wiki
    )[0]


class Command(BaseCommand):
    help = "Prepare review-only copies. Never amend a revision or create a review."

    @transaction.atomic
    def handle(self, *args, **options):
        for (
            key,
            day,
            when,
            title,
            body,
            city,
            genre,
            outlet,
            locator,
            headline,
            urls,
            names,
            signatures,
        ) in ROWS:
            issued = date.fromisoformat("1967-" + day)
            article, created = Article.objects.get_or_create(
                seed="press67/" + key,
                defaults={
                    "edition": Edition.objects.get_or_create(day=issued)[0],
                    "version": 1,
                },
            )
            if not created:
                continue
            revision = Revision.objects.create(
                article=article,
                number=1,
                title=title,
                body=body,
                place=Place.objects.get_or_create(name=city)[0],
                category=Category.objects.get_or_create(name="Prensa y documentos")[0],
                provenance=outlet + " · " + locator,
            )
            for url in urls:
                Citation.objects.create(
                    revision=revision, source=Source.objects.get_or_create(url=url)[0]
                )
            record = PressRecord.objects.create(
                revision=revision,
                issued=issued,
                outlet=outlet,
                country="México" if outlet == DIARY else "Estados Unidos",
                headline=headline,
                locator=locator,
                genre=genre,
                event_start=date.fromisoformat("1967-" + when),
                evidence="Registro parlamentario"
                if outlet == DIARY
                else "Prensa contemporánea · archivo UNT",
            )
            for name in names:
                PressCredit.objects.create(
                    record=record,
                    identity=_identity(name),
                    printed=name,
                    position=body.index(name),
                    role="mention",
                )
            for pos, (printed, name, agency) in enumerate(signatures):
                PressCredit.objects.create(
                    record=record,
                    identity=_identity(name, agency),
                    printed=printed,
                    position=pos,
                    role="signature",
                )
