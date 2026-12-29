"""Historical copy for the first follow-up to the 34 selections. Dates are in 1967."""

from copy import deepcopy

from .selection import selection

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


ADDITIONS = {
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
        "Tamaulipas", "Información nacional", "Daños en Matamoros y Reynosa al paso de Beulah",
        "Matamoros y Reynosa han sufrido graves daños al paso de Beulah, según un despacho de "
        "Associated Press procedente de Corpus Christi que publica hoy el Times-News de Twin Falls. "
        "El peligro de inundaciones persiste en el sur de Texas. A las aguas que bajan por los "
        "ríos a consecuencia de las lluvias se suman las del Golfo, que la marea empuja tierra "
        "adentro por los cauces. Según el mismo despacho, las autoridades de Texas dieron cuenta "
        "de una declaración de zona de desastre a lo largo de la frontera del río Bravo.",
        "Despacho de Associated Press · Times-News, Twin Falls, 21 de septiembre, portada · Fecha de publicación",
        "https://tfpl.sfo2.digitaloceanspaces.com/Newspapers/Times-News_TF248/PDF/1967_09_21.pdf#page=1"),
    "09-28": _story(
        "Nuevo León", "Universidad", "Abre la biblioteca de la Preparatoria 8",
        "Hoy se inauguró la biblioteca de la Preparatoria número 8. La escuela comenzó sus "
        "labores el 6 de septiembre en un local provisional de la Secundaria número 11, "
        "Dr. Jaime Torres Bodet.",
        "Dirección General de Bibliotecas, Preparatoria 8 · Inauguración del 28 de septiembre · Cronología universitaria, 6 de septiembre",
        "https://www.dgb.uanl.mx/index.php?mod=prepa8", UNIVERSITY),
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
