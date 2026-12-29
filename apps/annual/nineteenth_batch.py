"""Batch XIX. Reconstructions by event or attributed report date."""

STORIES = {
    ("02-28", "cosmos-144"): (
        "Unión Soviética", "Ciencia",
        "Cosmos 144 entra en órbita",
        "La Unión Soviética puso en órbita el Cosmos 144, destinado a la observación del "
        "tiempo. Cada vuelta alrededor de la Tierra le lleva algo menos de 97 minutos. En su "
        "recorrido, el satélite pasa de unos 585 kilómetros de altura a 635 en el punto más "
        "distante.",
        "Reconstrucción del 28 de febrero de 1967 · NASA, Astronautics and Aeronautics, 1967, "
        "p. 54. Fecha del lanzamiento. Reconstrucción a partir de la cronología posterior, sin "
        "atribuir un parte soviético de ese día.",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=65",
    ),
    ("03-06", "tablas-lunares"): (
        "Estados Unidos", "Ciencia",
        "Nuevas tablas para seguir el curso de la Luna",
        "En el Laboratorio de Propulsión a Chorro, J. Derral Mulholland y William L. Sjogren "
        "han afinado el cálculo de la distancia que nos separa de la Luna. Para comprobarlo se "
        "valieron de las mediciones de dos sondas Lunar Orbiter. El trabajo permite corregir "
        "las tablas que indican, para un periodo de medio siglo, la posición de nuestro "
        "satélite.",
        "Reconstrucción del 6 de marzo de 1967 · NASA, Astronautics and Aeronautics, 1967, p. "
        "63, entrada 6 de marzo, referencia indirecta al boletín JPL 436. Fecha informativa, "
        "sin fechar las mediciones.",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=74",
    ),
    ("06-25", "muestra-durango"): (
        "Durango", "Artes",
        "Vidrio y textiles en la muestra anual de Durango",
        "En el Auditorio del Pueblo se abre hoy la exposición anual de la Escuela de Pintura, "
        "Escultura y Artesanías de la Universidad Juárez del Estado de Durango. El vidrio "
        "artístico comparte sitio con las cerámicas, los bronces y los textiles. La escuela "
        "anuncia la muestra hasta el 15 de julio.",
        "Reconstrucción del 25 de junio de 1967 · Justino Fernández, Catálogo de las "
        "exposiciones de arte en 1967, IIE-UNAM, pp. 110–111. Fecha de apertura consignada. El "
        "cierre es el previsto.",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=108",
    ),
    ("08-14", "politica-comunicaciones"): (
        "Washington", "Comunicaciones",
        "Johnson pide estudiar el porvenir de las comunicaciones",
        "En un mensaje al Congreso, el presidente Johnson anunció la formación de un grupo para "
        "estudiar las comunicaciones de los Estados Unidos. Una de las cuestiones que deja a su "
        "examen es si conviene modificar las leyes que rigen el ramo desde 1934 y las "
        "comunicaciones por satélite desde 1962.",
        "Reconstrucción del 14 de agosto de 1967 · Mensaje presidencial del 14 de agosto, "
        "Special Message to the Congress on Communications Policy, sección Task Force on "
        "Communication Policy. The American Presidency Project, UCSB.",
        "https://www.presidency.ucsb.edu/documents/special-message-the-congress-communications-policy",
    ),
    ("09-15", "mosaico-tormentas"): (
        "Miami", "Meteorología",
        "Fotografías de tormentas por la vía del satélite",
        "Los observadores de huracanes de Miami y del Caribe reciben en una prueba imágenes de "
        "las tormentas tomadas desde el espacio. En tierra se reúnen las fotografías en un "
        "mosaico y se traza sobre él una cuadrícula. Desde California se envía el conjunto al "
        "satélite ATS 1, que a su vez lo retransmite a los puestos de observación.",
        "Reconstrucción del 15 de septiembre de 1967 · NASA, Astronautics and Aeronautics, "
        "1967, p. 270, boletín 67-243 citado indirectamente. Fecha de la entrada del ensayo, "
        "sin asegurar servicio regular.",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=281",
    ),
    ("09-30", "mujer-pintura"): (
        "Ciudad de México", "Artes",
        "La mujer en la pintura, en la calle de Pimentel",
        "La mujer en la pintura es el título de la muestra que presenta hoy el Centro de Artes "
        "y Humanidades. La cita en la capital es en el número 1 de Pimentel, esquina con "
        "Insurgentes.",
        "Reconstrucción del 30 de septiembre de 1967 · Justino Fernández, Catálogo de las "
        "exposiciones de arte en 1967, IIE-UNAM, p. 146, presentación del 30 de septiembre. No "
        "consta horario ni duración en la ficha.",
        "https://www.analesiie.unam.mx/index.php/analesiie/article/download/2480/2434/2856#page=144",
    ),
    ("10-08", "educacion-williamsburg"): (
        "Williamsburg", "Educación",
        "Johnson propone llevar la televisión a la enseñanza básica",
        "Ante la conferencia internacional sobre la crisis de la educación, reunida en "
        "Williamsburg, Virginia, el presidente Johnson preguntó cómo aprovechar la televisión "
        "para extender la enseñanza elemental. También pidió estudiar qué ayuda puede prestar "
        "la técnica para que el trabajo de un buen maestro alcance a más alumnos.",
        "Reconstrucción del 8 de octubre de 1967 · NASA, Astronautics and Aeronautics, 1967, p. "
        "297, intervención en Williamsburg del 8 de octubre. Paráfrasis de propuestas, sin "
        "atribuir aprobación a la conferencia.",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=308",
    ),
    ("11-12", "rayados-necaxa"): (
        "Monterrey", "Deportes",
        "Los Rayados y el Necaxa se quedan en blanco",
        "El Monterrey y el Necaxa repartieron puntos sin conseguir un solo gol. Para el otro "
        "cuadro regiomontano la jornada se resolvió después del descanso. En Toluca, Vicente "
        "Pereda abrió el marcador al minuto 50 y Amaury Epaminondas hizo el segundo al 63. El "
        "Nuevo León cayó por dos tantos a cero.",
        "Reconstrucción del 12 de noviembre de 1967 · RSSSF, México 1967/68, bloque Nov 12, "
        "Monterrey–Necaxa y Toluca–Nuevo León. Compilación retrospectiva de resultados.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("12-04", "compras-nasa"): (
        "Estados Unidos", "Economía",
        "Disminuyen las compras de la agencia espacial",
        "El importe de las adquisiciones de la agencia espacial norteamericana bajó ocho por "
        "ciento en el ejercicio de 1967, en comparación con el anterior. Según informa hoy "
        "Aerospace Technology, el total ascendió a 4 651 millones de dólares. De cada cien "
        "dólares contratados, 83 correspondieron directamente a empresas privadas.",
        "Reconstrucción del 4 de diciembre de 1967 · NASA, Astronautics and Aeronautics, 1967, "
        "p. 366, cita indirecta de Aerospace Technology, 4 de diciembre, p. 46. Fecha de "
        "prensa, datos del ejercicio fiscal.",
        "https://www.nasa.gov/wp-content/uploads/2023/04/1967.pdf#page=377",
    ),
    ("12-17", "ramirez-america"): (
        "Monterrey", "Deportes",
        "Un gol de Ramírez decide el Monterrey–América",
        "José Luis Ramírez marcó a los 67 minutos el tanto que dio al Monterrey la victoria "
        "sobre el América. En otro encuentro de la jornada, el Nuevo León rescató un empate a "
        "uno en Pachuca. Moacyr dos Santos adelantó al cuadro local y José Álvarez Crespo "
        "igualó en la segunda parte.",
        "Reconstrucción del 17 de diciembre de 1967 · RSSSF, México 1967/68, jornada 24, bloque "
        "Dec 17. Compilación retrospectiva.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
}
