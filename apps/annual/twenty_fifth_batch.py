"""Batch XXV. Dated events and press reports reconstructed from retrospective sources."""

STORIES = {
    ("02-07", "surveyor-jaffe"): (
        "California", "Ciencia",
        "El Surveyor I todavía da señales de vida",
        "La misión se dio por terminada en julio pasado, cuando cayó de pronto el voltaje de su "
        "batería. Y sin embargo el Surveyor I sigue funcionando en la Luna, según informó en el "
        "Instituto Tecnológico de California Leonard Jaffe, del Laboratorio de Propulsión a "
        "Chorro. Desde su descenso del 2 de junio de 1966 el aparato ha enviado a la Tierra más de "
        "once mil fotografías.",
        "Reconstrucción del 7 de febrero de 1967 · NASA, Astronautics and Aeronautics, 1967, "
        "cronología retrospectiva, PDF 51, noticia del Los Angeles Herald-Examiner del 7 de "
        "febrero sobre la conferencia, citada indirectamente",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=51",
    ),
    ("02-22", "belkin-condesa"): (
        "Ciudad de México", "Artes",
        "Un mural de Arnold Belkin en la Condesa",
        "En la calle de Acapulco, en la colonia Condesa, se inaugura hoy un mural de Arnold "
        "Belkin. La presentación corre a cargo de la Kehila Ashkenazi de México. Para localizar la "
        "obra hay que buscar el conjunto de edificios del número 70.",
        "Reconstrucción del 22 de febrero de 1967 · Justino Fernández, Catálogo de las "
        "exposiciones de arte en 1967, IIE-UNAM (1968), página digital 40",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=40",
    ),
    ("02-25", "poza-rica-tampico"): (
        "México", "Futbol",
        "El Poza Rica se destapa con cuatro goles ante el Tampico",
        "Del empate sin tantos en La Piedad pasó el Poza Rica a una victoria de cuatro a uno sobre "
        "el Tampico. En el otro encuentro de este sábado, el Zamora despachó por tres a cero al "
        "Puebla. Curiosa vuelta de la jornada en Segunda División para los zamoranos, que apenas "
        "el domingo habían perdido por tres a uno ante el propio Tampico.",
        "Reconstrucción del 25 de febrero de 1967 · RSSSF, México 1966–67, registro retrospectivo "
        "de Segunda División, jornadas 28 y 29, 19 y 25 de febrero",
        "https://rsssf.org/tablesm/mex67.html",
    ),
    ("03-24", "duke-dallas"): (
        "Dallas", "Educación",
        "Charles Duke recibe en Dallas un premio para los astronautas",
        "Los astronautas norteamericanos recibieron ayer en Dallas un homenaje de la Asociación "
        "Americana de Personal y Orientación. Charles Duke recogió el premio en nombre de sus "
        "compañeros, según el despacho de UPI que publica hoy el Evening Star de Washington. La "
        "asociación, reunida en convención, destacó el ejemplo que ofrecen a los jóvenes tanto por "
        "su dedicación al estudio como por su preparación física.",
        "Reconstrucción del 24 de marzo de 1967 · NASA, Astronautics and Aeronautics, 1967, "
        "cronología retrospectiva, PDF 97, acto del 23 de marzo, UPI en Washington Evening Star "
        "del 24, p. A6, referencia indirecta",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=97",
    ),
    ("06-10", "negociacion-lockheed"): (
        "Estados Unidos", "Industria",
        "La NASA elige a Lockheed para negociar un estudio de aviación",
        "La casa Lockheed de California ha sido escogida para negociar con la NASA un contrato de "
        "750 mil dólares. El estudio previsto duraría diecinueve meses. Se trata de comparar "
        "distintos proyectos de alas para aviones que vuelen a velocidades hipersónicas. Con los "
        "resultados a la vista, la agencia espacial habría de decidir qué elementos de cada "
        "proyecto conviene reunir en un mismo diseño.",
        "Reconstrucción del 10 de junio de 1967 · NASA, Astronautics and Aeronautics, 1967, "
        "cronología retrospectiva, PDF 193, comunicado 67-152 citado por la cronología, selección "
        "para negociar",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=193",
    ),
    ("07-21", "anguiano-havre"): (
        "Ciudad de México", "Artes",
        "Anguiano reúne su obra reciente en la calle de Havre",
        "El Salón de la Plástica Mexicana abre hoy una muestra dedicada a la producción reciente "
        "de Raúl Anguiano. La exposición del Instituto Nacional de Bellas Artes ocupa la sala de "
        "Havre número 7. Para quienes deseen visitarla, el plazo anunciado se extiende hasta el "
        "domingo 13 de agosto.",
        "Reconstrucción del 21 de julio de 1967 · Justino Fernández, Catálogo de las exposiciones "
        "de arte en 1967, IIE-UNAM (1968), página digital 121",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=121",
    ),
    ("07-26", "boeing-aplicaciones-apolo"): (
        "Estados Unidos", "Economía",
        "Boeing recibe un pedido por más de dos millones de dólares",
        "La NASA ha encargado a la Boeing la compra de materiales para otros dos vehículos Saturno "
        "V. El contrato, por dos millones 275 mil dólares, comprende las partidas que hay que "
        "pedir con mayor anticipación. Es la primera adquisición para el Saturno V en apoyo del "
        "programa de aplicaciones del Apolo. El convenio tiene señalado como término el primero de "
        "enero próximo.",
        "Reconstrucción del 26 de julio de 1967 · NASA, Astronautics and Aeronautics, 1967, "
        "cronología retrospectiva, PDF 231, contrato del 26 de julio, comunicado 67-200 citado por "
        "la cronología",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=231",
    ),
    ("08-31", "tigres-tampico"): (
        "Nuevo León", "Futbol",
        "El Tampico se lleva los dos puntos ante los Tigres",
        "Con un triunfo de tres a uno sobre los Tigres de la Universidad de Nuevo León, el Tampico "
        "abrió la novena jornada de Segunda División. Los universitarios sufren así su segunda "
        "derrota en cinco días. El domingo habían caído ante el Poza Rica por un gol a cero. El "
        "Tampico, por su parte, repitió la cuenta de tres tantos que le valió la victoria sobre el "
        "Nacional.",
        "Reconstrucción del 31 de agosto de 1967 · RSSSF, México 1967–68, registro retrospectivo "
        "de Segunda División, jornadas 8 y 9, 27 y 31 de agosto",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("09-14", "tigres-ciudad-victoria"): (
        "Nuevo León", "Futbol",
        "Un gol basta al Ciudad Victoria para vencer a los universitarios",
        "El Ciudad Victoria se impuso hoy por uno a cero a los Tigres de la Universidad de Nuevo "
        "León en el primer partido de la undécima jornada de Segunda División. Ambos cuadros "
        "llegaban con victoria. Los universitarios habían ganado por dos a uno al Tepic el "
        "domingo, día en que el conjunto tamaulipeco hizo seis goles al Nacional y recibió uno.",
        "Reconstrucción del 14 de septiembre de 1967 · RSSSF, México 1967–68, registro "
        "retrospectivo de Segunda División, jornadas 10 y 11, 10 y 14 de septiembre",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("09-17", "toluca-leon-soto"): (
        "México", "Futbol",
        "Soto rescata el empate para el Toluca a cuatro minutos del final",
        "Juan Soto abrió y cerró la cuenta en el empate a tres tantos del Toluca con el León. "
        "Marcó a los 23 minutos y Luis Estrada igualó diez minutos después. En la segunda parte, "
        "un gol de Amador Fuentes y otro en propia puerta de José Vantolrá pusieron al León arriba "
        "por tres a uno. Ney Blanco de Oliveira acortó distancias a los 75 y Soto hizo el tercero "
        "del Toluca a los 86.",
        "Reconstrucción del 17 de septiembre de 1967 · RSSSF, México 1967–68, registro "
        "retrospectivo de Primera División, jornada 11, 17 de septiembre",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("10-25", "lopez-canales-acrilicos"): (
        "Ciudad de México", "Artes",
        "Acrílicos y acuarelas de Luis López Canales",
        "De los caballos al vuelo de Ícaro pasa Luis López Canales en los primeros acrílicos de su "
        "nueva exposición. Más adelante, entre las acuarelas, figuran tres variaciones con el "
        "título de La metamorfosis. El Instituto de Arte de México presenta hoy estas obras "
        "recientes en su Galería de Artes Plásticas, en la calle de Puebla número 141.",
        "Reconstrucción del 25 de octubre de 1967 · Justino Fernández, Catálogo de las "
        "exposiciones de arte en 1967, IIE-UNAM (1968), página digital 149",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=149",
    ),
    ("11-08", "rostro-chile"): (
        "Ciudad de México", "Fotografía",
        "El Rostro de Chile llega a la Cancillería",
        "En Tlatelolco, la Sala de Recepciones de la Cancillería sirve hoy de galería para la "
        "exposición fotográfica «Rostro de Chile». La Secretaría de Relaciones Exteriores de "
        "México y la embajada chilena comparten la presentación de la muestra.",
        "Reconstrucción del 8 de noviembre de 1967 · Justino Fernández, Catálogo de las "
        "exposiciones de arte en 1967, IIE-UNAM (1968), página digital 161",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=161",
    ),
}
