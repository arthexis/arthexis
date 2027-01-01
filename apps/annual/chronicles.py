"""Historical copy following the 34 selections. Dates are in 1967."""

from copy import deepcopy

from .eighteenth_batch import STORIES as EIGHTEENTH_STORIES
from .eighth_batch import STORIES as EIGHTH_STORIES
from .eleventh_batch import STORIES as ELEVENTH_STORIES
from .fifteenth_batch import STORIES as FIFTEENTH_STORIES
from .fifth_batch import STORIES as FIFTH_STORIES
from .fourth_batch import STORIES as FOURTH_STORIES
from .fourteenth_batch import STORIES as FOURTEENTH_STORIES
from .nineteenth_batch import STORIES as NINETEENTH_STORIES
from .ninth_batch import STORIES as NINTH_STORIES
from .selection import selection
from .seventeenth_batch import STORIES as SEVENTEENTH_STORIES
from .seventh_batch import STORIES as SEVENTH_STORIES
from .sixteenth_batch import STORIES as SIXTEENTH_STORIES
from .sixth_batch import STORIES as SIXTH_STORIES
from .tenth_batch import STORIES as TENTH_STORIES
from .third_batch import STORIES
from .thirteenth_batch import STORIES as THIRTEENTH_STORIES
from .twentieth_batch import STORIES as TWENTIETH_STORIES
from .twenty_first_batch import STORIES as TWENTY_FIRST_STORIES
from .twenty_second_batch import STORIES as TWENTY_SECOND_STORIES
from .twenty_third_batch import STORIES as TWENTY_THIRD_STORIES
from .twenty_fourth_batch import STORIES as TWENTY_FOURTH_STORIES
from .twenty_fifth_batch import STORIES as TWENTY_FIFTH_STORIES
from .twenty_sixth_batch import STORIES as TWENTY_SIXTH_STORIES
from .twenty_seventh_batch import STORIES as TWENTY_SEVENTH_STORIES
from .twenty_eighth_batch import STORIES as TWENTY_EIGHTH_STORIES
from .twenty_ninth_batch import STORIES as TWENTY_NINTH_STORIES
from .thirtieth_batch import STORIES as THIRTIETH_STORIES
from .thirty_first_batch import STORIES as THIRTY_FIRST_STORIES
from .thirty_second_batch import STORIES as THIRTY_SECOND_STORIES
from .thirty_third_batch import STORIES as THIRTY_THIRD_STORIES
from .thirty_fourth_batch import STORIES as THIRTY_FOURTH_STORIES
from .thirty_fifth_batch import STORIES as THIRTY_FIFTH_STORIES
from .thirty_sixth_batch import STORIES as THIRTY_SIXTH_STORIES
from .thirty_seventh_batch import STORIES as THIRTY_SEVENTH_STORIES
from .thirty_eighth_batch import STORIES as THIRTY_EIGHTH_STORIES
from .thirty_ninth_batch import STORIES as THIRTY_NINTH_STORIES
from .twelfth_batch import STORIES as TWELFTH_STORIES

RACE = "https://www.formula1.com/en/results/1967/races/244/south-africa/race-result"
UNIVERSITY = "https://www.uanl.mx/antecedentes-historicos-1953-1973/"
GAMES = "https://www.athleticspanam.com/ver2/wp-content/uploads/2024/05/Pan-Am-Games-1967.pdf"
DEBATES = "https://cronica.diputados.gob.mx/DDebates/47/1er/Ord/"

