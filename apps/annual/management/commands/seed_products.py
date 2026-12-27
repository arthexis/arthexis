"""Only original review copy. No historic slogans, artwork, prices or sponsorship."""

from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.annual.models import PeriodProduct

BIMBO = (
    "https://www.grupobimbo.com/es/nosotros/historia/1960-1970/bimbo-un-habito-familiar"
)
ORIGIN = "https://grupobimbo.com/es/marcas/mexico/mexico"
HISTORY = "El fabricante documenta la línea desde 1945 y su consumo en México en los años sesenta."
ROWS = [
    (
        "blanco",
        "Bimbo",
        "Pan Blanco",
        "México",
        "01-01",
        "Para el recreo, dos rebanadas y el guiso que quedó de ayer. Envuelva el emparedado en papel y llévelo en la cartera.",
        HISTORY,
        BIMBO,
        ORIGIN,
    ),
    (
        "gansito",
        "Marinela",
        "Gansito",
        "México",
        "01-01",
        "Un pastelito para la pausa de la tarde. Pídalo en la tienda al volver de la escuela.",
        "Marinela documenta la venta del pastelito desde los años cincuenta y Bimbo su consumo en los sesenta.",
        BIMBO,
        "https://www.grupobimbo.com/es/prensa/comunicados/liderazgo/marinela-festeja-su-60-aniversario",
    ),
    (
        "tostado",
        "Bimbo",
        "Pan Tostado",
        "México",
        "01-01",
        "Lleve a la mesa un plato de tostadas. La mantequilla y la mermelada harán el resto.",
        HISTORY,
        BIMBO,
        ORIGIN,
    ),
    (
        "toyota",
        "Toyota",
        "Corolla · sedán de dos puertas",
        "Japón",
        "01-01",
        "Dos puertas para salir de la rutina. Conozca el Corolla y escoja un camino para el domingo.",
        "Toyota documenta su lanzamiento en Japón en noviembre de 1966 y ventas de la gama en 1967.",
        "https://www.toyota-global.com/company/history_of_toyota/75years/text/entering_the_automotive_business/chapter1/section3/item1.html",
        "",
    ),
    (
        "toyota4",
        "Toyota",
        "Corolla · sedán de cuatro puertas",
        "Japón",
        "06-01",
        "Cuando sale toda la familia, cada asiento agradece una puerta a mano. Pregunte por el Corolla de cuatro puertas.",
        "Toyota fecha la incorporación de cuatro puertas en mayo de 1967. Rotación desde el mes siguiente.",
        "https://www.toyota-global.com/company/history_of_toyota/75years/text/entering_the_automotive_business/chapter1/section3/item1.html",
        "",
    ),
]


class Command(BaseCommand):
    help = "Stage period advertising recreations without approval."

    @transaction.atomic
    def handle(self, *args, **options):
        for key, maker, name, market, start, copy, evidence, url, second in ROWS:
            PeriodProduct.objects.get_or_create(
                key=key,
                defaults={
                    "maker": maker,
                    "product": name,
                    "market": market,
                    "first": date.fromisoformat("1967-" + start),
                    "last": date(1967, 12, 31),
                    "copy": copy,
                    "source": url,
                    "corroboration": second,
                    "evidence": evidence,
                    "rights": "Texto original de Arthexis. Sin reproducción del anuncio de época.",
                },
            )
