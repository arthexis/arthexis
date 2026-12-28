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
    NotableBirth,
    Place,
    PressCredit,
    PressIdentity,
    PressRecord,
    Revision,
    Source,
)

from ._gazette import GAZETTE
from ._periodicals import CRITIC, HERALDO, SIEMPRE, WHITE_HOUSE, PAPERS, periodicals

DOF = "Diario Oficial de la Federación"
DIARY = "Diario de los Debates de la Cámara de Diputados"
TAYLOR = "The Taylor Daily Press"
SEP = "https://cronica.diputados.gob.mx/Debates/47/1er/Ord/19670919.html"
DEC = "https://cronica.diputados.gob.mx/Debates/47/1er/Ord/19671205-I.html"
TEXAS = "https://texashistory.unt.edu/ark:/67531/metapth1782188/m1/"
DIAZ = "Gustavo Díaz Ordaz"

# A dateline, a publication date and a referenced event can be different.
AGR = "Alfonso García Robles"
POPE = "Pablo VI"
COL = "https://colnal.mx/integrantes/alfonso-garcia-robles/"
VAT = "https://www.vatican.va/content/paul-vi/en/biografia/documents/hf_p-vi_spe_20190722_biografia.html"
BIO = "Arthexis"
HOLY = "Santa Sede"
BIRTHS = [
    (
        "Abraham Lincoln",
        "1809-02-12",
        "Presidente de los Estados Unidos durante la Guerra de Secesión.",
        "https://www.loc.gov/item/today-in-history/february-12/",
    ),
    (
        "Charles Darwin",
        "1809-02-12",
        "Naturalista inglés, autor de El origen de las especies.",
        "https://www.darwinproject.ac.uk/about-darwin",
    ),
    (
        AGR,
        "1911-03-20",
        "Jurista mexicano y presidente de la comisión preparatoria de Tlatelolco.",
        COL,
    ),
    (
        "Henrik Ibsen",
        "1828-03-20",
        "Dramaturgo noruego, autor de Casa de muñecas.",
        "https://www.ibsen.uio.no/tidstavle.xhtml",
    ),
    (
        "Juan O'Gorman",
        "1905-07-06",
        "Arquitecto y muralista mexicano vinculado a la Biblioteca Central de la UNAM.",
        "https://www.gaceta.unam.mx/conmemoran-43-aniversario-luctuoso-de-juan-ogorman/",
    ),
    (
        "Frida Kahlo",
        "1907-07-06",
        "Pintora mexicana que hizo del autorretrato una parte central de su obra.",
        "https://www.gob.mx/cultura/prensa/frida-kahlo-creadora-de-una-pintura-personal-y-metaforica",
    ),
    (
        POPE,
        "1897-09-26",
        "Giovanni Battista Montini, antiguo arzobispo de Milán, elegido papa en 1963.",
        VAT,
    ),
    (
        "George Gershwin",
        "1898-09-26",
        "Compositor estadounidense de Rhapsody in Blue.",
        "https://www.loc.gov/loc/lcib/9809/gershwin",
    ),
    (
        "Louis Pasteur",
        "1822-12-27",
        "Investigador francés que desarrolló una vacuna contra la rabia.",
        "https://www.pasteur.fr/en/node/3101",
    ),
    (
        "Johannes Kepler",
        "1571-12-27",
        "Astrónomo que describió las órbitas elípticas de los planetas.",
        "https://science.nasa.gov/solar-system/orbits-and-keplers-laws/",
    ),
]


def gazette_rows():
    """Use the publication date for placement, never to infer the date of the act."""
    for day, issue, notices, city, title, body in GAZETTE:
        month, number = day.split("-")
        urls = [
            f"https://dof.gob.mx/index_111.php?day={number}&month={month}&year=1967"
        ]
        urls.extend(
            f"https://dof.gob.mx/nota_to_imagen_fs.php?codnota={notice}&fecha={number}/{month}/1967&cod_diario={issue}"
            for notice in notices
        )
        yield (
            "dof-" + day,
            day,
            "1966-10-17" if day == "02-06" else None,
            title,
            body,
            city,
            "document",
            DOF,
            "Índice · " + ", ".join(map(str, notices)),
            "",
            urls,
            ["Manuel Barbachano Ponce"] if day == "05-16" else [],
            [],
        )


def event_date(value):
    if not value:
        return None
    return date.fromisoformat("1967-" + value if len(value) == 5 else value)


