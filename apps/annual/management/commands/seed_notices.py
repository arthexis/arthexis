"""Stage public classified abstracts without reproducing personal contact details."""

from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.annual.models import (
    Article,
    Category,
    Citation,
    ColumnPlacement,
    Edition,
    Place,
    Revision,
    Source,
)

DOF = "https://dof.gob.mx/index_111.php?"
PAGES = [
    (
        "04-05",
        "Distrito Federal",
        "Diario Oficial",
        DOF + "day=05&month=04&year=1967",
        [
            (
                "notaria",
                "Oposición",
                "Se convoca a los aspirantes a la notaría número 78 del Distrito Federal.",
            )
        ],
    ),
    (
        "05-03",
        "Campeche",
        "Diario Oficial",
        DOF + "day=03&month=05&year=1967",
        [
            (
                "vanguard",
                "Pesquero Vanguard",
                "Se llama a quienes acrediten derechos sobre el pesquero rescatado en aguas de Campeche.",
            )
        ],
    ),
    (
        "09-28",
        "México",
        "Diario Oficial",
        DOF + "day=28&month=09&year=1967",
        [
            (
                "listones",
                "Listones y cintas",
                "Convocatoria a trabajadores y patrones del ramo para la revisión del contrato colectivo.",
            )
        ],
    ),
    (
        "11-29",
        "México",
        "Diario Oficial",
        DOF + "day=29&month=11&year=1967",
        [
            (
                "seda",
                "Industria textil",
                "Se convoca a la representación obrera y patronal del ramo de la seda y las fibras artificiales y sintéticas.",
            )
        ],
    ),
    (
        "01-22",
        "Forney, Texas",
        "Weekend Mesquiter and Messenger · hoja 4",
        "https://texashistory.unt.edu/ark:/67531/metapth1911724/m1/4/",
        [
            (
                "dog",
                "Hallazgo",
                "Se informa del hallazgo de un perro blanco de unos seis meses.",
            ),
            ("house", "Para el jardín", "Se vende casita de juegos para niños."),
            (
                "tires",
                "Para automóvil",
                "Se venden llantas sin cámara, de costado negro.",
            ),
            (
                "rings",
                "Alhajas",
                "Se ofrece juego de anillos de compromiso y matrimonio.",
            ),
            ("hay", "Forraje", "Se ofrece heno por pacas."),
            ("sewing", "Costura", "Oferta de máquinas de coser."),
        ],
    ),
    (
        "06-29",
        "Carthage, Texas",
        "The Panola Watchman · hoja 12",
        "https://texashistory.unt.edu/ark:/67531/metapth1255736/m1/12/",
        [
            (
                "piano",
                "Piano pequeño",
                "Se ofrece piano de poco tamaño.",
            ),
            (
                "sixrooms",
                "Casa de seis piezas",
                "Se ofrece en venta una casa de seis habitaciones.",
            ),
            ("brick", "Casa en venta", "De ladrillo, con tres recámaras."),
        ],
    ),
    (
        "07-13",
        "Humble, Texas",
        "The Humble Echo · hoja 5",
        "https://texashistory.unt.edu/ark:/67531/metapth1060131/m1/5/",
        [
            ("labs", "Cachorros", "Se ofrecen en venta cachorros de labrador."),
            (
                "two-baths",
                "Casa de ladrillo",
                "En venta, con tres recámaras y dos baños.",
            ),
            ("color", "Televisión", "Se vende receptor de televisión en color, usado."),
            ("tuning", "Afinación", "Se afinan y reparan pianos."),
            ("sail", "Náutica", "Se ofrece velero de fibra de vidrio."),
            (
                "garage",
                "Habitación",
                "Se anuncia un departamento de garaje en alquiler.",
            ),
        ],
    ),
    (
        "10-04",
        "Bellaire, Texas",
        "The Bellaire & Southwestern Texan · hoja 26",
        "https://texashistory.unt.edu/ark:/67531/metapth521385/m1/26/",
        [
            ("iron", "Planchado", "Se recibe ropa para planchar en casa."),
            ("spinet", "Música", "Se ofrece piano espineta Wurlitzer, acabado negro."),
            (
                "window",
                "Servicio doméstico",
                "Se hacen trabajos de jardín y lavado de ventanas.",
            ),
            ("boat", "Lancha", "De aluminio, catorce pies de eslora. Se vende."),
            ("drums", "Percusión", "En venta, tambores de práctica."),
        ],
    ),
    (
        "12-09",
        "Ennis, Texas",
        "The Ennis Daily News · hoja 3",
        "https://texashistory.unt.edu/ark:/67531/metapth1535752/m1/3/",
        [
            ("care", "Cuidado de niños", "Se ofrece servicio a cualquier hora."),
            ("go", "Recreo", "Se venden pequeños carros de carreras tipo kart."),
        ],
    ),
]


