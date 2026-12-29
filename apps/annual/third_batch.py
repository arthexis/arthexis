"""Reconstructed reports indexed by event date, with no implied newspaper publication date."""

UAA = "https://bovedacontreras.uaa.mx/fondo-manuel-m-ponce/"
CENTENARY = "https://bovedacontreras.uaa.mx/fondo_type/instituto-sanford/"
AA = "https://www.aamexico.org/archivos_linea_texto_1960.php"
YANEZ = "https://agustinyanez.com/phone/trayectoria.html"
ANUIES = "https://web.anuies.mx/aml/wp-content/uploads/sites/20/2021/01/DES010YANCUV1975.pdf#page=7"
ATENEO = "https://old.ateneodemadrid.com/content/download/15386/138228/file/Memoria%201962-1967%20web.pdf#page=126"

# Place, section, headline, copy, attribution, then one or more sources.
STORIES = {
    "01-08": (
        "Aguascalientes", "Vida local",
        "Querétaro abre la Semana Popular en el Jardín de San Marcos",
        "A las nueve de la noche comenzó en la explanada del Jardín de San Marcos la Semana Popular del "
        "Centenario. El programa a cargo de la Universidad Autónoma de Querétaro incluyó a los Cómicos "
        "de la Lengua y un número de danza autóctona. A los visitantes se unió la estudiantina del "
        "instituto festejado, que celebra sus cien años.",
        "Reconstrucción del 8 de enero de 1967 · UAA, Bóveda Jesús F. Contreras · Festival de la "
        "Universidad Autónoma de Querétaro y la estudiantina del IACT",
        UAA,
    ),
    "01-14": (
        "Aguascalientes", "Educación",
        "El centenario del Instituto reúne a educadores en el Teatro Morelos",
        "El Instituto Aguascalentense de Bellas Artes organizó esta noche en el Teatro Morelos la "
        "velada solemne del centenario del Instituto de Ciencias. Asistieron el secretario de Educación "
        "Pública, Agustín Yáñez, el subsecretario de Asuntos Culturales, Mauricio Magdaleno, y el "
        "gobernador Enrique Olivares Santana. La celebración de los cien años ha tenido también por "
        "escenario el Jardín de San Marcos, donde el domingo se abrió la Semana Popular con "
        "participación de la Universidad Autónoma de Querétaro.",
        "Reconstrucción del 14 de enero de 1967 · UAA, Bóveda Jesús F. Contreras · Velada conmemorativa "
        "del IACT y apertura de la Semana Popular del 8 de enero",
        CENTENARY,
        UAA,
    ),
    "01-15": (
        "Aguascalientes", "Vida local",
        "Alumnos y antiguos alumnos coinciden en la verbena de San Marcos",
        "Del Teatro Morelos pasaron los festejos del centenario al Jardín de San Marcos. Allí ofreció "
        "hoy el patronato del centenario una verbena en honor de Agustín Yáñez, secretario de Educación "
        "Pública. Entre los concurrentes se encontraban alumnos y exalumnos del plantel. Yáñez había "
        "asistido anoche a la velada solemne organizada por el Instituto Aguascalentense de Bellas "
        "Artes.",
        "Reconstrucción del 15 de enero de 1967 · UAA, Bóveda Jesús F. Contreras · Verbena en honor al "
        "secretario de Educación y velada del 14 de enero",
        UAA,
        CENTENARY,
    ),
    "02-06": (
        "México, D. F.", "Información nacional",
        "Vuelven al Archivo General los tres originales constitucionales",
        "Al mediodía volvieron a su sitio en Palacio Nacional los documentos originales de las "
        "constituciones de 1824, 1857 y 1917. Los cadetes del Colegio Militar que el sábado los "
        "recibieron del director del Archivo General de la Nación entregaron hoy las tres piezas de "
        "regreso de Querétaro. Cada una viajó en su propia urna. La salida de los documentos del "
        "Recinto Constitucional del Archivo obedeció al homenaje por los cincuenta años que cumplió "
        "ayer la Constitución de 1917. El acuerdo que dispuso el traslado se publicó el 26 de enero.",
        "Reconstrucción del 6 de febrero de 1967 · Archivo General de la Nación, Cincuentenario de la "
        "Constitución · Traslado del 4 y devolución del 6 de febrero",
        "https://bagn.archivos.gob.mx/index.php/legajos/article/download/1855/1850/#page=2",
    ),
    "02-08": (
        "La Luna", "Ciencia y tecnología",
        "El Lunar Orbiter 3 entra en órbita de la Luna",
        "Tras una corrección de rumbo y una maniobra de poco más de nueve minutos, la nave "
        "norteamericana Lunar Orbiter 3 ha quedado en órbita alrededor de la Luna. En su primera "
        "trayectoria pasa a unos 210 kilómetros de la superficie en el punto más cercano y se aleja "
        "hasta unos 1 802 en el extremo opuesto. La tarea de sus cámaras será examinar con mayor "
        "detalle sitios ya escogidos como posibles lugares de descenso para las expediciones del "
        "programa Apolo.",
        "Reconstrucción del 8 de febrero de 1967 · NASA, Lunar Orbiter 3 · Entrada en órbita, 8 de "
        "febrero, cronología de la misión",
        "https://science.nasa.gov/mission/lunar-orbiter-3/",
    ),
    "02-27": (
        "Madrid", "Cine",
        "El Ateneo de Madrid dedica otro lunes al cine mexicano",
        "Una maestra de San Martín de Arriba llama a un ingeniero para que levante una escuela. El "
        "proyecto divide al pueblo. Tal es el punto de partida de Pueblito, la cinta de Emilio "
        "Fernández que presentó hoy el Cine Club del Ateneo de Madrid en su salón de actos. Por segundo "
        "lunes consecutivo ocupa la pantalla una película mexicana. El día 20 correspondió el turno a "
        "El tejedor de milagros, dirigida por Francisco del Villar.",
        "Reconstrucción del 27 de febrero de 1967 · Ateneo de Madrid, programa de mano de Pueblito y "
        "Memoria 1962–1967, sesiones de febrero · Sinopsis de Canal 22",
        "https://archivo.ateneodemadrid.com/index.php/informationobject/browse?collection=23926&"
        "creators=353&media=print&names=173311&sf_culture=en&sort=lastUpdated&sortDir=desc&"
        "topLod=0",
        ATENEO,
        "https://cinema22.canal22.org.mx/sinopsis.php?barra=Cineteca&id=638",
    ),
    "03-02": (
        "San Luis Potosí", "Sociedad",
        "Comienza un grupo de ayuda mutua en la penitenciaría",
        "Una reunión informativa celebrada hoy en la penitenciaría de San Luis Potosí dio origen a un "
        "grupo de Alcohólicos Anónimos. Con la asistencia de miembros de la agrupación comenzó sus "
        "trabajos el nuevo círculo, que tomó el nombre de Plan de San Luis.",
        "Reconstrucción del 2 de marzo de 1967 · AA México, cronología de 1967 · Reunión informativa "
        "del 2 de marzo",
        AA,
    ),
    "03-19": (
        "Tampico", "Sociedad",
        "Proponen consultar a los grupos de Alcohólicos Anónimos del país",
        "La conveniencia de contar con una oficina de servicios generales en la capital de la República "
        "se planteó en el sexto congreso nacional de Alcohólicos Anónimos. Durante el encuentro de ayer "
        "y hoy en Tampico se sugirió un paso previo a la solicitud de apertura de la oficina. Los "
        "grupos del país habrían de dar a conocer primero su parecer en una consulta.",
        "Reconstrucción del 19 de marzo de 1967 · AA México, cronología de 1967 · VI Congreso, 18 y 19 "
        "de marzo · Propuesta del encuentro, sin fecha de sesión",
        AA,
    ),
    "04-10": (
        "Madrid", "Cine",
        "Francisco del Villar vuelve a la pantalla del Ateneo",
        "Alrededor del lecho de un hombre rico se impacientan los herederos. Don Lacho, para desazón de "
        "la familia, se resiste a morir. Con este asunto de comedia se presentó hoy en el salón de "
        "actos del Ateneo de Madrid la cinta mexicana Los cuervos están de luto. El Cine Club dio a "
        "conocer en febrero otra obra del mismo director, Francisco del Villar, al exhibir El tejedor "
        "de milagros. La película de hoy es también una producción de Sagitario Films.",
        "Reconstrucción del 10 de abril de 1967 · Ateneo de Madrid, programa de mano de Los cuervos "
        "están de luto y Memoria 1962–1967, 20 de febrero y 10 de abril · Sinopsis de SensaCine México",
        "https://archivo.ateneodemadrid.com/index.php/informationobject/browse?collection=23926&"
        "creators=353&names=177464&sort=alphabetic&sortDir=desc&topLod=0",
        ATENEO,
        "https://www.sensacine.com.mx/peliculas/pelicula-1000016256/",
    ),
    "04-22": (
        "Aguascalientes", "Letras",
        "Desiderio Macías Silva gana los Juegos Florales",
        "El Teatro Morelos recibió hoy a los participantes en los trigésimos cuartos Juegos Florales de "
        "Aguascalientes. El premio del certamen correspondió al doctor Desiderio Macías Silva, quien lo "
        "recibió de manos de Leticia I. La reina de la Feria presidió la ceremonia acompañada por la "
        "princesa Patricia y su corte.",
        "Reconstrucción del 22 de abril de 1967 · UAA, Bóveda Jesús F. Contreras · XXXIV Juegos "
        "Florales de Aguascalientes, ceremonia y pie de fotografía de la premiación",
        CENTENARY,
        "https://bovedacontreras.uaa.mx/coleccion-universitaria/",
    ),
    "04-24": (
        "París", "Deporte",
        "Un dibujo de pájaros anuncia en París los Juegos de México",
        "Con un diseño de Manuel Villazón se promovieron hoy ante la prensa de París los próximos "
        "Juegos Olímpicos de México. El dibujo, titulado Pájaros, forma parte del material de promoción "
        "de la justa deportiva. La reunión en la Casa de América Latina tuvo por objeto estrechar los "
        "vínculos entre las dos ciudades que se preparan para recibir a los atletas el año venidero. A "
        "Grenoble, en Francia, le corresponden los Juegos de Invierno y a la capital mexicana los de "
        "verano.",
        "Reconstrucción del 24 de abril de 1967 · Eloisa Mora Ojeda, El diseño de una época, Revista de "
        "la Universidad de México, julio de 2024 · Conferencia de prensa del 24 de abril",
        "https://unamglobal.unam.mx/global_revista/el-diseno-de-una-epoca-mexico-1968-y-la-imaginacion-creativa/",
    ),
    "05-07": (
        "Montecarlo", "Deportes",
        "Pedro Rodríguez suma dos puntos en Mónaco",
        "El mexicano Pedro Rodríguez se clasificó quinto en el Gran Premio de Mónaco con el Cooper "
        "Maserati número 11. Dio 96 vueltas al circuito, tantas como Mike Spence, que quedó sexto. Al "
        "mexicano le corresponden dos puntos y a Spence uno. Denny Hulme cubrió las cien vueltas de la "
        "prueba en dos horas, 34 minutos, 34 segundos y tres décimas al volante de un Brabham Repco. "
        "Tras él se clasificaron Graham Hill, a una vuelta, Chris Amon, a dos, y Bruce McLaren, a tres.",
        "Reconstrucción del 7 de mayo de 1967 · Fórmula 1, Gran Premio de Mónaco · Clasificación del 7 "
        "de mayo, puestos 1 a 6",
        "https://www.formula1.com/en/results/1967/races/245/monaco/race-result",
    ),
    "10-10": (
        "París", "Universidad",
        "Se abren los cursos en la Casa de México de París",
        "En la Ciudad Universitaria de París se inauguraron hoy los cursos de la Casa de México. La "
        "ceremonia figura entre las actividades de la delegación mexicana de intercambio cultural que "
        "encabeza el secretario de Educación Pública, Agustín Yáñez.",
        "Reconstrucción del 10 de octubre de 1967 · Trayectoria de Agustín Yáñez, delegación de "
        "intercambio cultural · Registro de ANUIES, PDF p. 7",
        YANEZ,
        ANUIES,
    ),
    "10-12": (
        "París", "Cultura",
        "Descubren en París una estatua de Justo Sierra",
        "En la plaza de la América Latina, junto a la Porte Champerret, se descubrió hoy una estatua "
        "del maestro mexicano Justo Sierra. El acto forma parte de la visita de la delegación cultural "
        "mexicana que preside Agustín Yáñez. Dos días antes se habían inaugurado los cursos de la Casa "
        "de México en la Ciudad Universitaria de París.",
        "Reconstrucción del 12 de octubre de 1967 · Trayectoria de Agustín Yáñez, actos del 10 y 12 de "
        "octubre · Archives de Paris, inventario del monumento",
        YANEZ,
        "https://archives.paris.fr/_depot_ad75/_depot_arko/ead/INV1972.pdf#page=93",
    ),
    "10-13": (
        "París", "Universidad",
        "Libros especializados para la Universidad de París",
        "Un acervo de libros especializados fue entregado hoy al Instituto de Arqueología y Artes de la "
        "Universidad de París. La entrega es una de las actividades de intercambio de la delegación "
        "mexicana que encabeza Agustín Yáñez. Esta semana la delegación ha participado también en la "
        "apertura de cursos de la Casa de México.",
        "Reconstrucción del 13 de octubre de 1967 · Trayectoria de Agustín Yáñez, entrega del 13 de "
        "octubre · Registro de ANUIES, PDF p. 7",
        YANEZ,
        ANUIES,
    ),
    "10-17": (
        "Roma", "Cultura",
        "Yáñez habla en el Campidoglio de las culturas indígenas de México",
        "La Semana Cultural Mexicana, inaugurada ayer en Roma, llevó hoy al Campidoglio una conferencia "
        "de Agustín Yáñez. El secretario de Educación Pública disertó sobre el esplendor de las "
        "culturas indígenas de México. Yáñez encabeza la delegación de intercambio cultural que la "
        "semana pasada estuvo en París, donde se rindió homenaje a Justo Sierra.",
        "Reconstrucción del 17 de octubre de 1967 · Trayectoria de Agustín Yáñez, conferencia del día "
        "17 y Semana Cultural del 16 al 21 de octubre · ANUIES, PDF p. 7",
        YANEZ,
        ANUIES,
    ),
    "11-16": (
        "Aguascalientes", "Vida local",
        "Una peluquería sirve de salón para una junta de ayuda mutua",
        "Un sillón de peluquero hizo esta noche las veces de tribuna en una reunión de Alcohólicos "
        "Anónimos. Catorce personas concurrieron a la que la agrupación señala como su primera junta en "
        "la ciudad de Aguascalientes. De los asistentes, siete eran ferrocarrileros.",
        "Reconstrucción del 16 de noviembre de 1967 · AA México, cronología de 1967 · Primera junta "
        "local del 16 de noviembre",
        AA,
    ),
}
