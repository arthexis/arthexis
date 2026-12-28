"""Issue dates and source credits for the sixth desk review."""

HERALDO = "El Heraldo de México"
SIEMPRE = "Siempre!"
WHITE_HOUSE = "Presidencia de los Estados Unidos"
SOLANA = "Rafael Solana"
CRITIC = "Armando de Maria y Campos"
PRESIDENT = "Lyndon B. Johnson"
PAPERS = {
    "The Humble Echo",
    "Brenham Banner-Press",
    "The Bellaire & Southwestern Texan",
    "The Bartlett Tribune and News",
}

CRITICS = [
    (
        "02-03",
        8516,
        "La mandrágora, de Maquiavelo, en el Teatro Coyoacán",
        "Maquiavelo en Coyoacán",
        "Al reseñar La mandrágora, el cronista invita a mirar más allá de la fama del autor. Encuentra atrevido y divertido el asunto de la comedia y destaca el cuidado con que lo trata Álvaro Arauz.",
    ),
    (
        "03-27",
        8535,
        "Federico García Lorca, banderín de combate de la situación actual española",
        "Lorca vuelve al debate en la prensa",
        "La columna Escenarios reúne comentarios aparecidos en España y México sobre el teatro de Federico García Lorca. Entre los ejemplos que recoge está Mariana Pineda en el Teatro Marquina de Madrid.",
    ),
    (
        "05-24",
        6376,
        "Proceso Oppenheimer de Heinar Kipphardt, dirige Xavier Rojas",
        "Una apuesta por renovar la cartelera",
        "Al ocuparse de Proceso Oppenheimer, Solana celebra que el director Xavier Rojas busque obras nuevas para el público mexicano. Recuerda entre sus anteriores elecciones una pieza de Edward Albee, ¿Quién teme a Virginia Woolf?",
    ),
    (
        "06-07",
        6377,
        "Picnic de William Inge, dirige Dimitrios Sarrás",
        "Picnic ante la prueba del tiempo",
        "A Rafael Solana, Picnic le parece ya algo anticuada. Con el tiempo, apunta, la obra de William Inge quizá encuentre su sitio junto a las de Tennessee Williams.",
    ),
    (
        "06-09",
        8553,
        "Centenario de Pirandello, III",
        "El hombre detrás del dramaturgo",
        "En la tercera entrega dedicada al centenario de Luigi Pirandello, Escenarios se detiene en la vida del escritor italiano. Para el cronista, las vicisitudes del autor ayudan a entender los conflictos de sus personajes.",
    ),
    (
        "08-10",
        8580,
        "[El vodevil]",
        "¿Qué entiende el público por vodevil?",
        "El nombre ha sobrevivido a varias modas. El cronista de Escenarios sostiene que el espectáculo al que hoy se llama vodevil se parece poco al que dio origen a la palabra.",
    ),
    (
        "08-30",
        8590,
        "Evocación del teatro rumano",
        "Un viajero entre bastidores",
        "En un alto de la temporada, el crítico de El Heraldo vuelve en su columna a los teatros de Rumania. Cuenta cómo las conversaciones con directores enriquecieron su visita a las salas.",
    ),
    (
        "12-09",
        8644,
        "Por los teatros del mundo",
        "La Linterna Mágica vista desde Bruselas",
        "Escenarios recoge el entusiasmo de los críticos del diario belga Le Soir ante la Linterna Mágica. La experiencia les lleva a situar al teatro checoslovaco entre los más originales de Europa.",
    ),
]

TEXAS = [
    (
        "07-13",
        None,
        "Humble",
        "The Humble Echo",
        1060131,
        1,
        "Un parque en lugar del viejo salón",
        "El ayuntamiento estudia transformar el terreno del salón de recreo y la piscina en un parque. El proyecto prevé renovar los vestidores y levantar instalaciones detrás del área verde.",
    ),
    (
        "09-27",
        None,
        "Harlingen",
        "Brenham Banner-Press",
        1647720,
        1,
        "El agua de Beulah a ambos lados del río Bravo",
        "Un despacho de UPI desde Harlingen describe el paso de la crecida por un canal de desvío. Las inundaciones alcanzan tanto el sur de Texas como el norte de México.",
    ),
    (
        "10-04",
        None,
        "Bellaire",
        "The Bellaire & Southwestern Texan",
        521385,
        3,
        "Bellaire encabeza la lista de semifinalistas",
        "Entre las escuelas del condado de Harris, Bellaire High reúne al mayor número de semifinalistas en el concurso de becas National Merit. Lamar ocupa el tercer lugar. Los aspirantes tienen por delante otra prueba.",
    ),
    (
        "12-21",
        None,
        "Bartlett",
        "The Bartlett Tribune and News",
        82230,
        1,
        "Un jurado de fuera para las fiestas del pueblo",
        "El club de jardinería Cornelia Wilson organizó el lunes su concurso de Navidad. Los jueces llegaron de otras localidades para valorar los arreglos en las categorías tradicional, religiosa y comercial.",
    ),
]


def periodicals():
    for day, code, headline, title, body in CRITICS:
        outlet, column, author = (
            (SIEMPRE, "Teatro", SOLANA)
            if code in (6376, 6377)
            else (HERALDO, "Escenarios", CRITIC)
        )
        yield (
            f"rhtm-{code}",
            day,
            None,
            title,
            body,
            "México",
            "opinion",
            outlet,
            f"{column} · RHTM {code}",
            headline,
            [f"https://criticateatral2021.org/html/resultado_bd.php?ID={code}"],
            [],
            [(author, author, False)],
        )
    for day, when, town, outlet, issue, page, title, body in TEXAS:
        yield (
            f"unt-{issue}",
            day,
            when,
            title,
            body,
            town + ", Texas",
            "report",
            outlet,
            f"Hoja {page} · UNT {issue}",
            "",
            [f"https://texashistory.unt.edu/ark:/67531/metapth{issue}/m1/{page}/"],
            [],
            [("UPI", "United Press International", True)] if issue == 1647720 else [],
        )
    yield (
        "punta-este",
        "04-14",
        "04-14",
        "Una meta comercial para América Latina",
        "Al cierre de la reunión de Punta del Este, Lyndon B. Johnson señala entre los compromisos de los mandatarios impulsar un mercado común latinoamericano. El presidente incluye también la modernización del campo y de la enseñanza.",
        "Punta del Este",
        "document",
        WHITE_HOUSE,
        "Declaración al término de la reunión · archivo UCSB",
        "Statement by the President Following the Close of the Meeting of American Chiefs of State at Punta del Este, Uruguay.",
        [
            "https://www.presidency.ucsb.edu/documents/statement-the-president-following-the-close-the-meeting-american-chiefs-state-punta-del"
        ],
        [PRESIDENT],
        [(PRESIDENT, PRESIDENT, False)],
    )