EXPANSIONS = {
    "01-01": (
        "Las indulgencias parciales dejarán de expresarse en días o años. Así lo dispone Pablo VI "
        "en la constitución sobre las indulgencias fechada este primero de enero. La distinción "
        "que se conserva es la de parcial y plenaria, según se remita una parte o la totalidad "
        "de la pena temporal por pecados cuya culpa ya ha sido perdonada. Ambas pueden aplicarse "
        "en sufragio de los difuntos. Por regla general, la plenaria sólo se obtiene una vez al "
        "día. El documento prevé una excepción para quien se encuentra en trance de muerte. "
        "La parcial, en cambio, puede obtenerse varias veces en la misma jornada."
    ),
    "01-02": (
        "Con veintiséis segundos y cuatro décimas de ventaja sobre John Love, el mexicano Pedro "
        "Rodríguez ganó hoy el Gran Premio de Sudáfrica. En el circuito de Kyalami sólo dos coches "
        "cubrieron las ochenta vueltas de la prueba. Los dos eran Cooper, aunque con distinto "
        "motor. El de Rodríguez, marcado con el número 4, llevaba motor Maserati. El de Love, "
        "con el 17, un Climax. El vencedor empleó dos horas, cinco minutos y 45 segundos con "
        "nueve décimas. John Surtees, al volante de un Honda, terminó tercero, a una vuelta. "
        "Rodríguez se adjudica nueve puntos por la victoria, Love seis y Surtees cuatro."
    ),
    "02-19": (
        "Dos goles de Juan Dosal frente al Necaxa coronan al Toluca por primera vez campeón "
        "de Liga. Al cabo de catorce años en la primera división del futbol mexicano, los "
        "Diablos Rojos se llevan el título que hasta las últimas jornadas se disputaban con "
        "el América. A tres partidos del término de la temporada, los dos clubes marchaban "
        "parejos en puntos. El desenlace se decidió en esas tres fechas. Mientras el América "
        "cedía terreno con dos empates, el Toluca hilvanó tres triunfos. El de hoy, con Dosal "
        "como goleador, cerró la cuenta del campeonato de 1966 a 1967."
    ),
    "04-14": (
        "Al término de la reunión de presidentes americanos en Punta del Este, Lyndon B. Johnson "
        "señaló el establecimiento de un mercado común latinoamericano entre las empresas de "
        "mayor alcance para el continente. A juicio del presidente de los Estados Unidos, sus "
        "efectos se extenderían de la economía a la vida política y social. Mencionó también "
        "las obras que varios países podrían emprender en común para facilitar el tránsito de "
        "personas y mercancías y el intercambio de energía eléctrica. Entre los asuntos que "
        "reclaman atención inmediata señaló la producción de alimentos para una población en "
        "aumento, la enseñanza y la lucha contra el analfabetismo."
    ),
    "04-17": (
        "De Cabo Cañaveral salió hoy rumbo a la Luna el Surveyor III. Un cohete Atlas Centaur "
        "llevó el aparato a una órbita provisional alrededor de la Tierra antes de emprender "
        "el viaje lunar. Si consigue posarse suavemente en la superficie, la sonda podrá "
        "ensayar un trabajo de excavación. Por primera vez en esta serie de vuelos se ha "
        "instalado una pequeña pala cuyo alcance es de metro y medio a partir del vehículo. "
        "El instrumento está dispuesto para abrir zanjas de hasta dieciocho centímetros de "
        "profundidad. Una cámara de televisión completa el equipo científico que viaja a bordo."
    ),
    "09-26": (
        "Pablo VI cumple hoy setenta años. Giovanni Battista Montini nació el 26 de septiembre "
        "de 1897 en Concesio, en la provincia italiana de Brescia. Ordenado sacerdote en 1920, "
        "hizo estudios de filosofía y de derecho civil y canónico. En 1923 fue "
        "destinado a la nunciatura de Varsovia. Al año siguiente volvió "
        "a Roma para trabajar en la Secretaría de Estado. Durante sus años de servicio en "
        "el Vaticano enseñó también historia de la diplomacia pontificia. Fue arzobispo de "
        "Milán antes de su elección al pontificado el 21 de junio de 1963, cuando tomó el "
        "nombre de Pablo VI."
    ),
    "12-08": (
        "Pablo VI propone dedicar a la paz el próximo primero de enero. En un mensaje fechado "
        "hoy, el pontífice dirige la invitación a los hombres de buena voluntad y expresa el "
        "deseo de que la jornada se repita al comienzo de cada año civil. La primera fecha "
        "que señala es la del primer día de 1968. El Papa pide que la iniciativa encuentre "
        "acogida también fuera de la Iglesia católica. Deja a quienes decidan sumarse a la "
        "propuesta la elección de la forma de celebrarla, de acuerdo con las circunstancias "
        "propias de cada comunidad."
    ),
}


def expanded():
    """Keep the original credits and citations alongside the reviewed second versions."""
    baseline = selection()
    rows = {key: deepcopy(baseline[key]) for key in EXPANSIONS}
    for key, body in EXPANSIONS.items():
        rows[key]["body"] = body
    rows["01-02"]["refs"].append(RACE)
    return rows


def _story(place, section, title, body, evidence, *refs):
    return dict(place=place, section=section, title=title, body=body,
                refs=list(refs), credit="Síntesis de Arthexis · " + evidence)


def _games(title, body, page, event):
    return _story("Winnipeg", "Deportes", title, body,
                  f"Atletismo panamericano · Resultados de Winnipeg 1967 · {event}, p. {page}",
                  f"{GAMES}#page={page}")


def _press(issue, page):
    return (f"https://ufdcimages.uflib.ufl.edu/AA/00/06/55/27/{issue:05}/"
            f"AA00065527_{issue:05}.pdf#page={page}")


