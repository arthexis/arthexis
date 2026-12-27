"""Review copy only. Running this import never grants publication approval."""

from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.annual.models import AlmanacNote, Film, FilmOpening

FEASTS = [
    (
        "11-30",
        "San Andrés apóstol",
        "Romanos 10:10-18; Mateo 4:18-22",
        "https://extraordinaryform.org/propers/1130StAndrewApostle1stD20.pdf",
    ),
    (
        "12-26",
        "San Esteban",
        "Hechos 6:8-10; Hechos 7:54-59; Mateo 23:34-39",
        "https://extraordinaryform.org/propers/1226StStephenMartyrD20.pdf",
    ),
    (
        "12-28",
        "Santos Inocentes",
        "Apocalipsis 14:1-5; Mateo 2:13-18",
        "https://extraordinaryform.org/propers/1228HolyInnocentsD20.pdf",
    ),
    (
        "01-13",
        "Bautismo del Señor",
        "Isaías 60:1-6; Juan 1:29-34",
        "https://extraordinaryform.org/propers/0113BaptismofOurLordD20.pdf",
    ),
    (
        "01-20",
        "Santos Fabián y Sebastián",
        "Hebreos 11:33-39; Lucas 6:17-23",
        "https://extraordinaryform.org/propers/0120StsFabian&SebastianMartyrsD20.pdf",
    ),
    (
        "07-01",
        "Preciosísima Sangre",
        "Hebreos 9:11-15; Juan 19:30-35",
        "https://extraordinaryform.org/propers/0701MostPreciousBloodD20.pdf",
    ),
    (
        "08-06",
        "Transfiguración del Señor",
        "2 Pedro 1:16-19; Mateo 17:1-9",
        "https://extraordinaryform.org/propers/0806TransfigurationD20.pdf",
    ),
    (
        "10-18",
        "San Lucas evangelista",
        "2 Corintios 8:16-24; Lucas 10:1-9",
        "https://extraordinaryform.org/propers/1018StLukeEvangelistD20.pdf",
    ),
    (
        "01-01",
        "Circuncisión del Señor · Octava de Navidad",
        "Tito 2:11-15; Lucas 2:21",
        "https://extraordinaryform.org/propers/0101CircumcisionD20.pdf",
    ),
    (
        "01-06",
        "Epifanía del Señor",
        "Isaías 60:1-6; Mateo 2:1-12",
        "https://extraordinaryform.org/propers/0106EpiphanyofOurLordD20.pdf",
    ),
    (
        "02-02",
        "Purificación de María",
        "Malaquías 3:1-4; Lucas 2:22-32",
        "https://extraordinaryform.org/propers/0202PurificationD20.pdf",
    ),
    (
        "03-26",
        "Domingo de Resurrección",
        "1 Corintios 5:7-8; Marcos 16:1-7",
        "https://extraordinaryform.org/propers/EasterD20.pdf",
    ),
    (
        "05-14",
        "Domingo de Pentecostés",
        "Hechos 2:1-11; Juan 14:23-31",
        "https://extraordinaryform.org/propers/PentecostD20.pdf",
    ),
    (
        "06-24",
        "Natividad de san Juan Bautista",
        "Isaías 49:1-3,5-7; Lucas 1:57-68",
        "https://extraordinaryform.org/propers/0624NativityStJohnBaptistD20.pdf",
    ),
    (
        "06-29",
        "San Pedro y san Pablo, apóstoles",
        "Hechos 12:1-11; Mateo 16:13-19",
        "https://extraordinaryform.org/propers/0629StsPeterandPaulApostlesD20.pdf",
    ),
    (
        "11-01",
        "Todos los Santos",
        "Apocalipsis 7:2-12; Mateo 5:1-12",
        "https://extraordinaryform.org/propers/1101AllSaintsD20.pdf",
    ),
    (
        "12-08",
        "Inmaculada Concepción de María",
        "Proverbios 8:22-35; Lucas 1:26-28",
        "https://extraordinaryform.org/propers/1208ImmaculateConception2ndD20.pdf",
    ),
    (
        "12-25",
        "Navidad · misa del día",
        "Hebreos 1:1-12; Juan 1:1-14",
        "https://extraordinaryform.org/propers/1225ChristmasDay3rdD20.pdf",
    ),
]

