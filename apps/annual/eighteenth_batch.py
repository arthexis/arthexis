"""Batch XVIII. Historical reconstructions by event or attributed press date."""

STORIES = {
    ("01-12", "gilda-ellis"): (
        "Ciudad de México", "Artes",
        "Dos galerías para Gilda Ellis",
        "Las galerías Norte y Sur del Instituto Mexicano-Norteamericano de Relaciones "
        "Culturales reúnen hoy obra de Gilda Ellis. La artista, nacida en Filadelfia, estudió "
        "pintura y escultura en Morelia en 1947. La muestra se presenta en Hamburgo 115.",
        "Reconstrucción del 12 de enero de 1967 · Justino Fernández, Catálogo de las "
        "exposiciones de arte en 1967, IIE-UNAM, p. 10 (PDF 10).",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=10",
    ),
    ("02-17", "giotto-donatello"): (
        "Ciudad de México", "Artes",
        "Tlatelolco recuerda a Giotto y a Donatello",
        "El claustro del Colegio de la Santa Cruz de Tlatelolco alberga desde hoy dos "
        "exposiciones conmemorativas. Una está dedicada a Giotto y la otra a Donatello. Las "
        "presentan el Instituto Nacional de Bellas Artes y el Departamento Cultural de la "
        "Embajada de Italia.",
        "Reconstrucción del 17 de febrero de 1967 · Justino Fernández, Catálogo de las "
        "exposiciones de arte en 1967, IIE-UNAM, p. 40 (PDF 40).",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=40",
    ),
    ("03-14", "mexico-haiti"): (
        "Tegucigalpa", "Deportes",
        "Estrada decide el encuentro con Haití",
        "Un gol de Luis Estrada a los 39 minutos dio a México la victoria sobre Haití en la "
        "Copa de Naciones de la Concacaf. En el Estadio Nacional de Tegucigalpa, la selección "
        "mexicana conservó después del descanso la ventaja de un tanto a cero. Entre los "
        "titulares figuró Juan González, del Monterrey.",
        "Reconstrucción del 14 de marzo de 1967 · RSSSF, III Copa de Naciones CONCACAF, ficha "
        "del 14 de marzo y registro internacional de México, 1960–1969.",
        "https://www.rsssf.org/tablesc/conca67det.html",
        "https://www.rsssf.org/tablesm/mex-intres6069.html",
    ),
    ("04-07", "congreso-petroleo"): (
        "Ciudad de México", "Ciencia",
        "Proponen explorar la corteza terrestre a quince kilómetros de profundidad",
        "En el VII Congreso Mundial del Petróleo, reunido en esta capital, el científico "
        "soviético E. I. Taghiev dio cuenta de un proyecto para conocer mejor la corteza "
        "terrestre. Según informa hoy la Associated Press, la Unión Soviética se propone "
        "perforar un pozo experimental de unos quince kilómetros de profundidad. El despacho no "
        "indica el sitio de la perforación.",
        "Reconstrucción del 7 de abril de 1967 · Fecha de prensa. AP, Washington Evening Star, "
        "7 de abril, A14, según NASA, Astronautics and Aeronautics, 1967, p. 101. Referencia "
        "indirecta.",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=112",
    ),
    ("07-01", "comunidades-europeas"): (
        "Bruselas", "Economía",
        "Un solo Consejo y una sola Comisión para las tres comunidades europeas",
        "Entra hoy en vigor el tratado firmado en Bruselas el 8 de abril de 1965. La Comunidad "
        "Económica Europea, la del Carbón y del Acero y la de la Energía Atómica cuentan en "
        "adelante con un Consejo común. Una sola Comisión reemplaza a la Alta Autoridad del "
        "carbón y del acero y a las dos comisiones que hasta ahora atendían por separado los "
        "asuntos de las otras comunidades.",
        "Reconstrucción del 1 de julio de 1967 · Parlamento Europeo, Merger Treaty, y Consejo "
        "de la Unión Europea, cronología de los tratados. Fecha de entrada en vigor.",
        "https://www.europarl.europa.eu/about-parliament/en/in-the-past/the-parliament-and-the-treaties/merger-treaty",
        "https://www.consilium.europa.eu/en/policies/how-eu-treaties-shaped-the-council-of-the-eu-and-the-european-council/",
    ),
    ("07-15", "rodriguez-silverstone"): (
        "Silverstone", "Deportes",
        "Pedro Rodríguez llega quinto en Silverstone",
        "El mexicano Pedro Rodríguez ganó dos puntos en el Gran Premio de Gran Bretaña. Al "
        "volante de su Cooper Maserati cubrió 79 vueltas, una menos que el vencedor, Jim Clark. "
        "El Lotus Ford de Clark cruzó la meta con doce segundos y ocho décimas de ventaja sobre "
        "Denny Hulme.",
        "Reconstrucción del 15 de julio de 1967 · Fórmula 1, Gran Premio de Gran Bretaña, "
        "clasificación oficial del 15 de julio.",
        "https://www.formula1.com/en/results/1967/races/249/great-britain/race-result",
    ),
    ("08-11", "santos-chavez"): (
        "Ciudad de México", "Artes",
        "Veinticinco grabados de Santos Chávez en la Casa de la Paz",
        "La galería del Teatro Casa de la Paz abre sus puertas a la obra gráfica de Santos "
        "Chávez. En la sala de Cozumel 33 se presentan hoy veinticinco grabados del artista. La "
        "muestra corre a cargo del Organismo de Promoción Internacional de Cultura.",
        "Reconstrucción del 11 de agosto de 1967 · Justino Fernández, Catálogo de las "
        "exposiciones de arte en 1967, IIE-UNAM, p. 138 (PDF 136).",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=136",
    ),
    ("09-25", "asamblea-rio"): (
        "Río de Janeiro", "Economía",
        "El Fondo Monetario y el Banco Mundial abren sesiones en Río",
        "Los gobernadores del Fondo Monetario Internacional y del Banco Mundial se reunieron "
        "hoy en sesión conjunta en Río de Janeiro. El programa de apertura de la vigésima "
        "segunda asamblea anual del Fondo incluyó las intervenciones de los titulares de ambas "
        "instituciones. Para mañana está señalado el comienzo del debate general en el Fondo.",
        "Reconstrucción del 25 de septiembre de 1967 · FMI, Summary Proceedings of the "
        "Twenty-Second Annual Meeting, sesión inaugural del 25 y programa del 25 y 26 de "
        "septiembre.",
        "https://www.elibrary.imf.org/display/book/9781475565386/ch009.xml",
        "https://www.elibrary.imf.org/downloadpdf/display/book/9781475565386/9781475565386.pdf",
    ),
    ("11-06", "ruth-leaf"): (
        "Ciudad de México", "Artes",
        "Estampas francesas y grabados de Ruth Leaf en la Universidad",
        "La Escuela Nacional de Artes Plásticas de la Universidad Nacional Autónoma de México "
        "presenta hoy una exposición en la calle de Academia 22. Junto a las estampas francesas "
        "de los siglos XVIII y XIX, el público puede ver una selección de grabados de Ruth Leaf.",
        "Reconstrucción del 6 de noviembre de 1967 · Justino Fernández, Catálogo de las "
        "exposiciones de arte en 1967, IIE-UNAM, p. 163 (PDF 161).",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=161",
    ),
    ("11-19", "nuevo-leon-morelia"): (
        "Morelia", "Deportes",
        "El Nuevo León se impone en Morelia con dos goles tempraneros",
        "Apenas iban seis minutos cuando Héctor Hernández abrió el marcador para el Nuevo León. "
        "Al minuto siguiente José Álvarez Crespo hizo el segundo. El Morelia acortó la "
        "distancia a los 70 minutos por conducto de Guadalupe Flores. Con ese dos a uno terminó "
        "el encuentro de la vigésima jornada.",
        "Reconstrucción del 19 de noviembre de 1967 · RSSSF, México 1967/68, jornada 20, "
        "Morelia–Nuevo León, 19 de noviembre.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("12-18", "mexico-kourou"): (
        "Guayana Francesa", "Ciencia",
        "Señalan interés de México en el centro espacial de Kourou",
        "Fuentes del Centro Nacional de Estudios Espaciales de Francia mencionan a México entre "
        "los países latinoamericanos interesados en utilizar la base de investigación espacial "
        "de Kourou, en la Guayana Francesa. El informe que publica hoy la prensa especializada "
        "cita también a la Argentina y al Brasil.",
        "Reconstrucción del 18 de diciembre de 1967 · Fecha de prensa. Space Pro, 18 de "
        "diciembre, p. 150, citado en NASA, Astronautics and Aeronautics, 1967, p. 382. "
        "Referencia indirecta.",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=393",
    ),
}