FIRST_BATCH = {
    "01-09": _story(
        "Monterrey", "El tiempo", "Nieve sobre Monterrey y sus alrededores",
        "Una fuerte nevada cubre hoy Monterrey y sus alrededores.",
        "Reconstrucción del 9 de enero · Graciela Salazar Reyna, La Preparatoria 8 y su tiempo · UANL, primera página",
        "https://memoria.uanl.mx/index.php/mu/article/download/170/170#page=1"),
    "05-30": _story(
        "Nuevo León", "Deportes", "Un gol por bando al abrirse el Estadio Universitario",
        "El Monterrey y el Atlético de Madrid empataron a un gol en el partido inaugural del "
        "Estadio Universitario. El nuevo campo tiene lugar para 55 mil espectadores.",
        "Cronología de la Universidad de Nuevo León · 30 de mayo, inauguración", UNIVERSITY),
    "07-29": _games(
        "Martínez llega cuarto en los diez mil metros",
        "El mexicano Juan Máximo Martínez cubrió los diez mil metros en 29 minutos y 27 segundos "
        "con dos décimas. Quedó cuarto, a cinco segundos y seis décimas de Tom Laris. El "
        "estadounidense Van Nelson ganó la prueba en 29 minutos y 17 segundos con cuatro décimas.",
        7, "10 000 m, 29 de julio"),
    "08-02": _games(
        "Bronce para Juan Máximo Martínez en los cinco mil",
        "La misma marca de 13 minutos y 54 segundos figura en el registro de los dos corredores "
        "que siguieron a Van Nelson en la final de cinco mil metros. La clasificación da el "
        "segundo lugar al estadounidense Lou Scott y el tercero al mexicano Juan Máximo Martínez. "
        "Nelson, vencedor también de los diez mil el sábado pasado, hizo hoy 13 minutos y "
        "47 segundos con cuatro décimas.", 7, "5 000 m, 2 de agosto"),
    "08-04": _games(
        "Enriqueta Basilio, cuarta en su serie",
        "La mexicana Enriqueta Basilio Sotelo ocupó el cuarto sitio en la primera serie de "
        "los 80 metros con vallas. Cubrió la distancia en 11 segundos y ocho décimas. "
        "La estadounidense Mammie Rallins ganó la serie en once segundos.", 14, "80 m con vallas, 4 de agosto"),
    "08-05": _games(
        "Alfredo Peñaloza conquista el bronce en el maratón",
        "El mexicano Alfredo Peñaloza Carmona se clasificó tercero en el maratón panamericano "
        "con un tiempo de dos horas, 27 minutos y 48 segundos con dos décimas. El triunfo fue "
        "para el canadiense Andy Boychuk. La medalla de plata correspondió a Colombia.",
        7, "Maratón, 5 de agosto"),
    "08-09": _story(
        "Nuevo León", "Universidad", "Ciencias Biológicas adquiere rango de Facultad",
        "La Escuela de Ciencias Biológicas de la Universidad de Nuevo León tiene desde hoy "
        "categoría de Facultad.", "Cronología de la Universidad de Nuevo León · 9 de agosto", UNIVERSITY),
    "09-02": _story(
        "Distrito Federal", "Política y diplomacia", "Saludo de Venezuela en la Cámara de Diputados",
        "El presidente de la Cámara de Diputados de Venezuela tomó hoy la palabra ante los "
        "legisladores mexicanos. Lo acompañó el embajador de México en aquel país. El visitante, "
        "que llegó anoche a la capital después de atender compromisos en Europa, recordó los "
        "lazos que lo unen a México. Aquí nacieron algunos de sus hijos y aquí estudiaron "
        "también algunos de ellos, dijo al agradecer la recepción que le dispensó la Cámara. "
        "Tras evocar pasajes de la historia de México, el legislador hizo llegar a la asamblea "
        "un saludo del pueblo venezolano al de México. El diputado Ignacio González Rubio contestó al visitante.",
        "Diario de los Debates · Cámara de Diputados, 2 de septiembre, núm. 16, II y IV",
        DEBATES + "19670902.html"),
    "09-18": _story(
        "Nuevo León", "Universidad", "Piden cooperación para los laboratorios universitarios",
        "El Patronato Pro Laboratorios y Talleres Centrales de la Universidad de Nuevo León "
        "emprende hoy una campaña de cooperación. En el organismo participan representantes "
        "de la industria, el comercio y la banca. Se busca dotar de equipo a todas las facultades.",
        "Cronología de la Universidad de Nuevo León · 18 de septiembre", UNIVERSITY),
    "09-21": _story(
        "Tamaulipas", "Información nacional", "Beulah deja daños en la frontera del río Bravo",
        "En la margen mexicana del río Bravo, Matamoros y Reynosa han sufrido graves daños al paso de Beulah. "
        "Así lo informa Associated Press en un despacho de Corpus Christi que publica hoy el Times-News de Twin Falls. "
        "El peligro de inundaciones persiste en el sur de Texas. A las aguas que bajan por los "
        "ríos a consecuencia de las lluvias se suman las del Golfo, que la marea empuja tierra "
        "adentro por los cauces. Según el mismo despacho, el Departamento de Estado norteamericano anunció por conducto de funcionarios de Texas la declaración "
        "de una zona de desastre a lo largo de la frontera fluvial.",
        "Despacho de Associated Press · Times-News, Twin Falls, 21 de septiembre, portada, última columna del despacho · Fecha de publicación",
        "https://tfpl.sfo2.digitaloceanspaces.com/Newspapers/Times-News_TF248/PDF/1967_09_21.pdf#page=1"),
    "09-28": _story(
        "Nuevo León", "Universidad", "Abre la biblioteca de la Preparatoria 8",
        "Hoy se inauguró la biblioteca de la Preparatoria número 8.",
        "Dirección General de Bibliotecas de la UANL · Preparatoria 8 · Inauguración del 28 de septiembre de 1967",
        "https://www.dgb.uanl.mx/index.php?mod=prepa8"),
    "12-22": _story(
        "Distrito Federal", "Política nacional", "Proponen una condecoración con el nombre de Hidalgo",
        "La Cámara de Diputados recibió hoy una iniciativa presidencial para instituir la "
        "condecoración Miguel Hidalgo. De aprobarse el proyecto, la presea sería la más alta "
        "distinción que conceda el país y se reservaría a mexicanos. Se proponen tres grados, "
        "cada uno con medalla de oro. Quien recibiera la distinción en uno de los dos grados "
        "inferiores podría alcanzar más adelante el inmediato superior si reuniese nuevos "
        "méritos. La exposición de motivos pide amplia participación popular en la propuesta "
        "de candidatos. La Cámara turnó la iniciativa a comisiones y ordenó su impresión.",
        "Diario de los Debates · Cámara de Diputados, 22 de diciembre, núm. 46, III y proyecto, arts. 2 a 5",
        DEBATES + "19671222.html"),
}

