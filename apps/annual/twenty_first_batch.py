"""Batch XXI. Event dates and dated statements, with retrospective sources identified."""

STORIES = {
    ("01-13", "trinidad-antillas"): (
        "Kingston", "Futbol",
        "Dos goles consecutivos dan el triunfo a Trinidad y Tobago",
        "En Kingston, las selecciones de Trinidad y Tobago y de las Antillas Neerlandesas "
        "llegaron al descanso sin goles. Patrick Small abrió la cuenta al minuto 75 y Warren "
        "Archibald hizo el segundo al siguiente. De penalti, las Antillas acortaron la "
        "distancia a tres minutos del final. El dos a uno quedó firme en el torneo "
        "eliminatorio del Caribe.",
        "Reconstrucción del 13 de enero de 1967 · RSSSF, compilación retrospectiva de la III "
        "Copa de Naciones de la Concacaf, eliminatoria del Caribe, grupo 1, partido 3.",
        "https://www.rsssf.org/tablesc/conca67det.html",
    ),
    ("01-28", "junta-apolo"): (
        "Estados Unidos", "Ciencia",
        "Una junta investigará el incendio de la nave Apolo",
        "La agencia espacial norteamericana constituyó hoy una junta para investigar el "
        "incendio ocurrido ayer durante el ensayo en tierra de la nave Apolo. En la prueba "
        "perdieron la vida los tres tripulantes, Virgil Grissom, Edward White y Roger "
        "Chaffee.",
        "Reconstrucción del 28 de enero de 1967 · NASA, Apollo 204 Review Board, p. 22 del "
        "PDF. El memorando interno del 3 de febrero acredita la fecha de constitución de la "
        "junta, sin establecer cuándo se dio a conocer.",
        "https://www.nasa.gov/wp-content/uploads/static/history/Apollo204/summary.pdf#page=22",
    ),
    ("02-21", "barroco-de-la-maza"): (
        "Ciudad de México", "Arte",
        "El primer barroco en los cursos de invierno",
        "Francisco de la Maza dedicó su conferencia de hoy al primer barroco. La disertación "
        "forma parte de los cursos de invierno de la Facultad de Filosofía y Letras de la "
        "Universidad Nacional Autónoma de México.",
        "Reconstrucción del 21 de febrero de 1967 · IIE-UNAM, Anales 37, informe "
        "retrospectivo de actividades, p. 118. Fecha de la conferencia de Francisco de la "
        "Maza.",
        "https://www.analesiie.unam.mx/pdf/37_117-125.pdf#page=2",
    ),
    ("04-01", "copa-regiomontanos"): (
        "México", "Futbol",
        "El Nuevo León y el Monterrey ganan en la Copa",
        "Dos triunfos para los cuadros regiomontanos en la segunda jornada de la Copa. El "
        "Nuevo León se adelantó desde el primer minuto con gol de José Álvarez Crespo y "
        "venció por tres a uno a la Universidad Nacional. En el otro encuentro, el Monterrey "
        "se impuso al León por dos a uno. Miguel Ángel Saint-André rompió el empate a los 66 "
        "minutos.",
        "Reconstrucción del 1 de abril de 1967 · RSSSF, compilación retrospectiva de la Copa "
        "México 1967/68, fase de grupos, jornada 2, partidos del 1 de abril.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("04-02", "ramirez-cruz-azul"): (
        "México", "Futbol",
        "Un tanto de Ramírez deja al Guadalajara sin respuesta",
        "El Cruz Azul se impuso por la mínima diferencia al Guadalajara en el torneo de Copa. "
        "Marco Antonio Ramírez consiguió a los 66 minutos el único gol del partido. En otro "
        "encuentro, Francisco Linares anotó una vez en cada tiempo para dar al Toluca el "
        "triunfo por dos a cero sobre el Atlante.",
        "Reconstrucción del 2 de abril de 1967 · RSSSF, compilación retrospectiva de la Copa "
        "México 1967/68, fase de grupos, jornada 2, partidos del 2 de abril.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("04-30", "onofre-guadalajara"): (
        "México", "Futbol",
        "Dos tantos de Onofre dan el triunfo al Guadalajara",
        "Alberto Onofre abrió la cuenta a los cuatro minutos y volvió a marcar a los "
        "cuarenta. Con esos dos tantos del primer tiempo, el Guadalajara venció al Nuevo León "
        "en la Copa. En la misma jornada, el Toluca derrotó al Oro por cuatro a cero, con dos "
        "goles de Francisco Linares y dos de Vicente Pereda.",
        "Reconstrucción del 30 de abril de 1967 · RSSSF, compilación retrospectiva de la Copa "
        "México 1967/68, fase de grupos, jornada 6, partidos del 30 de abril.",
        "https://rsssf.org/tablesm/mex68.html",
    ),
    ("05-16", "ronda-kennedy"): (
        "Ginebra", "Economía",
        "Acuerdo de principio en las negociaciones de Ginebra",
        "Las delegaciones que negocian en Ginebra han logrado un entendimiento sobre los "
        "puntos principales de la Ronda Kennedy, informó hoy el presidente Johnson. Se "
        "discuten millares de tarifas aduaneras que afectan al comercio entre más de "
        "cincuenta países. Quedan aún por precisar los términos del convenio y obtener la "
        "aprobación de los gobiernos.",
        "Reconstrucción del 16 de mayo de 1967 · Declaración de Lyndon B. Johnson sobre la "
        "Ronda Kennedy, archivo de la presidencia estadounidense, UCSB. Fecha del anuncio de "
        "acuerdo preliminar.",
        "https://www.presidency.ucsb.edu/documents/statement-the-president-the-general-agreement-reached-the-kennedy-round-trade-negotiations",
    ),
    ("06-13", "seguridad-federal"): (
        "Estados Unidos", "Trabajo",
        "La prevención de accidentes queda a cargo de cada jefe federal",
        "El presidente Johnson encargó hoy a los responsables de cada dependencia federal de "
        "los Estados Unidos averiguar y eliminar las causas de los accidentes de trabajo. "
        "Recordó la meta del programa que se emprendió en febrero de 1965 para reducir en "
        "treinta por ciento las lesiones accidentales del personal federal de aquí a 1970.",
        "Reconstrucción del 13 de junio de 1967 · Declaración de Lyndon B. Johnson sobre "
        "prevención de accidentes en el gobierno federal, archivo UCSB. Fecha de la "
        "declaración.",
        "https://www.presidency.ucsb.edu/documents/statement-the-president-accident-prevention-the-federal-government",
    ),
    ("08-18", "bonneville"): (
        "Estados Unidos", "Energía",
        "Bonneville se dispone a celebrar treinta años",
        "El presidente Johnson ha señalado el 20 de agosto para conmemorar los treinta años "
        "de la ley que firmó Franklin D. Roosevelt en 1937 sobre el proyecto de Bonneville. "
        "Según la proclama de hoy, la administración eléctrica de Bonneville aprovecha ya "
        "veintiuna presas federales y otras nueve se hallan en construcción.",
        "Reconstrucción del 18 de agosto de 1967 · Lyndon B. Johnson, proclama 3800, archivo "
        "UCSB. Fecha de la proclama que señala el 20 de agosto para la conmemoración.",
        "https://www.presidency.ucsb.edu/documents/proclamation-3800-thirtieth-anniversary-the-bonneville-project-act",
    ),
    ("10-06", "riva-palacio"): (
        "Ciudad de México", "Cultura",
        "Vicente Riva Palacio en la tribuna de Bellas Artes",
        "La vida y la obra de Vicente Riva Palacio ocuparon hoy la atención de la doctora "
        "Clementina Díaz y de Ovando en la sala Manuel M. Ponce del Palacio de Bellas Artes. "
        "La conferencia pertenece al ciclo dedicado a la vida y la cultura en México al "
        "triunfo de la República en 1867.",
        "Reconstrucción del 6 de octubre de 1967 · IIE-UNAM, Anales 37, informe retrospectivo "
        "de actividades, p. 120. Fecha de la conferencia de Clementina Díaz y de Ovando.",
        "https://www.analesiie.unam.mx/pdf/37_117-125.pdf#page=4",
    ),
}