class Command(BaseCommand):
    help = "Prepare unapproved notices. No reader-facing submission endpoint."

    @transaction.atomic
    def handle(self, *args, **options):
        for key, place, medium, url, items in PAGES:
            issue, _ = Edition.objects.get_or_create(
                day=date.fromisoformat("1967-" + key)
            )
            for slug, title, summary in items:
                article, created = Article.objects.get_or_create(
                    seed="notice67/" + slug, defaults={"edition": issue, "version": 1}
                )
                if not created:
                    continue
                revision = Revision.objects.create(
                    article=article,
                    number=1,
                    title=title,
                    body=summary,
                    place=Place.objects.get_or_create(name=place)[0],
                    category=Category.objects.get_or_create(name=medium)[0],
                    provenance=medium
                    + " · "
                    + issue.day.isoformat()
                    + " · resumen de Arthexis",
                )
                Citation.objects.create(
                    revision=revision, source=Source.objects.get_or_create(url=url)[0]
                )
                ColumnPlacement.objects.create(
                    article=article,
                    column="local" if slug.startswith("local-") else "notice",
                )


for month, day, town, code, title, text in [
    (
        "04",
        "04",
        "San Luis Potosí",
        "valles",
        "Deslinde en la sierra",
        "El aviso comprende terrenos de la sierra de Tanculpaya, en Valles y Tamuín. Su carácter de propiedad nacional está por determinarse.",
    ),
    (
        "04",
        "19",
        "Chetumal",
        "chetumal",
        "Aviso territorial",
        "Se anuncia el deslinde de terrenos de presunta propiedad nacional en la delegación de Chetumal, territorio de Quintana Roo.",
    ),
    (
        "06",
        "08",
        "Huimanguillo",
        "arena",
        "Tres rancherías de Tabasco",
        "El aviso de deslinde abarca La Arena, Pedregalito y Amacohite. Se busca localizar terrenos que pudieran ser de propiedad nacional.",
    ),
    (
        "08",
        "31",
        "Otáez",
        "otaez",
        "Deslinde en Durango",
        "El Diario Oficial anuncia la delimitación de terrenos que se presumen nacionales en el municipio de Otáez.",
    ),
    (
        "12",
        "27",
        "Comondú",
        "carlos",
        "Fundo de San Carlos",
        "Se anuncia el deslinde de unas 800 hectáreas para la formación del fundo legal del puerto de San Carlos.",
    ),
    (
        "12",
        "27",
        "Comondú",
        "loreto",
        "Puerto de Loreto",
        "Se publica el aviso de deslinde para ampliar el fundo legal del puerto de Loreto.",
    ),
    (
        "12",
        "27",
        "Macuspana",
        "macus",
        "Aviso en Macuspana",
        "En Tabasco se anuncia el deslinde de un terreno de unas 1 150 hectáreas cuya propiedad nacional se presume.",
    ),
]:
    PAGES.append(
        (
            month + "-" + day,
            town,
            "Diario Oficial",
            DOF + f"day={day}&month={month}&year=1967",
            [("local-" + code, title, text)],
        )
    )