INE = "https://www.oaxaca.gob.mx/ieepo/wp-content/uploads/sites/75/2018/09/"
MEMORIES = [
    (
        "01-01",
        1861,
        "Jesús González Ortega entra en la Ciudad de México al frente del ejército liberal.",
        INE + "ENE_INEHRM.pdf",
    ),
    (
        "01-04",
        1846,
        "Mariano Paredes y Arrillaga asume la presidencia interina de México.",
        INE + "ENE_INEHRM.pdf",
    ),
    (
        "01-02",
        1871,
        "Muere Margarita Maza, compañera de Benito Juárez en los años de la Reforma.",
        INE + "ENE_INEHRM.pdf",
    ),
    (
        "01-11",
        1861,
        "Benito Juárez vuelve al centro de la capital. Una multitud acompaña a la comitiva por las calles.",
        "https://www.gob.mx/palacionacional/articulos/efemeride-historica-benito-juarez-regresa-a-la-capital?idiom=es",
    ),
    (
        "02-02",
        1848,
        "México y Estados Unidos firman el Tratado de Guadalupe Hidalgo, que pone fin a la guerra entre ambos países.",
        INE + "FEB_INEHRM.pdf",
    ),
    (
        "03-18",
        1938,
        "Lázaro Cárdenas decreta la expropiación de bienes de las compañías petroleras que operan en México.",
        "https://www.gob.mx/firco/articulos/expropiacion-petrolera?idiom=es",
    ),
    (
        "04-07",
        1948,
        "Entra en vigor la Constitución de la Organización Mundial de la Salud. La fecha da origen al Día Mundial de la Salud.",
        "https://www.who.int/about/history",
    ),
    (
        "04-12",
        1961,
        "Yuri Gagarin sale al espacio a bordo de la Vostok 1. Es el primer viaje espacial tripulado.",
        "https://www.nasa.gov/image-article/an-historic-day-human-spaceflight/",
    ),
    (
        "05-05",
        1862,
        "El ejército mexicano al mando de Ignacio Zaragoza detiene el avance francés en Puebla.",
        "https://www.gob.mx/sep/articulos/batalla-de-puebla-episodio-glorioso-de-nuestra-historia",
    ),
    (
        "06-26",
        1945,
        "Los delegados reunidos en San Francisco firman la Carta de las Naciones Unidas.",
        "https://www.un.org/en/about-us/un-charter",
    ),
    (
        "07-18",
        1872,
        "Muere en la Ciudad de México Benito Juárez, presidente de la República.",
        "https://www.gob.mx/defensa/documentos/18-de-julio-de-1872-aniversario-luctuoso-de-benito-juarez-garcia-benemerito-de-las-americas",
    ),
    (
        "08-24",
        1821,
        "Juan O’Donojú y Agustín de Iturbide suscriben en Veracruz los Tratados de Córdoba.",
        "https://www.gob.mx/defensa/documentos/24-de-agosto-de-1821-fueron-firmados-los-tratados-de-cordoba",
    ),
    (
        "09-01",
        1925,
        "Plutarco Elías Calles inaugura el Banco de México.",
        INE + "SEP_INEHRM.pdf",
    ),
    (
        "09-16",
        1810,
        "Miguel Hidalgo llama a los habitantes de Dolores a sumarse a la insurrección.",
        INE + "SEP_INEHRM.pdf",
    ),
    (
        "09-27",
        1821,
        "El Ejército Trigarante entra en la Ciudad de México. La capital presencia la consumación de la Independencia.",
        INE + "SEP_INEHRM.pdf",
    ),
    (
        "10-04",
        1957,
        "La Unión Soviética coloca en órbita el Sputnik 1, primer satélite artificial de la Tierra.",
        "https://www.nasa.gov/history/dawn-of-the-space-age/",
    ),
    (
        "10-05",
        1910,
        "El Plan de San Luis de Francisco I. Madero lleva esta fecha y convoca al levantamiento del 20 de noviembre.",
        INE + "OCT_INEHRM.pdf",
    ),
    (
        "10-24",
        1945,
        "Entra en vigor la Carta de San Francisco y nacen formalmente las Naciones Unidas.",
        "https://www.un.org/en/about-us/un-charter",
    ),
    (
        "11-20",
        1910,
        "Llega el día señalado por el Plan de San Luis para iniciar la insurrección contra el gobierno de Porfirio Díaz.",
        INE + "NOV_INEHRM.pdf",
    ),
    (
        "12-04",
        1829,
        "Nace en Durango Francisco Zarco, periodista y defensor de la causa liberal.",
        INE + "DIC_INEHRM.pdf",
    ),
    (
        "12-06",
        1810,
        "Miguel Hidalgo ratifica en Guadalajara la abolición de la esclavitud.",
        INE + "DIC_INEHRM.pdf",
    ),
    (
        "12-10",
        1948,
        "La Asamblea General de las Naciones Unidas proclama en París la Declaración Universal de Derechos Humanos.",
        "https://www.un.org/en/about-us/universal-declaration-of-human-rights/",
    ),
]

