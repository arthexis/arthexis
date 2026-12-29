"""Batch XVI. Original reconstructions dated by event, document or publication."""

STORIES = {
    ("01-05", "mexico-suiza"): (
        "Ciudad de México", "Deportes",
        "Dos goles de Borja en el triunfo de México sobre Suiza",
        "La selección mexicana venció hoy a la de Suiza por tres goles a cero en el "
        "Estadio Azteca. Vicente Pereda puso en ventaja al conjunto nacional al comenzar el "
        "partido. Con esa sola anotación se fueron los equipos al descanso. Enrique Borja, "
        "de la Universidad, amplió la diferencia en la segunda parte y volvió a marcar poco "
        "antes del silbatazo final.",
        "Reconstrucción del 5 de enero de 1967 · Federación Suiza de Futbol y RSSSF, Mexico "
        "International Results Details 1960–1969. Las fichas difieren en el minuto de los "
        "dos primeros goles.",
        "https://www.ubs-football-cup.ch/sfv/nationalteams/a-team/statistik-und-resultate.aspx/tg-549638/",
        "https://www.rsssf.org/tablesm/mex-intres6069.html",
    ),
    ("07-04", "onu-jerusalen"): (
        "Nueva York", "Mundo",
        "México respalda en la ONU una resolución sobre Jerusalén",
        "México figuró entre los 99 países que votaron hoy a favor de la resolución "
        "sobre Jerusalén. Hubo veinte abstenciones y ningún voto en contra. La Asamblea "
        "General considera inválidas las medidas adoptadas por Israel para cambiar la "
        "condición de la ciudad y pide que las revoque. El secretario general deberá "
        "informar en el plazo de una semana a la Asamblea y al Consejo de Seguridad.",
        "Reconstrucción del 4 de julio de 1967 · Naciones Unidas, resolución 2253 (ES-V). "
        "Voto mexicano y recuento según la Biblioteca Digital de la ONU a partir del "
        "acta A/PV.1548.",
        "https://www.un.org/unispal/en/document/auto-insert-187842",
        "https://digitallibrary.un.org/record/617000",
    ),
    ("07-31", "unam-humanidades"): (
        "Ciudad de México", "Educación",
        "Rectoría da su conformidad a un departamento de humanidades en Ingeniería",
        "La Facultad de Ingeniería de la Universidad Nacional tiene el visto bueno de "
        "la Rectoría para organizar un Departamento de Materias Humanísticas. En oficio "
        "fechado hoy, el rector Javier Barros Sierra comunica al director de la Facultad, "
        "Manuel Paulín, que no ve inconveniente en la creación de la dependencia.",
        "Reconstrucción del 31 de julio de 1967 · UNAM, Ingeniería, Plan de desarrollo "
        "2019–2023 de la División de Ciencias Sociales y Humanidades, página digital 10. "
        "Referencia indirecta al oficio del rector. Fecha del documento.",
        "https://www.ingenieria.unam.mx/planeacion/eg/documentos/plan1923/PDD_DCSyH.pdf#page=10",
    ),
    ("08-12", "rayados-chivas"): (
        "México", "Deportes",
        "Sampaio rescata un punto para el Monterrey",
        "A los quince minutos de juego, Javier Valdivia dio la ventaja al Guadalajara. "
        "Los tapatíos conservaron el uno a cero hasta el descanso, pero apenas transcurrieron "
        "ocho minutos del segundo tiempo cuando Olinto Sampaio Rubini igualó para el "
        "Monterrey. El encuentro de liga terminó a un gol por bando.",
        "Reconstrucción del 12 de agosto de 1967 · RSSSF, Mexico 1967/68, liga, "
        "Monterrey–Guadalajara. Recopilación de José de Jesús Mora Rivera, Joel González "
        "Romero, Erik Francisco Lugo y Martín Toscano.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("08-13", "bonnie-clyde"): (
        "Nueva York", "Cine",
        "Dos salas de Nueva York presentan Bonnie and Clyde",
        "Los cines Murray Hill y Forum de Nueva York presentan desde hoy Bonnie and Clyde. "
        "En la película, dirigida por Arthur Penn, Faye Dunaway y Warren Beatty dan vida "
        "a la pareja que da nombre a la cinta.",
        "Reconstrucción del 13 de agosto de 1967 · David Hudson, «Bonnie and Clyde at "
        "Fifty», The Criterion Collection, 13 de agosto de 2017. Apertura en Nueva York.",
        "https://www.criterion.com/current/posts/4827-the-daily-bonnie-and-clyde-at-fifty",
    ),
    ("10-01", "watkins-glen"): (
        "Watkins Glen, Nueva York", "Deportes",
        "Clark y Hill dan a Lotus los dos primeros puestos en Watkins Glen",
        "Jim Clark ganó el Gran Premio de los Estados Unidos en dos horas, tres minutos, "
        "trece segundos y dos décimas. Sólo seis segundos y tres décimas después cruzó "
        "la meta Graham Hill, su compañero de equipo. Los dos Lotus Ford fueron los únicos "
        "que cubrieron las 108 vueltas de la prueba. Denny Hulme, tercero con un Brabham "
        "Repco, quedó a una vuelta.",
        "Reconstrucción del 1 de octubre de 1967 · Fórmula 1, clasificación oficial del "
        "Gran Premio de Estados Unidos, Watkins Glen.",
        "https://www.formula1.com/en/results/1967/races/253/united-states/race-result",
    ),
    ("10-07", "rayados-atlas"): (
        "México", "Deportes",
        "Un gol de Rodríguez da la victoria al Atlas sobre el Monterrey",
        "Sin goles concluyó el primer tiempo del partido de liga entre los Rayados y el "
        "Atlas. La decisión llegó en el minuto 66, cuando José Rodríguez batió la meta "
        "del Monterrey. El cuadro rojinegro se llevó el encuentro por uno a cero.",
        "Reconstrucción del 7 de octubre de 1967 · RSSSF, Mexico 1967/68, liga, "
        "Monterrey–Atlas. Recopilación de José de Jesús Mora Rivera, Joel González "
        "Romero, Erik Francisco Lugo y Martín Toscano.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("11-07", "sale-surveyor-6"): (
        "Florida, Estados Unidos", "Ciencia y tecnología",
        "Parte hacia la Luna el Surveyor 6",
        "A las 7.39, hora de Greenwich, partió hoy de la Florida el Surveyor 6. El nuevo "
        "aparato norteamericano, de poco más de una tonelada al salir de la Tierra, debe "
        "intentar un descenso suave en la Luna. Lleva una cámara de televisión y un "
        "instrumento para estudiar la composición del suelo lunar.",
        "Reconstrucción del 7 de noviembre de 1967 · NASA, Surveyor 6, ficha técnica, "
        "instrumentos y hora de lanzamiento en tiempo universal. Fecha de partida.",
        "https://science.nasa.gov/mission/surveyor-6/",
    ),
    ("11-23", "nocturna-tres"): (
        "Monterrey", "Educación",
        "Alumnos de la Nocturna 3 respaldan a los trabajadores de la Universidad",
        "La Sociedad de Alumnos Dr. Mateo A. Sáenz, de la Preparatoria Nocturna número 3, "
        "solicita al rector de la Universidad de Nuevo León una respuesta favorable al "
        "pliego del sindicato. En un escrito que publica hoy El Porvenir, los estudiantes "
        "sostienen que mejorar las condiciones de maestros y trabajadores beneficiará "
        "también a la Universidad. Firman Rogelio Cantú M., presidente, y Sergio A. "
        "Escamilla, consejero.",
        "Reconstrucción del 23 de noviembre de 1967 · El Porvenir, Monterrey, 10-B. "
        "Fecha de publicación. Transcripción en Susana Acosta Badillo y Myrna Gutiérrez "
        "Gómez, Reforma Siglo XXI, núm. 107, p. 22 y nota 4. Sin cotejo del ejemplar original.",
        "https://reforma.uanl.mx/index.php/revista/article/download/241/229/407#page=2",
    ),
    ("12-01", "balance-ordaz"): (
        "México", "Política",
        "Díaz Ordaz destaca la paz social al cumplir tres años de gobierno",
        "Al preguntársele cuál considera la principal realización de su gobierno, Gustavo "
        "Díaz Ordaz puso hoy en primer término la paz social. En conferencia de prensa por "
        "el tercer aniversario de su toma de posesión, el presidente mencionó la construcción "
        "de caminos y escuelas y el suministro de petróleo y electricidad a la industria. "
        "A su juicio, la estabilidad política ha permitido el desarrollo económico. Dejó a "
        "la opinión pública el balance general de los tres años.",
        "Reconstrucción del 1 de diciembre de 1967 · Gustavo Díaz Ordaz, conferencia de "
        "prensa, dos primeras respuestas. Transcripción en Memoria Política de México, "
        "selección de Doralicia Carmona Dávila. Opinión presidencial.",
        "https://www.memoriapoliticademexico.org/Textos/6Revolucion/1967CPA.html",
    ),
}
