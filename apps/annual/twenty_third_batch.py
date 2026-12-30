"""Batch XXIII. Dated reports and reconstructions from identified records."""

STORIES = {
    ("01-07", "nowitzky-patente"): (
        "Nueva York", "Prensa científica",
        "Una nave estudiaría el suelo de otros planetas",
        "El ingeniero aeronáutico Albin M. Nowitzky ha obtenido una patente para investigar si hay "
        "vida en otros planetas, según informa hoy Stacy V. Jones en The New York Times. En lugar "
        "de limitar el examen a lo que pueda observarse desde lejos, Nowitzky propone que un "
        "aparato automático descienda a la superficie y estudie allí mismo una muestra de suelo. Se "
        "trata todavía de un proyecto.",
        "Reconstrucción del 7 de enero de 1967 · Fecha de la nota de Stacy V. Jones, The New York "
        "Times, p. 34, citada indirectamente en NASA, Astronautics and Aeronautics, 1967, "
        "cronología retrospectiva, PDF p. 16",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=16",
    ),
    ("01-22", "rayados-necaxa"): (
        "Monterrey", "Futbol",
        "Arciniegas rescata un punto para el Monterrey",
        "Con un tanto de Guillermo Arciniegas a los 65 minutos, el Monterrey alcanzó al Necaxa y el "
        "encuentro terminó a un gol por bando. Los visitantes se habían adelantado diez minutos "
        "antes del descanso, al cobrar Agustín Peniche un penalti. Es el segundo domingo "
        "consecutivo que Arciniegas anota para los Rayados. Hace una semana hizo el tercero en la "
        "victoria por tres a cero sobre el Nuevo León.",
        "Reconstrucción del 22 de enero de 1967 · RSSSF, campeonato mexicano 1966–67, registro "
        "retrospectivo de los encuentros del 15 y 22 de enero",
        "https://rsssf.org/tablesm/mex67.html",
    ),
    ("02-26", "debus-rollins"): (
        "Florida", "Ciencia",
        "Debus cree posible un encuentro con otros seres",
        "Ante el auditorio del Rollins College, Kurt H. Debus, director del Centro Espacial "
        "Kennedy, expresó su convicción de que algún día los astronautas norteamericanos "
        "encontrarán otros seres vivos en el espacio. El director fundó su parecer en las "
        "probabilidades que a su juicio ofrece el universo. Aún queda por comprobar la conjetura.",
        "Reconstrucción del 26 de febrero de 1967 · NASA, Astronautics and Aeronautics, 1967, "
        "cronología retrospectiva, PDF p. 64, intervención del 26, referencia indirecta a UPI en "
        "The New York Times del 27 de febrero, p. 12",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=64",
    ),
    ("04-06", "jaso-matta"): (
        "Distrito Federal", "Arte",
        "Jaso expone en Reforma y Matta en Génova",
        "Dos galerías de la capital presentan hoy pintura. En el número 334-A del Paseo de la "
        "Reforma, la galería de Antonio Souza abre una muestra de Luis Jaso. En la calle de Génova, "
        "la presentación de Roberto Matta se concentra en sólo dos óleos. Los exhibe la Galería "
        "Misrachi, en el número 20.",
        "Reconstrucción del 6 de abril de 1967 · Justino Fernández, Catálogo de las exposiciones de "
        "arte en 1967, IIE-UNAM (1968), PDF p. 55–56",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=55",
    ),
    ("05-08", "gat-iberia"): (
        "Distrito Federal", "Arte",
        "De los toros a la pesca en los dibujos de Moshe Gat",
        "La Galería Mer-Kup presenta hoy en Molière 328-C dibujos recientes de Moshe Gat sobre "
        "España y Portugal. Las dos series ofrecen un cambio de escena. A los picadores y las "
        "corridas de la serie española siguen las barcas y las faenas de los pescadores "
        "portugueses. La Embajada de Israel en México patrocina la exposición.",
        "Reconstrucción del 8 de mayo de 1967 · Justino Fernández, Catálogo de las exposiciones de "
        "arte en 1967, IIE-UNAM (1968), PDF p. 69",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=69",
    ),
    ("05-19", "flores-navarro-pons"): (
        "Distrito Federal", "Arte",
        "Óleos y tintas comparten sala en Insurgentes",
        "La Galería Chapultepec reúne hoy en Insurgentes Sur 11 bis los óleos de Jaime G. Flores y "
        "los dibujos a tinta de Ignacio Navarro. También hay obra gráfica en la calle de Cozumel. "
        "En el número 33, la galería del Teatro Casa de la Paz presenta grabados de Isabel Pons "
        "junto con una muestra de escultura moderna del Brasil.",
        "Reconstrucción del 19 de mayo de 1967 · Justino Fernández, Catálogo de las exposiciones de "
        "arte en 1967, IIE-UNAM (1968), PDF p. 72",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=72",
    ),
    ("05-22", "oracion-memorial"): (
        "Washington", "Internacional",
        "Johnson señala una hora común para pedir por la paz",
        "El presidente Lyndon B. Johnson invitó hoy a los norteamericanos a dedicar a la paz una "
        "hora del martes 30 de mayo, día en que se recuerda a los caídos. La proclamación fija las "
        "once de la mañana según el reloj de cada localidad. Johnson pidió que en la oración se "
        "recuerde también a quienes se encuentran lejos de su país.",
        "Reconstrucción del 22 de mayo de 1967 · Lyndon B. Johnson, proclamación 3785 firmada el 22 "
        "de mayo, archivo de la Universidad de California en Santa Bárbara",
        "https://www.presidency.ucsb.edu/documents/proclamation-3785-prayer-for-peace-memorial-day-1967",
    ),
    ("05-24", "explorer-34"): (
        "Estados Unidos", "Ciencia",
        "El Explorer 34 lleva once experimentos al espacio",
        "Los primeros informes recibidos en tierra indican que funcionan normalmente los diez "
        "experimentos puestos en marcha a bordo del Explorer 34. El undécimo aguarda una orden "
        "desde tierra. El satélite, lanzado hoy, tarda unas 106 horas en dar la vuelta al globo. "
        "Entre sus tareas figura la medición de los rayos cósmicos que proceden del Sol y de la "
        "galaxia.",
        "Reconstrucción del 24 de mayo de 1967 · NASA, Astronautics and Aeronautics, 1967, "
        "cronología retrospectiva, PDF p. 174–175",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=174",
    ),
    ("07-16", "orbiter-ensayo"): (
        "Estados Unidos", "Ciencia",
        "Tres satélites hacen las veces de la nave Apollo",
        "Los operadores de la red de vuelos tripulados de la NASA cuentan con tres aparatos para "
        "ensayar el seguimiento de una nave en torno de la Luna. Son los Lunar Orbiter II, III y "
        "IV, que ya giran alrededor del satélite terrestre. Según informó hoy la agencia, las "
        "estaciones aprovechan el paso de estos vehículos para practicar la labor que les "
        "correspondería en un vuelo lunar con tripulantes.",
        "Reconstrucción del 16 de julio de 1967 · NASA, Astronautics and Aeronautics, 1967, "
        "cronología retrospectiva, PDF p. 221, comunicado 67-183 citado allí",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=221",
    ),
    ("07-20", "pintores-paris"): (
        "Distrito Federal", "Arte",
        "Veintiún pintores de París en la calle de Río Nazas",
        "El Instituto Francés de América Latina abre hoy en Río Nazas 43 la exposición Veintiún "
        "pintores de París. Entre las telas reunidas figuran dos óleos de Bernard Buffet, «El "
        "payaso» y «Flores». De Yves Brayer se exhibe «El cazador», con el nombre de Les Baux de "
        "Provence en el catálogo. La muestra está anunciada hasta el 28 de julio.",
        "Reconstrucción del 20 de julio de 1967 · Justino Fernández, Catálogo de las exposiciones "
        "de arte en 1967, IIE-UNAM (1968), PDF p. 121",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=121",
    ),
    ("08-23", "agua-iran"): (
        "Washington", "Internacional",
        "Irán y Estados Unidos preparan un estudio sobre el agua",
        "Técnicos norteamericanos e iraníes trabajarán juntos en el estudio de los recursos de agua "
        "de varias zonas de Irán, según el comunicado que dieron a conocer hoy el presidente "
        "Johnson y el sha. Los dos gobernantes examinaron los planes preliminares. En las "
        "conversaciones trataron también las dificultades del abastecimiento de alimentos y la "
        "lucha contra el analfabetismo.",
        "Reconstrucción del 23 de agosto de 1967 · Declaración conjunta del 23 de agosto, archivo "
        "de la Universidad de California en Santa Bárbara",
        "https://www.presidency.ucsb.edu/documents/joint-statement-following-discussions-with-the-shah-iran-2",
    ),
    ("10-09", "messeguer-montes"): (
        "Distrito Federal", "Arte",
        "Messeguer y Montes presentan obra reciente",
        "Las Galerías Mer-Kup, en Molière 328-C, abren hoy una exposición de las últimas obras de "
        "Benito Messeguer y Julio Montes. La presentación de ambos artistas en la misma casa será "
        "breve. El programa señala el lunes 16 de octubre como último día de la muestra.",
        "Reconstrucción del 9 de octubre de 1967 · Justino Fernández, Catálogo de las exposiciones "
        "de arte en 1967, IIE-UNAM (1968), PDF p. 146",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=146",
    ),
    ("10-29", "oro-nuevo-leon"): (
        "México", "Futbol",
        "Dámaso Pérez iguala por el Nuevo León antes del descanso",
        "El Oro se puso en ventaja a los cinco minutos con un gol de Benjamín Ávila. El Nuevo León "
        "le dio alcance al minuto 43 por conducto de Dámaso Pérez. El uno a uno se mantuvo durante "
        "toda la segunda parte. En otro encuentro de la jornada, el Toluca venció al Atlante por "
        "cinco a uno, con tres tantos de Amaury Epaminondas.",
        "Reconstrucción del 29 de octubre de 1967 · RSSSF, campeonato mexicano 1967–68, registro "
        "retrospectivo del 29 de octubre",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("11-14", "nacionalidad-materna"): (
        "Distrito Federal", "Congreso",
        "Diputados aprueban ampliar la nacionalidad por línea materna",
        "La Cámara de Diputados aprobó hoy una reforma al artículo 30 constitucional para reconocer "
        "como mexicanos por nacimiento a los hijos de madre mexicana nacidos en el extranjero, "
        "cualquiera que sea la nacionalidad del padre. El dictamen señala que, al tratarse de madre "
        "mexicana y padre extranjero, la norma en vigor deja al hijo en desventaja frente al de "
        "padre mexicano y madre extranjera. El proyecto pasa al Senado.",
        "Reconstrucción del 14 de noviembre de 1967 · Cámara de Diputados, Diario de los Debates, "
        "XLVII Legislatura, sesión del día, núm. 33, apartado V y dictamen sobre el artículo 30",
        "https://cronica.diputados.gob.mx/DDebates/47/1er/Ord/19671114.html",
    ),
    ("11-21", "bid-fondo"): (
        "Distrito Federal", "Economía",
        "El Ejecutivo pide ampliar la aportación mexicana al Banco Interamericano",
        "El Ejecutivo remitió a la Cámara de Diputados una iniciativa para elevar la participación "
        "de México en el Fondo de Operaciones Especiales del Banco Interamericano de Desarrollo. El "
        "aumento propuesto equivale a 42 millones 948 mil dólares y se cubriría en moneda mexicana "
        "en tres pagos anuales. Según la exposición de motivos, la ley vigente permite aumentar la "
        "suscripción al capital ordinario del Banco, pero hace falta reformarla para ampliar la "
        "cuota del Fondo. La Cámara turnó el asunto a comisiones.",
        "Reconstrucción del 21 de noviembre de 1967 · Cámara de Diputados, Diario de los Debates, "
        "XLVII Legislatura, sesión del día, núm. 35, apartado VIII y exposición de motivos",
        "https://cronica.diputados.gob.mx/DDebates/47/1er/Ord/19671121.html",
    ),
    ("11-26", "liga-goles"): (
        "México", "Futbol",
        "Dos goles de Hernández en el triunfo del Atlante",
        "El Atlante se impuso al Irapuato por tres a uno. Bernardo Hernández abrió la cuenta a los "
        "23 minutos y Luis Cazaña empató de penalti antes del descanso. José Luis Desachy devolvió "
        "la ventaja al Atlante y Hernández completó la cuenta a los 68 minutos. Terminaron sin "
        "goles los encuentros León–Veracruz y Cruz Azul–Necaxa.",
        "Reconstrucción del 26 de noviembre de 1967 · RSSSF, campeonato mexicano 1967–68, registro "
        "retrospectivo del 26 de noviembre",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("12-24", "morelia-pachuca"): (
        "México", "Futbol",
        "En media hora se resolvió el empate de Morelia y Pachuca",
        "A los seis minutos de juego, el Pachuca ganaba por dos a cero. Jesús Delgado había marcado "
        "en dos minutos consecutivos, el quinto y el sexto. El Morelia recortó la diferencia a los "
        "once por conducto de Antonio Villalón y a los 29 Leonel Urbina hizo el gol del empate. No "
        "hubo más tantos. En otro partido, un gol de Agustín Pérez dio a la Universidad la victoria "
        "sobre el Atlas.",
        "Reconstrucción del 24 de diciembre de 1967 · RSSSF, campeonato mexicano 1967–68, registro "
        "retrospectivo del 24 de diciembre",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("12-26", "gasto-federal"): (
        "Distrito Federal", "Economía",
        "Primera lectura del presupuesto federal para 1968",
        "El dictamen de egresos para el año entrante, al que hoy se dio primera lectura en la "
        "Cámara de Diputados, propone un gasto de 61 mil 413 millones 894 mil pesos. De esa suma, "
        "algo más de 24 mil millones corresponderían al gasto directo del Gobierno Federal. El "
        "resto se destinaría a organismos descentralizados y empresas de propiedad federal. La "
        "cifra total rebasa en 10.60 por ciento lo aprobado para el presente ejercicio, según el "
        "dictamen.",
        "Reconstrucción del 26 de diciembre de 1967 · Cámara de Diputados, Diario de los Debates, "
        "XLVII Legislatura, sesión del día, núm. 47, apartado V, dictamen y artículo 2 del proyecto",
        "https://cronica.diputados.gob.mx/DDebates/47/1er/Ord/19671226.html",
    ),
}