OPENINGS = [
    (
        "06-15",
        "Los alegres Aguilares",
        "México",
        "Antonio Aguilar interpreta a dos primos que se parecen como dos gotas de agua. Entre las salas del estreno figuran Mariscala y Carrusel.",
        "https://diccionariodedirectoresdelcinemexicano.com/directores-cine-mex/zacarias-nogaim-miguel/?jsf=jet-engine&pagenum=6",
    ),
    (
        "07-20",
        "Juego peligroso",
        "México",
        "Variedades y Carrusel presentan esta coproducción con Brasil. Luis Alcoriza dirige el episodio Divertimento.",
        "https://diccionariodedirectoresdelcinemexicano.com/directores-cine-mex/alcoriza-de-la-vega-luis/?jsf=jet-engine&pagenum=2",
    ),
    (
        "08-17",
        "Los caifanes",
        "México · Distrito Federal",
        "La película de Juan Ibáñez se estrenó en los cines Roble, Mariscala y Estrella.",
        "https://diccionariodedirectoresdelcinemexicano.com/antologia-peliculas/pelicula-los-caifanes-juan-ibanez-1967/",
    ),
    (
        "09-22",
        "Helga",
        "Alemania Occidental",
        "La película aborda la educación sexual. Las fuentes discrepan sobre la ciudad de estreno.",
        "https://www.filmportal.de/film/helga_5cc0c8faef8f4dde9669c53910d5b7ce",
    ),
    (
        "12-12",
        "Guess Who’s Coming to Dinner",
        "Estados Unidos",
        "Una pareja interracial anuncia sus planes de boda a la familia de ella.",
        "https://www.history.com/this-day-in-history/december-12/hepburn-tracy-and-poitier-star-in-guess-whos-coming-to-dinner",
    ),
    (
        "12-21",
        "The Graduate",
        "Estados Unidos · Nueva York",
        "Dos salas neoyorquinas reciben la película sobre un joven recién salido de la universidad.",
        "https://www.history.com/this-day-in-history/december-21/the-graduate-opens-in-new-york-makes-alfa-romeo-duetto-spider-famous",
    ),
]


class Command(BaseCommand):
    help = "Stage unapproved newspaper supplements without changing existing records."

    @transaction.atomic
    def handle(self, *args, **options):
        for key, title, refs, url in FEASTS:
            AlmanacNote.objects.get_or_create(
                issue=date.fromisoformat("1967-" + key),
                kind="feast",
                defaults={
                    "summary": title,
                    "passages": refs,
                    "source": url,
                    "year": 1967,
                },
            )
        for key, year, text, url in MEMORIES:
            AlmanacNote.objects.get_or_create(
                issue=date.fromisoformat("1967-" + key),
                kind="memory",
                defaults={"year": year, "summary": text, "source": url},
            )
        for key, title, market, text, url in OPENINGS:
            film, _ = Film.objects.get_or_create(
                original=title, defaults={"note": text}
            )
            FilmOpening.objects.get_or_create(
                film=film,
                territory=market,
                start=date.fromisoformat("1967-" + key),
                defaults={"source": url},
            )