# One item per edition previously limited to Diario Oficial.
SECOND_BATCH = {
    "01-12": _story(
        "Aguascalientes", "Vida local", "Las estudiantinas reúnen al público en el Jardín del Encino",
        "Las bancas del Jardín del Encino recibieron anoche a un numeroso público para oír a las "
        "estudiantinas. Entre los asistentes, en primera fila, se encontraban miembros del patronato que "
        "organiza las fiestas del centenario del Instituto de Ciencias. El Sol del Centro publica hoy "
        "una fotografía de la concurrencia. La noche de música forma parte de los festejos que "
        "comenzaron esta semana en Aguascalientes, precisamente cuando una nevada, en la madrugada del "
        "miércoles, vino a alterar el aspecto de la ciudad.",
        "El Sol del Centro, 12 de enero de 1967, sección 1, p. 5 · Pie de foto del acto del 11, "
        "reproducido por Jorge Alejandro Cardona Félix y Ana Victoria Velázquez Díaz, UAA, imagen 8",
        "https://bovedacontreras.uaa.mx/wp-content/uploads/2023/08/014-FESTEJOS-DEL-CENTENARIO-DEL-IACT-EN-1967.-UN-ANALISIS-HEMEROGRAFICO.pdf#page=32"),
    "02-16": _story(
        "Santiago de Chile", "Cine", "Se habla de otra aventura de Juan Charrasqueado",
        "¿Volverá Juan Charrasqueado a la pantalla? La Nación de Santiago recoge hoy en sus noticias del "
        "cine mexicano un proyecto que llevaría por título Los amores de Juan Charrasqueado. El nombre "
        "que adelanta el diario para encarnar al personaje es el de Julio Alemán. En la misma columna se "
        "habla de la posible participación de Ana Martin, Emilio Fernández y Alma Delia Fuentes. Quedan "
        "en el terreno de las conjeturas tanto el reparto como la realización de la cinta.",
        "La Nación, Santiago de Chile, 16 de febrero de 1967, p. 26 · Notas del Cine Mexicano · Proyecto "
        "sin fecha, firma sin verificar",
        "https://culturadigital.udp.cl/dev/wp-content/uploads/2023/07/LN_1967_02_16.pdf#page=26"),
    "02-20": _story(
        "Madrid", "Cine", "El cine de Francisco del Villar llega al Ateneo de Madrid",
        "El Cine Club del Ateneo de Madrid presentó hoy en su salón de actos El tejedor de milagros, "
        "película mexicana de Francisco del Villar producida por Sagitario Films. De una semana a otra "
        "ha cambiado por completo el programa de los lunes. El día 13 correspondió la pantalla a los "
        "aficionados, con ocho películas experimentales en cinta de ocho milímetros. La primera sesión "
        "de febrero había traído al Ateneo una producción de los estudios de Praga, La reineta dorada.",
        "Reconstrucción del 20 de febrero de 1967 · Ateneo de Madrid, programa de mano del Cine Club y "
        "Memoria 1962–1967, sesiones del 6, 13 y 20 de febrero",
        "https://archivo.ateneodemadrid.com/index.php/informationobject/browse?collection=23926&creators=353&names=173311&sort=alphabetic&sortDir=desc&topLod=0&view=card",
        "https://old.ateneodemadrid.com/content/download/15386/138228/file/Memoria%201962-1967%20web.pdf#page=126"),
    "06-03": _story(
        "México, D. F.", "Escenarios", "Hershl Gendel traerá al salón de la Kehilá el humor de Nueva York",
        "El domingo 11, a las ocho de la noche, Hershl Gendel ofrecerá una sola función en el salón "
        "grande de la Kehilá Ashkenazi. A los cuentos y monólogos de Sholem Aleijem y Moishe Nadir "
        "seguirá una serie de escenas del propio Gendel sobre la vida de los judíos de Nueva York. Habrá "
        "también lugar para el ingenio popular en lengua yiddish. El programa que da a conocer el "
        "Departamento de Cultura incluye un apartado dedicado al origen de las expresiones que han "
        "pasado de boca en boca.",
        "Prensa Israelita, México, 1967-06-03, PDF 11 · Anuncio del Departamento de Cultura, Kehilá "
        "Ashkenazi · Función prevista el 11 de junio",
        _press(608, 11)),
    "06-08": _story(
        "México, D. F.", "Artes", "Cuevas descubre un mural sobre los tejados de la Zona Rosa",
        "Para ver la nueva obra de José Luis Cuevas hubo que levantar la vista en la esquina de Génova y "
        "Londres. El dibujante eligió una azotea de la Zona Rosa para presentar esta tarde su Mural "
        "efímero. La cita era a las seis y media. Entre la concurrencia que se agolpó en las calles, el "
        "propio autor tuvo que abrirse paso a pie, tras dejar su motocicleta a varias cuadras. Unos "
        "aplaudieron a Cuevas y otros lo increparon. El cartel con que había anunciado la presentación "
        "llevaba un autorretrato dentro de un círculo.",
        "Reconstrucción del 8 de junio de 1967 · José Luis Cuevas, El mural efímero, entradas del 2 y 9 "
        "de junio, Letras Libres, 28 de febrero de 1999 · UNAM, PDF p. 82",
        "https://letraslibres.com/revista/el-mural-efimero/",
        "https://tesiunamdocumentos.dgb.unam.mx/ptd2019/septiembre/0796071/0796071.pdf#page=82"),
    "07-08": _story(
        "México, D. F.", "Cine", "Monsiváis pasará de la radio a la tribuna para hablar de cine",
        "Los oyentes de El cine y la crítica podrán escuchar el lunes a Carlos Monsiváis en persona. El "
        "Instituto Cultural Mexicano Israelí anuncia para el día 10, a las ocho de la noche, una "
        "conferencia de entrada libre en la que el escritor examinará la situación del cine en México. "
        "Monsiváis lleva siete años ante el micrófono de Radio Universidad con su programa de crítica "
        "cinematográfica. Colabora además en el suplemento cultural de Siempre! y en la Revista de la "
        "Universidad. Entre los trabajos que dice tener en preparación figura una historia del cine "
        "mexicano.",
        "Prensa Israelita, México, 1967-07-08, PDF 9 · ¿Qué pasa con el cine en México? · Anuncio sin "
        "firma visible para el 10 de julio",
        _press(613, 9)),
    "07-15": _story(
        "Jerusalén", "Artes", "Acuarelas argentinas en un centro para la juventud de Jerusalén",
        "Una colección de acuarelas del pintor argentino Juan Dell’Acqua se exhibió en los salones del "
        "Centro Cultural Internacional para la Juventud de Jerusalén. Según informa hoy Prensa Israelita "
        "de México, el Instituto Central de Relaciones Culturales Israel-Iberoamérica, España y Portugal "
        "mantuvo en pie su proyecto de llevar a la sala la obra del acuarelista pese a las recientes "
        "hostilidades. Correspondió al embajador argentino declarar abierta la muestra.",
        "Prensa Israelita, México, 1967-07-15, PDF 2 · Muestra de pintura argentina en Jerusalén · Nota "
        "sin firma visible, inauguración anterior sin fecha precisa",
        _press(614, 2)),
    "07-21": _story(
        "Nueva York", "Cine y teatro", "Muere Basil Rathbone, el Sherlock Holmes de la pantalla",
        "Basil Rathbone, a quien los espectadores identificaban desde hacía años con la figura de "
        "Sherlock Holmes, murió hoy en Nueva York a los 75 años. En las aventuras cinematográficas del "
        "detective inglés tuvo por compañero a Nigel Bruce en el papel del doctor Watson. Mucho antes de "
        "formar esa pareja, Rathbone había hecho su aprendizaje en los escenarios. Nacido en "
        "Johannesburgo y educado en Inglaterra, se incorporó en 1911 a la compañía teatral de un primo "
        "suyo. Todavía en marzo se presentó en Beverly Hills con un programa de anécdotas, poesía y "
        "lecturas de Shakespeare.",
        "Reconstrucción del 21 de julio de 1967 · Los Angeles Times, Hollywood Star Walk y obituario del "
        "22 de julio de 1967, firmado por Art Berman",
        "https://projects.latimes.com/hollywood/star-walk/basil-rathbone/",
        "https://www.latimes.com/local/obituaries/archives/la-me-basil-rathbone-19670722-snap-story.html"),
    "08-12": _story(
        "México, D. F.", "Música", "Cinco conciertos para el festival de música y canto yiddish",
        "Del coro infantil a la música de cámara irá el programa del sexto festival de música y canto "
        "yiddish que anuncian Bellas Artes y la Kehilá Ashkenazi. El jueves 17 abrirá el ciclo el coro "
        "de la Unión Sefaradí en el Conservatorio Nacional. Para el sábado 26 se reserva el Palacio de "
        "Bellas Artes, donde se anuncia al tenor Jean Peerce con el coro Hazamir. Las tres citas "
        "restantes serán en el Conservatorio. Se anuncian coros para el 31 de agosto, música de cámara "
        "para el 7 de septiembre y un recital de Netania Dovrath para el 14.",
        "Prensa Israelita, México, 1967-08-12, PDF 2 · Anuncio del INBA y del Departamento de Cultura de "
        "la Kehilá Ashkenazi · Programa del 17 de agosto al 14 de septiembre",
        _press(618, 2)),
    "08-16": _story(
        "México, D. F.", "Danza", "Susana Benavides, entre las figuras del Ballet Clásico de México",
        "El Sol de México señala hoy a Susana Benavides como una de las revelaciones del año en la danza "
        "clásica. La bailarina figura en el elenco del Ballet Clásico de México junto con Laura "
        "Urdapilleta, Sonia Castañeda y Jorge Cano. Entre las próximas actuaciones de Benavides se "
        "anuncian dos obras de muy distinto repertorio, La amapola roja y La bella durmiente del bosque.",
        "Referencia indirecta · El Sol de México, 16 de agosto de 1967, Susana Benavides; una "
        "revelación, sin autor consignado · INBA, PDF p. 61, notas 93–94 · Actuaciones previstas sin día "
        "preciso",
        "https://inbadigital.bellasartes.gob.mx/jspui/bitstream/11271/876/1/382invpubinst.pdf#page=61"),
    "09-23": _story(
        "México, D. F.", "Crítica musical", "Las canciones de Netania Dovrath, preferidas de la crítica de Prensa Israelita",
        "De los dos recitales de Netania Dovrath, el del martes 12 en Bellas Artes y el del jueves 14 en "
        "el Conservatorio Nacional, la reseña que publica hoy Prensa Israelita guarda especial recuerdo "
        "de las canciones en yiddish. Quien firma con las iniciales S. K. prefiere estas piezas a las "
        "arias y encuentra en la interpretación de A Dudele inflexiones que dan nueva vida a una melodía "
        "familiar. La soprano cantó también en polaco y en hebreo. Con su actuación concluyó el sexto "
        "festival de música y canto yiddish, compuesto este año de cinco conciertos.",
        "Prensa Israelita, México, 1967-09-23, PDF 6 · S. K., Netania Dovrath sinónimo de armonía · "
        "Recitales del 12 y 14 de septiembre",
        _press(624, 6)),
    "10-23": _story(
        "Puebla", "Industria", "Sale de la nueva planta de Puebla el primer Sedán",
        "La planta poblana de Volkswagen de México terminó hoy el montaje de su primer Sedán. El "
        "automóvil tiene ya una historia industrial en el Estado de México. En Xalostoc comenzó a "
        "trabajar en 1962 la Promotora Mexicana de Automóviles, que dos años después tomó el nombre de "
        "Volkswagen de México. Hasta el año pasado se habían construido en Xalostoc más de cincuenta mil "
        "coches de este modelo. Mientras se armaban allí los Sedanes se preparaba la construcción de la "
        "fábrica que hoy da su primera unidad en Puebla.",
        "Reconstrucción del 23 de octubre de 1967 · Volkswagen de México, Historia del VW Sedan, PDF p. "
        "8 · Primer ensamble en la nueva planta",
        "https://www.vw.com.mx/idhub/content/dam/onehub_pkw/importers/mx/legal/informacion-corporativa/descargables/Historia%20del%20VW%20Sedan%202018.pdf#page=8"),
    "11-11": _story(
        "México, D. F.", "Música", "Una matiné más para la orquesta juvenil de Israel",
        "La Orquesta Sinfónica Nacional Juvenil de Israel, Gadna, ofrecerá un concierto adicional en la "
        "capital el domingo 19 de noviembre. La función, anunciada para las once y media de la mañana en "
        "el salón de actos de la Kehilá Ashkenazi, estará a cargo de su director titular. El Directorio "
        "Territorial del Keren Hayesod en México, que solicitó la nueva audición, dirige la invitación "
        "en particular a los jóvenes. Figuran como patrocinadores el Instituto Nacional de Bellas Artes "
        "y la Embajada de Israel en México.",
        "Prensa Israelita, México, 1967-11-11, PDF 14 · Directorio Territorial del Keren Hayesod en "
        "México, Concierto adicional · Anuncio para el 19 de noviembre",
        _press(630, 14)),
    "11-15": _story(
        "México", "Sociedad", "México, entre los destinatarios de una propuesta de Alcohólicos Anónimos",
        "Una carta enviada hoy a representantes de trece países y regiones, entre ellos México, "
        "propone a las juntas de Alcohólicos Anónimos dar los primeros pasos para organizar una "
        "conferencia de servicio mundial. En octubre, "
        "Bill W. presentó el proyecto a la junta de los Estados Unidos y el Canadá, que le dio su "
        "aprobación. El memorándum plantea la posibilidad de que, andando el tiempo, los miembros de la "
        "agrupación en el resto del mundo lleguen a ser más numerosos que los de esos dos países juntos.",
        "Reconstrucción del envío del 15 de noviembre de 1967 · AA México, cronología y boletín 233, "
        "p. 7 · Informe de la 69.ª Conferencia de Servicios Generales, PDF p. 8 · Sin fecha de recepción",
        "https://www.aamexico.org/archivos_linea_texto_1960.php",
        "https://area15aa.org/wp-content/uploads/2019/10/69th-GSC-Final-Report-Anonymity-Protected-English-8-1-19-1.pdf#page=8",
        "https://aamexico.org/assete/boletines/2970/233_A2970.pdf#page=7"),
    "11-28": _story(
        "México, D. F.", "Educación", "Conmemoran en el Politécnico la ley de instrucción pública de 1867",
        "En el auditorio del Instituto Politécnico Nacional se conmemoró hoy, a pocos días de cumplirse "
        "el siglo, la ley de instrucción pública del 2 de diciembre de 1867. Agustín Yáñez fue el orador "
        "del acto, al que asistió el presidente de la República. El ordenamiento nació de los trabajos "
        "que Benito Juárez encomendó a su ministro de Justicia e Instrucción Pública, Antonio Martínez "
        "de Castro. Entre las instituciones que tuvieron su origen en la reforma de aquellos años figura "
        "la Escuela Nacional Preparatoria.",
        "Reconstrucción del 28 de noviembre de 1967 · Trayectoria de Agustín Yáñez, acto del centenario "
        "· UNAM, La conformación de la legislación educativa mexicana, PDF p. 36",
        "https://agustinyanez.com/phone/trayectoria.html",
        "https://web.anuies.mx/aml/wp-content/uploads/sites/20/2021/01/DES010YANCUV1975.pdf#page=7",
        "https://tesiunamdocumentos.dgb.unam.mx/ppt2002/0305491/0305491.pdf#page=36"),
    "12-16": _story(
        "México, D. F.", "Cultura", "León Felipe tomó la palabra por los premiados en Bellas Artes",
        "Un poeta, un arquitecto y pintor y un hombre de ciencia recibieron los premios Elías Sourasky "
        "de este año. El secretario de Educación Pública, Agustín Yáñez, entregó los galardones a León "
        "Felipe, Juan O’Gorman y Jesús Alanís Ramírez el lunes 11 en la sala Manuel M. Ponce del Palacio "
        "de Bellas Artes. A cada uno correspondieron cincuenta mil pesos y un diploma. Según la "
        "información que publica hoy Prensa Israelita, fue León Felipe quien habló en nombre de los "
        "tres. El poeta leyó también varios poemas suyos ante la concurrencia.",
        "Prensa Israelita, México, 1967-12-16, PDF 7, 8 · Entrega de Premios Elías Sourasky y Entre "
        "nosotros · Sin firma individual visible · Acto del 11 de diciembre",
        _press(635, 7),
        _press(635, 8)),
}