ROWS = [
    *gazette_rows(),
    *periodicals(),
    (
        "indulgencias",
        "01-01",
        "01-01",
        "Nuevas normas sobre las indulgencias",
        "En la constitución fechada hoy, Pablo VI distingue la indulgencia parcial de la plenaria. Entre las normas figura la de que, salvo excepción, sólo se podrá obtener una plenaria al día.",
        "Roma",
        "document",
        HOLY,
        "Fecha del documento · normas 1 y 6",
        "Indulgentiarum doctrina",
        [
            "https://www.vatican.va/content/paul-vi/es/apost_constitutions/documents/hf_p-vi_apc_01011967_indulgentiarum-doctrina.html"
        ],
        [POPE],
        [("Pablo PP. VI", POPE, False)],
    ),
    (
        "laicos",
        "10-15",
        "10-15",
        "El lugar de los laicos en la Iglesia",
        "Con ocasión del tercer Congreso Mundial del Apostolado de los Laicos, Pablo VI pide a los pastores que acompañen a los seglares. La homilía destaca la misión de los fieles en el apostolado.",
        "Roma",
        "document",
        HOLY,
        "Homilía del 15 de octubre",
        "III Congreso Mundial del Apostolado de los Laicos",
        [
            "https://www.vatican.va/content/paul-vi/es/homilies/1967/documents/hf_p-vi_hom_19671015.html"
        ],
        [POPE],
        [("PABLO VI", POPE, False)],
    ),
    (
        "agr",
        "03-20",
        "03-20",
        "El jurista de Zamora cumple 56 años",
        "Alfonso García Robles cumple hoy 56 años. Nació en Zamora, Michoacán, en 1911. De las aulas de derecho de la Universidad Nacional pasó a la diplomacia. Como subsecretario de Relaciones Exteriores ha presidido la comisión preparatoria cuyos trabajos desembocaron en febrero en la firma del Tratado de Tlatelolco.",
        "Ciudad de México",
        "profile",
        BIO,
        "El Colegio Nacional",
        "",
        [
            COL,
            "https://www.gob.mx/inin/articulos/14-de-febrero-de-1967-firma-del-tratado-de-tlatelolco",
        ],
        [AGR],
        [],
    ),
    (
        "montini",
        "09-26",
        "09-26",
        "Setenta años de Giovanni Battista Montini",
        "Pablo VI cumple 70 años. Nacido en Concesio en 1897, Giovanni Battista Montini fue arzobispo de Milán antes de recibir el capelo cardenalicio de Juan XXIII en 1958. El 21 de junio de 1963 fue elegido pontífice.",
        "Ciudad del Vaticano",
        "profile",
        BIO,
        "Biografía vaticana",
        "",
        [
            VAT,
            "https://www.vatican.va/content/paul-vi/it/biografia/documents/hf_p-vi_spe_20190722_biografia.html",
        ],
        [POPE],
        [],
    ),
    (
        "fatima",
        "05-13",
        "05-13",
        "Saludo al cuerpo diplomático en Portugal",
        "En su peregrinación a Fátima, Pablo VI dirige unas palabras a los diplomáticos acreditados ante el Gobierno portugués y agradece su presencia en el santuario.",
        "Fátima",
        "document",
        HOLY,
        "Discurso del 13 de mayo",
        "Al Cuerpo Diplomático acreditado ante el Gobierno portugués",
        [
            "https://www.vatican.va/content/paul-vi/es/speeches/1967/may/documents/hf_p-vi_spe_19670513_corpo-diplomatico.html"
        ],
        [POPE],
        [("Pablo VI", POPE, False)],
    ),
    (
        "peace",
        "12-08",
        "01-01",
        "Una jornada para la paz al comenzar el año",
        "Pablo VI propone dedicar el primer día del año próximo a la paz. En su mensaje fechado hoy invita a que la celebración se repita al comienzo de cada año civil.",
        "Ciudad del Vaticano",
        "forecast",
        HOLY,
        "Mensaje fechado el 8 de diciembre",
        "El Día de la Paz",
        [
            "https://www.vatican.va/content/paul-vi/es/messages/peace/documents/hf_p-vi_mes_19671208_i-world-day-for-peace.html"
        ],
        [POPE],
        [("Pablo VI", POPE, False)],
    ),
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
        if name in {"Connie Sherley", CRITIC}
        else "https://es.wikipedia.org/wiki/" + quote(name.replace(" ", "_"))
    )
    return PressIdentity.objects.get_or_create(
        name=name, agency=agency, wikipedia=wiki
    )[0]


class Command(BaseCommand):
    help = "Prepare review-only copies. Never amend a revision or create a review."

    @transaction.atomic
    def handle(self, *args, **options):
        for name, born, summary, source in BIRTHS:
            NotableBirth.objects.get_or_create(
                identity=_identity(name),
                defaults={
                    "born": date.fromisoformat(born),
                    "summary": summary,
                    "source": source,
                    "confirmed": True,
                },
            )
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
                country={
                    DIARY: "México",
                    HERALDO: "México",
                    SIEMPRE: "México",
                    WHITE_HOUSE: "Estados Unidos",
                    **dict.fromkeys(PAPERS, "Estados Unidos"),
                    DOF: "México",
                    BIO: "Reconstrucción editorial",
                    HOLY: "Ciudad del Vaticano",
                    TAYLOR: "Estados Unidos",
                }[outlet],
                headline=headline,
                locator=locator,
                genre=genre,
                event_start=date(1968, 1, 1) if key == "peace" else event_date(when),
                evidence={
                    DIARY: "Registro parlamentario",
                    HERALDO: "Transcripción · RHTM",
                    SIEMPRE: "Transcripción · RHTM",
                    WHITE_HOUSE: "Documento presidencial",
                    **dict.fromkeys(PAPERS, "Prensa contemporánea · OCR UNT"),
                    DOF: "Índice oficial de la edición",
                    BIO: "Fuentes biográficas posteriores",
                    HOLY: "Documento pontificio",
                    TAYLOR: "Prensa contemporánea · archivo UNT",
                }[outlet],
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
