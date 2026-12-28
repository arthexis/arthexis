"""A dispersed editorial calendar of original reviews, not a release calendar."""

from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.annual.models import (
    Article,
    Category,
    Citation,
    Edition,
    Place,
    Revision,
    Source,
)

SECTION = "Juegos y pasatiempos"
STRONG = "https://www.museumofplay.org/toys/"
REVIEWS = [
    (
        "05-03",
        "twister",
        "Estados Unidos",
        "Twister, un año después de aquella partida",
        "Hace un año, Johnny Carson y Eva Gabor jugaron a Twister en la televisión norteamericana. Sobre el tapete, los participantes buscan con las manos y los pies los colores que les tocan. Lo difícil es conservar el equilibrio cuando el vecino también necesita sitio.",
        "https://www.smithsonianmag.com/innovation/how-the-classic-american-game-of-twister-went-from-risque-to-record-breaking-180988656/",
    ),
    (
        "12-28",
        "battleship",
        "Estados Unidos",
        "Battleship, dos tableros frente a frente",
        "Dos jugadores tratan de localizar la flota contraria. En la versión de Milton Bradley, las clavijas de plástico hacen las veces de las marcas a lápiz. El tablero levantado guarda el secreto de cada jugador.",
        STRONG + "battleship/",
    ),
    (
        "12-31",
        "kerplunk",
        "Estados Unidos",
        "Kerplunk, el peso de una canica",
        "En el juego de Ideal, las varillas sostienen las canicas. Por turnos se retira una varilla y se procura recoger el menor número de canicas caídas. La que parece más floja puede sostener todo el montón.",
        "https://artsandculture.google.com/asset/game-kerplunk-ideal-toy-corporation/VgFa0eEcpv7i9w",
    ),
    (
        "02-12",
        "checkers",
        "Internacional",
        "Las damas, de esquina a esquina",
        "Dos adversarios buscan dejar al contrario sin movimiento. A veces conviene ofrecer una pieza para abrir el camino de otra hasta la última fila. Ya en el siglo XVII circulaba un libro de estrategia sobre este juego.",
        STRONG + "checkers/",
    ),
    (
        "01-01",
        "loteria",
        "México",
        "Lotería de figuras",
        "Una voz canta, las demás personas buscan en sus cartones. Gana quien completa primero la tabla convenida. Conviene turnar al cantor: una misma figura cambia de gracia según quien la anuncie. En México circularon cartones desde la segunda mitad del siglo XIX.",
        "https://www.gob.mx/agricultura/dgsiap/articulos/el-juego-rescato-imagenes-y-cantares-de-elementos-que-hablan-de-lo-mexicano",
    ),
    (
        "03-01",
        "oca",
        "México",
        "La oca, una carrera de sobremesa",
        "Dos o más viajeros se disputan la llegada al término de la espiral. La tirada más afortunada puede dejar de serlo en la casilla siguiente. La casa de Antonio Vanegas Arroyo imprimió en la capital mexicana un tablero fechado entre 1890 y 1909.",
        "https://www.loc.gov/pictures/collection/pga/item/99615951/",
    ),
    (
        "05-01",
        "puzzle",
        "Estados Unidos",
        "El rompecabezas de figuras",
        "A solas o entre varios, se trata de devolver sus contornos a la escena. Antes de buscar una pieza por el color, fíjese en la silueta. Los rompecabezas Pastime de Parker Brothers, de 1908, incluían piezas recortadas en forma de animales.",
        STRONG + "jigsaw-puzzle/",
    ),
    (
        "07-02",
        "scrabble",
        "Estados Unidos",
        "Scrabble, palabras en cruce",
        "De dos a cuatro jugadores hacen rendir sus letras formando palabras enlazadas. De poco sirve el vocablo más sonoro si deja al vecino una colocación magnífica. En 1948, Alfred Butts cedió bajo licencia su juego a James Brunot, quien le dio el nombre actual.",
        STRONG + "scrabble/",
    ),
    (
        "09-02",
        "cluedo",
        "Gran Bretaña",
        "Cluedo, una pesquisa de salón",
        "Los invitados se vuelven investigadores. Cada cual procura resolver el misterio de la casa por eliminación. Hay que atender a las preguntas ajenas tanto como a las respuestas propias. Waddingtons publicó el juego en Gran Bretaña en 1949.",
        STRONG + "clue/",
    ),
    (
        "10-31",
        "bridge",
        "Canal de Panamá",
        "Aniversario del bridge de contrato",
        "Cuatro jugadores, en dos parejas, procuran cumplir o impedir el compromiso anunciado. El interés empieza antes de la primera baza: ¿hasta dónde se atreverá a llegar la pareja? Hoy hace 42 años que Harold Vanderbilt dio forma a esta modalidad a bordo del Finland.",
        "https://db.worldbridge.org/repository/tourn/estoril.05/Bulletin/Bul0906.htm",
    ),
    (
        "12-01",
        "candy",
        "Estados Unidos",
        "Candy Land, el turno de los pequeños",
        "En familia, los jugadores siguen una pista de colores hasta alcanzar la meta. Quien todavía no lee puede participar sin que un mayor le descifre cada jugada. Milton Bradley presentó el juego en Estados Unidos en 1949.",
        STRONG + "candy-land/",
    ),
]


class Command(BaseCommand):
    help = "Stage sourced games copy for individual review without signing it."

    @transaction.atomic
    def handle(self, *args, **options):
        for key, code, region, title, text, url in REVIEWS:
            issue, _ = Edition.objects.get_or_create(
                day=date.fromisoformat("1967-" + key)
            )
            article, created = Article.objects.get_or_create(
                seed="games67/" + code, defaults={"edition": issue, "version": 1}
            )
            if not created:
                continue
            revision = Revision.objects.create(
                article=article,
                number=1,
                title=title,
                body=text,
                category=Category.objects.get_or_create(name=SECTION)[0],
                place=Place.objects.get_or_create(name=region)[0],
                provenance="Reseña original · calendario editorial de juegos",
            )
            Citation.objects.create(
                revision=revision, source=Source.objects.get_or_create(url=url)[0]
            )