THIRD_BATCH = {day: _story(*record) for day, record in STORIES.items()}

FOURTH_BATCH = {day: _story(*record) for day, record in FOURTH_STORIES.items()}

FIFTH_BATCH = {day: _story(*record) for day, record in FIFTH_STORIES.items()}

SIXTH_BATCH = {day: _story(*record) for day, record in SIXTH_STORIES.items()}

SEVENTH_BATCH = {day: _story(*record) for day, record in SEVENTH_STORIES.items()}

EIGHTH_BATCH = {day: _story(*record) for day, record in EIGHTH_STORIES.items()}

NINTH_BATCH = {day: _story(*record) for day, record in NINTH_STORIES.items()}

TENTH_BATCH = {day: _story(*record) for day, record in TENTH_STORIES.items()}

ELEVENTH_BATCH = {day: _story(*record) for day, record in ELEVENTH_STORIES.items()}

TWELFTH_BATCH = {day: _story(*record) for day, record in TWELFTH_STORIES.items()}

ADDITIONS = FIRST_BATCH | SECOND_BATCH | THIRD_BATCH | FOURTH_BATCH | FIFTH_BATCH | SIXTH_BATCH | SEVENTH_BATCH | EIGHTH_BATCH | NINTH_BATCH | TENTH_BATCH | ELEVENTH_BATCH | TWELFTH_BATCH

