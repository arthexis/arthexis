"""Batch XX. Historical reconstructions by event or documented release date."""

STORIES = {
    ("02-01", "informe-ambiental"): (
        "Washington", "Administración",
        "Johnson informa de economías en los servicios ambientales",
        "La Casa Blanca dio a conocer hoy una carta del presidente Johnson al secretario de "
        "Comercio, John T. Connor. Al comentar el informe de éste, el mandatario atribuye "
        "ahorros y mejoras en la atención al público a la reorganización de los servicios de "
        "información ambiental. La nueva dependencia se estableció en 1965 dentro de la "
        "Secretaría de Comercio.",
        "Reconstrucción del 1 de febrero de 1967 · Lyndon B. Johnson, carta del 31 de enero "
        "divulgada el 1 de febrero. El informe de Connor se remitió el 27 de enero. Valoración "
        "atribuida al presidente. Archivo UCSB.",
        "https://www.presidency.ucsb.edu/documents/letter-the-secretary-commerce-concerning-report-the-environmental-science-services",
    ),
    ("04-09", "atlas-rayados-copa"): (
        "México", "Futbol",
        "El Atlas rompe el empate a cinco minutos del final",
        "El Monterrey y el Atlas se fueron al descanso empatados a un gol en el torneo de Copa. "
        "José Delgado había puesto delante al cuadro tapatío a los 22 minutos y diez minutos "
        "después igualó Pedro Damián Álvarez. Un autogol de Jorge Molina, ya en el minuto 85, "
        "dejó el marcador en dos a uno a favor del Atlas.",
        "Reconstrucción del 9 de abril de 1967 · RSSSF, México 1967/68, Copa Presidente Gustavo "
        "Díaz Ordaz, grupos, jornada 3, 9 de abril. Compilación retrospectiva.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("04-23", "universidad-nuevo-leon-copa"): (
        "Ciudad de México", "Futbol",
        "Dos goles después del descanso dan el triunfo a la Universidad",
        "El Nuevo León mantuvo el cero durante el primer tiempo de su encuentro de Copa en el "
        "Estadio Ciudad de los Deportes. A los tres minutos de reanudado el partido, Aarón "
        "Padilla abrió la cuenta para la Universidad Nacional. Mario Velarde aseguró el triunfo "
        "de los universitarios con un segundo tanto a cinco minutos del final.",
        "Reconstrucción del 23 de abril de 1967 · RSSSF, Copa Presidente Gustavo Díaz Ordaz, "
        "grupos, jornada 5, 23 de abril. UNAM–Nuevo León, 2–0. Compilación retrospectiva.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("06-26", "salud-mental"): (
        "Washington", "Salud",
        "Johnson firma reformas para la atención de la salud mental",
        "Al firmar hoy las reformas en materia de salud mental, el presidente Johnson señaló "
        "que los centros de atención podrán ofrecer mayor ayuda a los niños y dar orientación a "
        "las familias. Entre los servicios que interesa extender, el mandatario mencionó "
        "también el tratamiento de quienes padecen alcoholismo.",
        "Reconstrucción del 26 de junio de 1967 · Lyndon B. Johnson, declaración al firmar las "
        "enmiendas del 26 de junio. Archivo UCSB. Se atribuyen las expectativas al presidente.",
        "https://www.presidency.ucsb.edu/documents/statement-the-president-upon-signing-the-mental-health-amendments-1967",
    ),
    ("07-09", "tigres-ciudad-madero"): (
        "México", "Futbol",
        "Ciudad Madero vence por cuatro a cero a los Tigres",
        "El Ciudad Madero se impuso hoy por cuatro goles a cero a los Tigres de la Universidad "
        "de Nuevo León en el Estadio Ejército Nacional. Con los colores amarillo y azul, el "
        "cuadro universitario abrió así su participación en la temporada 1967–68 de la Segunda "
        "División.",
        "Reconstrucción del 9 de julio de 1967 · Fuentes retrospectivas. El Horizonte, "
        "#6DécadasDeTigres, apartado 14, y Enrique Villanueva, La Razón, 17 de octubre de 2024. "
        "Sede según La Razón.",
        "https://www.elhorizonte.mx/deportes/6decadasdetigres-instantes-que-marcaron-a-la-u/2799018/amp",
        "https://www.razon.com.mx/deportes/2024/10/17/clasico-regio-historia-de-los-tigres-de-la-uanl/?outputType=amp-type",
    ),
    ("08-26", "traslado-saturno"): (
        "Florida", "Ciencia",
        "El Saturno V sale del edificio de montaje",
        "El cohete Saturno V destinado al vuelo Apolo 4 fue trasladado hoy a la plataforma del "
        "Centro Espacial Kennedy. El conjunto, de unos 111 metros de altura, hizo el recorrido "
        "sobre un vehículo de orugas.",
        "Reconstrucción del 26 de agosto de 1967 · NASA, The First Flight of the Saturn V, "
        "fecha y altura de 363 pies. Astronautics and Aeronautics, 1967, entrada del 26, PDF "
        "265.",
        "https://www.nasa.gov/history/50-years-ago-the-first-flight-of-the-saturn-v/",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=265",
    ),
    ("08-29", "dictamenes-puebla-guerrero"): (
        "Ciudad de México", "Congreso",
        "Quedan pendientes los expedientes de dos distritos, uno de Puebla y otro de Guerrero",
        "La junta preparatoria de la Cámara de Diputados dejó para resolución de la propia "
        "Cámara los expedientes del sexto distrito de Puebla y el sexto de Guerrero. En la "
        "sesión de hoy se presentaron doce dictámenes sobre las elecciones del 2 de julio. "
        "Entre los aprobados figuran el segundo distrito de Tamaulipas y el vigésimo primero "
        "del Distrito Federal.",
        "Reconstrucción del 29 de agosto de 1967 · Diario de los Debates, XLVII Legislatura, "
        "núm. 12, junta preparatoria del 29 de agosto, sumario II.",
        "https://cronica.diputados.gob.mx/DDebates/47/1er/Ord/19670829.html",
    ),
    ("09-27", "leif-erikson"): (
        "Washington", "Cultura",
        "Dedicarán una jornada al navegante Leif Erikson",
        "El presidente Johnson designó hoy el lunes 9 de octubre como día de Leif Erikson. En "
        "su proclamación recordó la presencia de los navegantes nórdicos en Islandia y "
        "Groenlandia. Dispuso asimismo que en la fecha señalada se ice la bandera de los "
        "Estados Unidos en los edificios del Gobierno.",
        "Reconstrucción del 27 de septiembre de 1967 · Lyndon B. Johnson, proclamación 3808, "
        "firmada el 27 de septiembre. La conmemoración está prevista para octubre.",
        "https://www.presidency.ucsb.edu/documents/proclamation-3808-leif-erikson-day-1967",
    ),
    ("11-01", "malta-fondos-marinos"): (
        "Nueva York", "Diplomacia",
        "Malta pide garantías para el aprovechamiento del fondo del mar",
        "Ante la Primera Comisión de las Naciones Unidas, el delegado de Malta, Arvid Pardo, "
        "planteó hoy el problema de las riquezas del suelo y el subsuelo marinos situadas fuera "
        "de la jurisdicción de los Estados. A su juicio, los progresos de la oceanografía "
        "pueden favorecer a todos los países si se acuerdan reglas justas y se reserva su "
        "empleo a fines pacíficos.",
        "Reconstrucción del 1 de noviembre de 1967 · ONU, Primera Comisión, 1515.ª sesión, "
        "intervención de Arvid Pardo, 1 de noviembre. No se presenta como resolución adoptada.",
        "https://www.un.org/Depts/los/convention_agreements/texts/pardo_ga1967.pdf#page=1",
        "https://www.un.org/sites/un2.un.org/files/achieving_our_common_humanity.pdf#page=95",
    ),
    ("12-29", "asistencia-hijos"): (
        "Ciudad de México", "Salud",
        "Proponen ampliar la asistencia médica a los hijos de derechohabientes",
        "Diputados de Acción Nacional propusieron reformar el artículo 54 de la Ley del Seguro "
        "Social. Para los hijos varones sin seguro propio que permanezcan solteros y estudien, "
        "piden extender la atención hasta los 21 años. Para las hijas sin seguro proponen que "
        "continúe sin límite de edad hasta que se casen o vivan en unión libre. La Cámara turnó "
        "la iniciativa a las comisiones de Seguridad Social y de Trabajo.",
        "Reconstrucción del 29 de diciembre de 1967 · Diario de los Debates, XLVII Legislatura, "
        "núm. 50, apartado III. Iniciativa suscrita el 28 por Javier Blanco Sánchez, Graciela "
        "Aceves de Romero y otros diputados del PAN. Sesión y turno del 29. Sin atribuir "
        "vigencia a la propuesta.",
        "https://cronica.diputados.gob.mx/DDebates/47/1er/Ord/19671229.html",
    ),
}