# Existing dates keep their original seed, even when another piece shares the date.
THIRTEENTH_BATCH = {key: _story(*record) for key, record in THIRTEENTH_STORIES.items()}
FOURTEENTH_BATCH = {key: _story(*record) for key, record in FOURTEENTH_STORIES.items()}
FIFTEENTH_BATCH = {key: _story(*record) for key, record in FIFTEENTH_STORIES.items()}
SIXTEENTH_BATCH = {key: _story(*record) for key, record in SIXTEENTH_STORIES.items()}
SEVENTEENTH_BATCH = {key: _story(*record) for key, record in SEVENTEENTH_STORIES.items()}
EIGHTEENTH_BATCH = {key: _story(*record) for key, record in EIGHTEENTH_STORIES.items()}
NINETEENTH_BATCH = {key: _story(*record) for key, record in NINETEENTH_STORIES.items()}
TWENTIETH_BATCH = {key: _story(*record) for key, record in TWENTIETH_STORIES.items()}
TWENTY_FIRST_BATCH = {key: _story(*record) for key, record in TWENTY_FIRST_STORIES.items()}
TWENTY_SECOND_BATCH = {key: _story(*record) for key, record in TWENTY_SECOND_STORIES.items()}
TWENTY_THIRD_BATCH = {key: _story(*record) for key, record in TWENTY_THIRD_STORIES.items()}
TWENTY_FOURTH_BATCH = {key: _story(*record) for key, record in TWENTY_FOURTH_STORIES.items()}
TWENTY_FIFTH_BATCH = {key: _story(*record) for key, record in TWENTY_FIFTH_STORIES.items()}
TWENTY_SIXTH_BATCH = {key: _story(*record) for key, record in TWENTY_SIXTH_STORIES.items()}
TWENTY_SEVENTH_BATCH = {key: _story(*record) for key, record in TWENTY_SEVENTH_STORIES.items()}
TWENTY_EIGHTH_BATCH = {key: _story(*record) for key, record in TWENTY_EIGHTH_STORIES.items()}
TWENTY_NINTH_BATCH = {key: _story(*record) for key, record in TWENTY_NINTH_STORIES.items()}
THIRTIETH_BATCH = {key: _story(*record) for key, record in THIRTIETH_STORIES.items()}
THIRTY_FIRST_BATCH = {key: _story(*record) for key, record in THIRTY_FIRST_STORIES.items()}
THIRTY_SECOND_BATCH = {key: _story(*record) for key, record in THIRTY_SECOND_STORIES.items()}
THIRTY_THIRD_BATCH = {key: _story(*record) for key, record in THIRTY_THIRD_STORIES.items()}
THIRTY_FOURTH_BATCH = {key: _story(*record) for key, record in THIRTY_FOURTH_STORIES.items()}
THIRTY_FIFTH_BATCH = {key: _story(*record) for key, record in THIRTY_FIFTH_STORIES.items()}
THIRTY_SIXTH_BATCH = {key: _story(*record) for key, record in THIRTY_SIXTH_STORIES.items()}
THIRTY_SEVENTH_BATCH = {key: _story(*record) for key, record in THIRTY_SEVENTH_STORIES.items()}
THIRTY_EIGHTH_BATCH = {key: _story(*record) for key, record in THIRTY_EIGHTH_STORIES.items()}
THIRTY_NINTH_BATCH = {key: _story(*record) for key, record in THIRTY_NINTH_STORIES.items()}
