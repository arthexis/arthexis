"""Public contextual references. No imports from campaign or game state."""

from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

from django.urls import reverse

from . import tlatelolco


@dataclass(frozen=True)
class Resource:
    slug: str
    country: str
    place: str
    kind: str
    title: str
    year: str
    note: str
    source: str
    url: str
    rights: str = "Sólo referencia. Consultar derechos con el archivo."
    known: str = ""
    issued: str = ""
    status: str = "Documento"
    online: bool = True
    supplements: tuple[tuple[str, str], ...] = ()


RESOURCES = (
    Resource(
        "monterrey", "México", "Monterrey · Nuevo León", "Plano",
        "Monterrey en 1966", "1966",
        "Plano de la ciudad y su expansión hacia San Nicolás. Figura 1.8, página digital 16.",
        "UANL · Facultad de Economía",
        "https://conl-mx.s3.amazonaws.com/documents/document_files/000/000/180/original/Ciudad_dispersa.pdf?1629499673=#page=16",
    ),
    Resource(
        "panorama", "México", "Monterrey · Nuevo León", "Plano",
        "Panorama comercial", "1958–1961",
        "El centro urbano visto en perspectiva. Intervalo de datación del estudio, sin año preciso.",
        "Cruz Bravo · Actas, núm. 11",
        "https://actas.uanl.mx/index.php/revista/article/view/83",
        rights="Artículo CC BY 4.0. Verificar aparte los derechos del plano del AGENL.",
    ),
    Resource(
        "carreteras", "México", "República Mexicana", "Mapa",
        "Red principal de carreteras", "1967",
        "Mapa de junio, al final del informe sobre carreteras. Consulta retrospectiva.",
        "Banco Mundial · Main Highway Network",
        "https://documents1.worldbank.org/curated/en/126171468282926535/pdf/multi0page.pdf#page=38",
        issued="11 de enero de 1968",
    ),
    Resource(
        "habana", "Cuba", "La Habana · Havana", "Plano",
        "Plano de la Habana", "1963",
        "Calles, relieve pictórico e índice. Plano de Francisco Rojo García.",
        "Historic Maps of Cuba, Cushing Memorial Library and Archives, Texas A&M University · "
        "1198264 · G4924.H3 1963 .T8",
        "https://digitalcollections.library.tamu.edu/node/5587",
        online=False,
        rights="Sin copyright conocido en Estados Unidos según la ficha. Otros territorios pueden aplicar restricciones.",
    ),
    Resource(
        "cuba", "Cuba", "Isla de Cuba", "Mapa",
        "Caminos de Cuba", "1964",
        "Red vial de la isla en un mapa de la CIA.",
        "Library of Congress · 2002627935 en Wikimedia Commons",
        "https://commons.wikimedia.org/wiki/File:Cuba._LOC_2002627935.jpg",
    ),
    Resource(
        "laredo", "Estados Unidos", "Laredo · Texas · frontera con México", "Mapa",
        "Laredo East", "1965",
        "Hoja topográfica del USGS a escala 1:24 000. La fecha del mapa es anterior a la impresión.",
        "University of North Texas",
        "https://texashistory.unt.edu/ark:/67531/metapth455015/",
        issued="1967",
    ),
    Resource(
        "texas", "Estados Unidos", "Texas · Tejas", "Almanaque",
        "Texas Almanac, 1966–1967", "1965",
        "Edición del aniversario. Guía estatal e industrial de Texas.",
        "University of North Texas",
        "https://texashistory.unt.edu/ark:/67531/metapth113808/",
    ),
    Resource(
        "orleans", "Estados Unidos", "Nueva Orleans · New Orleans · Luisiana · Louisiana", "Mapa",
        "Nueva Orleans y sus alrededores", "1967",
        "Levantamiento topográfico a escala 1:62 500. Consulta retrospectiva.",
        "USGS · 867153",
        "https://store.usgs.gov/product/867153",
        online=False,
        issued="1969",
    ),
    Resource(
        "le-pretre", "Estados Unidos", "Nueva Orleans · Vieux Carré · Luisiana", "Arquitectura",
        "Le Pretre Mansion", "1836",
        "Construcción original en 716 Dauphine Street. Archivo gráfico reunido después de 1933.",
        "Library of Congress · Fotografías HABS en Wikimedia Commons",
        "https://commons.wikimedia.org/wiki/Category:Le_Pretre_Mansion,_New_Orleans",
        rights="HABS · Sin restricciones conocidas para imágenes federales. El material de terceros puede tener restricciones.",
    ),
    Resource(
        "miami", "Estados Unidos", "Miami · Florida · Dade", "Plano",
        "Planos de seguros Sanborn", "1950",
        "Cartografía urbana preparada para seguros contra incendios. Incluye el distrito de mayor densidad.",
        "Library of Congress · Sanborn, vol. 1 en Wikimedia Commons",
        "https://commons.wikimedia.org/wiki/Category:Sanborn_Fire_Insurance_Map_from_Miami,_Dade_County,_Florida,_Volume_1,_1950",
        rights="Colección Sanborn declarada de dominio público por la Library of Congress.",
    ),
    Resource(
        "plan-piloto", "Cuba", "La Habana · Havana", "Urbanismo",
        "Plan piloto de La Habana", "1959",
        "Directivas y diseños preliminares. La propuesta no acredita la ejecución de las obras.",
        "University of Miami · Arquitectura, arc5000/46, p. 38",
        "https://digitalcollections.library.miami.edu/digital/collection/arc5000/id/46/",
        online=False,
        rights="© Autor de la obra, según University of Miami. Sólo referencia.",
        status="Proyecto",
    ),
    Resource(
        "pani", "México", "Monterrey · Nuevo León", "Archivo",
        "Fondo Mario Pani Darqui", "1953",
        "Año de fundación de la Fototeca del Tec. El fondo del arquitecto contiene documentos de distintas fechas y lugares.",
        "Tecnológico de Monterrey",
        "https://tec.mx/es/patrimonio-cultural",
        status="Colección",
    ),
    Resource(
        "republica", "México", "República Mexicana", "Mapa",
        "Mapa de la República Mexicana", "1962",
        "Carreteras, señales y tabla de distancias con cuatro recuadros.",
        "UWM · American Geographical Society Library (requiere JavaScript)",
        "https://collections.lib.uwm.edu/digital/collection/agdm/id/32855/",
        rights="Derechos del Board of Regents of the University of Wisconsin System. Sólo referencia.",
    ),
    Resource(
        "olimpico", "México", "Ciudad de México · Distrito Federal", "Urbanismo",
        "Los sitios de competencia", "1967",
        "Plano de las sedes previstas. Publicado en Calli, núm. 30, p. 25. Figura 5 en el estudio del IIE.",
        "IIE-UNAM · Anales 96 (2010)",
        "https://www.analesiie.unam.mx/pdf/96_77-107.pdf#page=11",
        issued="noviembre–diciembre de 1967",
        status="Proyecto",
    ),
    Resource(
        "universitario", "México", "San Nicolás de los Garza · Monterrey · Nuevo León", "Lugar",
        "Estadio Universitario", "1967",
        "Ciudad Universitaria. El estadio abrió sus puertas el 30 de mayo.",
        "UANL · Inauguración del estadio",
        "https://www.uanl.mx/noticias/estadio-universitario-50-anos-de-grandes-historias-2/",
        known="1967-05-30",
        status="Existente",
    ),
    Resource(
        "bellas-artes", "México", "Ciudad de México · Distrito Federal", "Arquitectura",
        "Palacio de Bellas Artes", "1934",
        "El antiguo proyecto del Teatro Nacional se inauguró como Palacio de Bellas Artes el 29 de septiembre.",
        "Secretaría de Cultura · Teatro del Palacio",
        "https://sic.cultura.gob.mx/ficha.php?table=teatro&table_id=396",
        known="1934-09-29",
        status="Existente",
    ),
    Resource(
        "obispado", "México", "Monterrey · Nuevo León", "Lugar",
        "El Obispado", "1956",
        "Palacio del Obispado. El museo regional abrió al público el 20 de septiembre.",
        "Secretaría de Cultura · El Obispado de Monterrey",
        "https://sic.cultura.gob.mx/ficha.php?table=museo&table_id=612",
        known="1956-09-20",
        status="Existente",
    ),
    Resource(
        "antropologia", "México", "Ciudad de México · Distrito Federal", "Lugar",
        "Museo Nacional de Antropología", "1964",
        "Sede del Bosque de Chapultepec, inaugurada el 17 de septiembre.",
        "Secretaría de Cultura · Museo Nacional de Antropología",
        "https://sic.cultura.gob.mx/ficha.php?table=museo&table_id=807",
        known="1964-09-17",
        status="Existente",
    ),
    Resource(
        "comandancia", "Estados Unidos", "San Antonio · Texas", "Lugar",
        "Spanish Governor’s Palace · Comandancia", "1930",
        "El edificio restaurado abrió como museo municipal el 7 de julio.",
        "Texas State Historical Association · Spanish Governor’s Palace, Comandancia",
        "https://www.tshaonline.org/handbook/entries/spanish-governors-palace-comandancia",
        status="Existente", online=False,
    ),
    Resource(
        "cabildo", "Estados Unidos", "Nueva Orleans · Luisiana", "Lugar",
        "El Cabildo y el Presbytère", "1908–1912",
        "La ciudad cedió ambos edificios al museo en 1908. La inauguración del museo "
        "se celebró el 30 de abril de 1912, en el centenario de la incorporación de Luisiana.",
        "Louisiana State Museums · Historia de los museos estatales",
        "https://louisianastatemuseum.org/history-louisiana-state-museums",
        status="Existente", online=False,
    ),
    Resource(
        "vizcaya", "Estados Unidos", "Miami · Florida", "Lugar",
        "Vizcaya", "1953",
        "La casa y los jardines de James Deering pasaron a manos del condado en 1951. "
        "Vizcaya recibió al público como museo desde 1953.",
        "Vizcaya Museum and Gardens · Vizcaya After Deering",
        "https://vizcaya.org/yours-truly/vizcaya-after-deering/",
        status="Existente", online=False,
    ),
    Resource(
        "baytown", "Estados Unidos", "Baytown · Highlands · Texas", "Directorio",
        "Directorio urbano de Baytown y Highlands", "1967",
        "Referencia para localizar comercios y servicios del área de la bahía. Edición anual.",
        "Robert Morton Baldwin · The Portal to Texas History · metapth1582422",
        "https://texashistory.unt.edu/ark:/67531/metapth1582422/",
        issued="1967",
    ),
    Resource(
        "casa-marti", "Cuba", "La Habana · Habana Vieja", "Lugar",
        "Museo Casa Natal de José Martí", "1925",
        "Museo fundado el 28 de enero. Su acervo comprende documentos históricos.",
        "Cuba Travel · Cultura en La Habana · Museo Casa Natal de José Martí",
        "https://www.cuba.travel/destinos/lahabana/quehacer/cultura",
        status="Existente",
    ),
    Resource(
        "palacio-habana", "Cuba", "La Habana", "Lugar",
        "Palacio de Bellas Artes", "1955",
        "El Museo Nacional abrió su nueva sede al público el 14 de diciembre. "
        "Lo consigna la carta dirigida a Duncan Phillips el 23 de julio de 1956.",
        "Patronato de Bellas Artes y Museos Nacionales · The Phillips Collection · IRD 7423, p. 3",
        "https://s3.amazonaws.com/archives.phillipscollection.org/pdf/IRD_7423_0.pdf#page=3",
        issued="23 de julio de 1956", status="Existente",
    ),
    Resource(
        "rectoria", "México", "San Nicolás de los Garza · Monterrey · Nuevo León", "Lugar",
        "Torre de Rectoría de la Universidad de Nuevo León", "1961",
        "En Ciudad Universitaria, la torre fue inaugurada el 8 de septiembre por "
        "el presidente Adolfo López Mateos.",
        "UANL · Antecedentes históricos 1953–1973 · Septiembre de 1961",
        "https://www.uanl.mx/antecedentes-historicos-1953-1973/",
        status="Existente",
    ),
    Resource(
        "anuario-arquitectura", "México", "Monterrey · Nuevo León", "Archivo",
        "Anuario de la Facultad de Arquitectura", "Curso 1967–1968",
        "La ficha describe planes de estudio, trabajos escolares y organizaciones "
        "estudiantiles de la Universidad de Nuevo León. Consulta retrospectiva.",
        "Hemeroteca Digital UANL · Fondo Universitario · 12617",
        "https://hemerotecadigital.uanl.mx/items/show/12617",
        issued="1 de junio de 1968", status="Retrospectiva",
        rights="Sólo ficha bibliográfica. La Hemeroteca protege sus contenidos.",
    ),
    Resource(
        "saens", "Estados Unidos", "Roma · Condado de Starr · Texas", "Arquitectura",
        "Nestor Saéns Store", "Informe de 1962",
        "Edificio de ladrillo en Hidalgo Street y Juarez Alley. Fue cantina y sirvió "
        "temporalmente de aula. El informe lo describe sin ocupante, como almacén de "
        "maquinaria. Se desconoce su uso en 1967.",
        "National Park Service · Historic American Buildings Survey · HABS TX-3129 · Roma, Texas",
        "https://tile.loc.gov/storage-services/master/pnp/habshaer/tx/tx0200/tx0202/data/tx0202data.pdf#page=2",
        online=False,
        rights="Referencia al informe federal. Las fotografías y los materiales de terceros "
        "requieren una comprobación independiente.",
    ),
    Resource(
        "bigfoot", "Estados Unidos", "Bigfoot · Condado de Frio · Texas", "Mapa",
        "Bigfoot Quadrangle", "1964",
        "Hoja topográfica de poblaciones, relieve y cursos de agua a escala 1:24 000. "
        "Proyección policónica, datum NAD27.",
        "USGS · University of North Texas Libraries · metapth455940",
        "https://texashistory.unt.edu/ark:/67531/metapth455940/",
        issued="Impresión de 1967",
        rights="Referencia a la hoja del USGS. Consultar la cartela y las condiciones de UNT.",
    ),
    Resource(
        "overtown", "Estados Unidos", "Overtown · Miami · Florida", "Plano",
        "Parcelario de Overtown", "1967",
        "La traza de las calles y la división de las parcelas figuran en el plano de 1967 "
        "reproducido en un estudio posterior del barrio.",
        "University of Miami · Overtown Map Project · Historic Plat Map, p. 3",
        "https://www.cucd.arc.miami.edu/_assets/pdf/Overtown-Report.pdf#page=3",
        status="Retrospectiva",
        rights="Sólo enlace. No se ha acreditado permiso para reproducir el plano ni el estudio.",
    ),
    Resource(
        "poey", "Cuba", "La Habana · Capitolio", "Lugar",
        "Museo de Ciencias Felipe Poey", "1964",
        "El museo abrió al público en el Capitolio habanero el 26 de mayo. La crónica "
        "recuerda los dioramas y el planetario de aquella etapa.",
        "Savia · N.º 82 · Historia del museo, p. 1",
        "https://sos-de-fra-1.exo.io/patria-libros/books/National_Museum_of_Natural_History/Revista_Savia_2019_05.pdf#page=1",
        issued="26 de mayo de 2019", status="Existente",
    ),
    Resource(
        "artes-decorativas", "Cuba", "El Vedado · La Habana", "Lugar",
        "Museo Nacional de Artes Decorativas", "1964",
        "El 24 de julio se inauguró en El Vedado este museo dedicado a las artes decorativas.",
        "Cuba Travel · Guía de La Habana, p. 37",
        "https://www.cuba.travel/Portals/0/Publicaciones/Destinations/Habana/Gu%C3%ADa%20gratis%20para%20viajar%20a%20La%20Habana%202020.pdf?ver=VRkIdZnzlvq-tZ-VIEacUw%3D%3D#page=37",
        issued="Guía de 2020", status="Existente",
    ),
    Resource(
        "fraccionamientos", "México", "Monterrey y municipios vecinos · Nuevo León", "Mapa",
        "Fraccionamientos aprobados", "1961–1966",
        "Noé Francisco Márquez Zavala reconstruyó las aprobaciones a partir del Plan Director "
        "de la Subregión Monterrey de 1967. La aprobación de un fraccionamiento no acredita "
        "su ocupación. La mancha urbana es de 2020. Los límites municipales son de referencia.",
        "Fondo Editorial de Nuevo León · Geografía de Nuevo León, mapa 3, p. 151 (PDF 153)",
        "https://fondoeditorialnl.gob.mx/wp-content/uploads/2025/06/610-Geografia-de-Nuevo-Leon-2024.pdf#page=153",
        issued="Estudio de 2024", status="Retrospectiva", online=False,
    ),
    Resource(
        "ferrocarril-indice", "México", "Archivo UANL (Nuevo León) · estación sin localizar", "Archivo",
        "Estación del Ferrocarril", "1967",
        "El índice de Reportajes de Alvarado registra este título en el apartado de películas "
        "de 16 mm. La entrada no identifica la estación ni permite ver la filmación.",
        "Dinorah Zapata Vázquez · UANL, índice de la videoteca, núm. 78, p. 7 (PDF 10)",
        "https://cd.dgb.uanl.mx/bitstream/handle/201504211/7227/19412.pdf?isAllowed=y&sequence=1#page=10",
        issued="Introducción fechada en 1997", status="Retrospectiva",
    ),
    Resource(
        "mercado-juarez", "México", "Monterrey · Nuevo León", "Lugar",
        "Mercado Juárez", "1909",
        "El mercado se inauguró el 2 de abril de 1909. La historia de la ciudad sitúa la "
        "obra en el periodo de la gran industria. Sin datos de puestos ni tarifas de 1967.",
        "Isidro Vizcaya Canales · Los orígenes de la industrialización de Monterrey, p. 103 (PDF 121)",
        "https://www.fondoeditorialnl.gob.mx/pdfs/losorigenes.pdf#page=121",
        issued="Obra de 1969, reimpresa en 2017", status="Retrospectiva", online=False,
    ),
    Resource(
        "brownsville", "Estados Unidos", "Brownsville · Texas · frontera con México", "Mapa",
        "Brownsville en dos hojas", "1955–1956",
        "Las hojas topográficas del oeste y del este se leen a escala 1:24 000, con proyección "
        "policónica y datum NAD27. Los trazados no confirman qué cruces operaban en 1967.",
        "USGS · UNT · West Brownsville, hoja de 1956 impresa en 1959",
        "https://texashistory.unt.edu/ark:/67531/metapth457439/",
        supplements=((
            "USGS · UNT · East Brownsville, hoja de 1955 impresa en 1961",
            "https://texashistory.unt.edu/ark:/67531/metapth446655/",
        ),),
        rights="Sólo enlaces a las fichas del USGS en la Universidad del Norte de Texas. "
        "Consultar las cartelas y las condiciones del archivo.",
    ),
    Resource(
        "biblioteca-marti", "Cuba", "La Habana · Plaza de la República al inaugurarse", "Arquitectura",
        "Biblioteca Nacional José Martí", "1958",
        "El 21 de febrero se inauguró el edificio, dispuesto en torno a una torre para los "
        "libros y las colecciones. El discurso de Emeterio S. Santovenia fecha la ceremonia.",
        "Revista de la Biblioteca Nacional José Martí · UFDC, pp. 11 y 19 (PDF 7 y 15)",
        "https://ufdcimages.uflib.ufl.edu/AA/00/06/82/07/00038/Revista%20BNJM_1957_octubre-diciembre.pdf#page=7",
        issued="Fascículo de octubre a diciembre de 1957, publicado después del acto de 1958",
        status="Existente",
    ),
    Resource(
        "metro-obras", "México", "Distrito Federal · Ciudad de México", "Lugar",
        "Comienzan las obras del Metro", "1967",
        "El 19 de junio Alfonso Corona del Rosal presidió la ceremonia de inicio de las obras. "
        "El proyecto inicial iba de Chapultepec a Zaragoza. En 1967 aún no había servicio.",
        "Centro Cultural Universitario Tlatelolco · UNAM, Boletín M68 núm. 73",
        "https://tlatelolco.unam.mx/boletin-m68-n73/",
        issued="5 de septiembre de 2022", status="En construcción",
    ),
    Resource(
        "finca-vigia", "Cuba", "San Francisco de Paula · La Habana", "Lugar",
        "Finca Vigía", "1962",
        "La casa donde vivió Ernest Hemingway en San Francisco de Paula se convirtió en museo "
        "el 21 de julio de 1962. Las fuentes posteriores no fijan las condiciones de visita de 1967.",
        "Cuba Travel · Guía de La Habana, p. 57",
        "https://www.cuba.travel/Portals/0/Publicaciones/Destinations/Habana/Gu%C3%ADa%20gratis%20para%20viajar%20a%20La%20Habana%202020.pdf?ver=VRkIdZnzlvq-tZ-VIEacUw%3D%3D#page=57",
        issued="Guía de 2020", status="Existente",
        supplements=((
            "Patrick Steel · Museums Journal, mayo de 2005 · Finca Vigía Foundation",
            "https://fincafoundation.org/preservation-ordered/",
        ),),
    ),
    Resource(
        "catalogo-jauregui", "México", "República Mexicana", "Archivo",
        "Mapas y planos contemporáneos de México", "1968",
        "Catálogo de Ernesto Jáuregui O. para localizar referencias cartográficas. "
        "Sólo se cotejó la ficha bibliográfica, sin consultar la obra completa ni los mapas.",
        "IIS-UNAM · Repositorio Universitario · IIS/5966",
        "https://ru.iis.sociales.unam.mx/handle/IIS/5966",
        rights="La ficha indica CC BY-NC-SA 4.0 para la obra. Comprobar por separado los derechos de cada mapa.",
        issued="1968", status="Referencia posterior", online=False,
    ),
    Resource(
        "estacion-golfo", "México", "Monterrey · Nuevo León", "Arquitectura",
        "Antigua estación del Golfo", "1967",
        "El 7 de junio de 1967 la Secretaría de Comunicaciones y Transportes autorizó "
        "la donación del edificio ferroviario. El oficio por sí solo no acredita la apertura "
        "de una oficina de Correos ni la prestación de servicios en esa fecha.",
        "Diario Oficial de la Federación · 24 de septiembre de 1970, p. 17, considerando tercero",
        "https://dof.gob.mx/abrirPDF.php?anio=1970&archivo=24091970-MAT.pdf&repo=repositorio%2F#page=17",
        issued="Decreto publicado en 1970", status="Antecedente documental", online=False,
    ),
    Resource(
        "carso-cuba", "Cuba", "Isla de Cuba", "Mapa",
        "Mapa carsológico de Cuba", "1968",
        "Carta de la Academia de Ciencias de Cuba para situar a grandes rasgos las regiones "
        "de relieve cársico. Es una referencia geográfica posterior al año del periódico.",
        "Academia de Ciencias de Cuba · Universidad de Florida · AA00083150",
        "https://ufdcimages.uflib.ufl.edu/AA/00/08/31/50/00001/AA00083150_00001.pdf#page=1",
        issued="1968", status="Referencia posterior",
    ),
    Resource(
        "hojas-icgc", "Cuba", "Cuba · serie nacional", "Archivo",
        "Cinco hojas cartográficas de Cuba", "1967",
        "La bibliografía registra las hojas 29, 36, 47, 55 y 59 del ICGC a escala 1:100 000. "
        "La relación no reproduce las hojas ni precisa el territorio que abarca cada una.",
        "Revista de la Biblioteca Nacional José Martí · enero–abril de 1970, Fuentes cartográficas, núm. 2",
        "https://ufdcimages.uflib.ufl.edu/AA/00/06/82/07/00063/Revista%20BNJM_1970_enero-abril.pdf#page=64",
        issued="Hojas de 1967 citadas en 1970", status="Bibliografía", online=False,
    ),
    Resource(
        "san-antonio-east", "Estados Unidos", "San Antonio · Texas", "Mapa",
        "San Antonio East Quadrangle", "1967",
        "Hoja topográfica del sector oriental de San Antonio a escala 1:24 000. "
        "La fecha de la carta es 1967. El ejemplar conservado se imprimió dos años después.",
        "USGS · Universidad del Norte de Texas · metapth447149",
        "https://texashistory.unt.edu/ark:/67531/metapth447149/",
        issued="Impresión de 1969",
    ),
    Resource(
        "san-luis-pass", "Estados Unidos", "Isla de Galveston · Texas", "Mapa",
        "San Luis Pass", "1942–1943",
        "El extremo occidental de la isla y el paso hacia el golfo de México, según fotografías "
        "aéreas de 1942 y comprobaciones en tierra de 1943. La línea de costa pudo variar para 1967.",
        "Cuerpo de Ingenieros del Ejército estadounidense · Universidad del Norte de Texas · metapth492899",
        "https://texashistory.unt.edu/ark:/67531/metapth492899/",
        issued="1955", status="Cartografía anterior",
    ),
    Resource(
        "galveston-puerto", "Estados Unidos", "Galveston · Pelican Island · Texas", "Plano",
        "El puerto de Galveston y el paso a Pelican Island", "1957 y 1967",
        "El informe sitúa en 1957 la terminación del puente entre ambas islas y presenta "
        "estimaciones de población para 1967. Los planos de mejora del canal muestran propuestas "
        "posteriores, sin acreditar que esas obras existieran en 1967.",
        "Cuerpo de Ingenieros del Ejército estadounidense · Universidad del Norte de Texas · metapth1048134",
        "https://texashistory.unt.edu/ark:/67531/metapth1048134/",
        issued="Informe de 1971", status="Retrospectiva",
        supplements=((
            "Galveston Harbor and Channel · p. 25, cuadro 1 y puente",
            "https://texashistory.unt.edu/ark:/67531/metapth1048134/m2/1/high_res_d/report.pdf#page=37",
        ),),
    ),
    Resource(
        "el-paso", "Estados Unidos", "El Paso · Texas · frontera con Ciudad Juárez", "Mapa",
        "El Paso, hoja topográfica", "1955",
        "La hoja a escala 1:24 000 distingue en morado las revisiones hechas con fotografías "
        "aéreas de 1967, sin comprobación en tierra. Sirve para orientarse en la ciudad. "
        "La delimitación de El Chamizal se documenta por separado.",
        "Army Map Service y USGS · Universidad de Texas en Austin · El Paso, Tex.",
        "https://maps.lib.utexas.edu/maps/topo/texas/txu-pclmaps-topo-tx-el_paso-1967.jpg",
        rights="Carta de dominio público según el índice de la Universidad de Texas en Austin. "
        "El periódico universitario conserva sus propios derechos.",
        issued="Revisión fotográfica de 1967",
        supplements=((
            "The Prospector · 8 de diciembre de 1967 · siete páginas conservadas, sin portada · UNT",
            "https://texashistory.unt.edu/ark:/67531/metapth1620430/",
        ),),
    ),
    Resource(
        "chamizal", "México", "Ciudad Juárez · Chihuahua y El Paso · Texas", "Lugar",
        "El Chamizal y la línea fronteriza", "1967",
        "La comisión internacional registró la nueva demarcación en el Acta 228 del 19 de "
        "octubre. La transferencia surtió efecto el 28 de octubre, fecha de la declaración "
        "de ambos presidentes en Ciudad Juárez. El Chamizal volvió a la jurisdicción de México "
        "a las 00:01 de ese día.",
        "Declaración de El Chamizal y nota documental · The American Presidency Project, UCSB",
        "https://www.presidency.ucsb.edu/documents/text-the-chamizal-declaration-recognizing-the-transfer-lands-between-the-united-states-and",
        known="1967-10-28", issued="28 de octubre de 1967", status="Existente",
    ),
    Resource(
        "southwesterner", "Estados Unidos", "El Paso · Texas y Ciudad Juárez · Chihuahua", "Plano",
        "Guía de viaje entre El Paso y Juárez", "1967",
        "Un anuncio con mapa presenta al viajero el entorno del Texas Western College y del "
        "Sun Bowl. Las indicaciones comerciales son una referencia de época, sin garantía "
        "de tarifas ni tiempos de recorrido.",
        "The Southwesterner · 1 de abril de 1967, p. 2 · UNT, metapth1238375",
        "https://texashistory.unt.edu/ark:/67531/metapth1238375/m1/2/",
        issued="1 de abril de 1967", status="Publicidad de época", online=False,
    ),
    Resource(
        "aula-magna", "México", "Monterrey · Nuevo León", "Lugar",
        "Aula Magna de la Universidad de Nuevo León", "1967",
        "El 7 de julio, Pedro Garfias escuchó desde la primera fila una selección de sus "
        "poemas. El Departamento de Extensión Universitaria y amigos del poeta organizaron "
        "el homenaje, que reunió lectura, canto y guitarra.",
        "Archivo Histórico de la UANL · Memoria, abril de 2019, p. 11 · pie de fotografía",
        "https://memoria.uanl.mx/index.php/mu/article/download/399/398/400#page=11",
        issued="Testimonio gráfico publicado en 2019", status="Existente",
    ),
    Resource(
        "longhorn-cavern", "Estados Unidos", "Longhorn Cavern · condado de Burnet · Texas", "Mapa",
        "Longhorn Cavern Quadrangle", "1966–1967",
        "La hoja a escala 1:24 000 permite seguir los caminos entre el parque y el lago Inks. "
        "El levantamiento combina fotografías aéreas de 1966 y comprobaciones sobre el terreno "
        "en 1967. La carta no indica las condiciones de visita de la caverna.",
        "USGS · Universidad del Norte de Texas · metapth451071",
        "https://texashistory.unt.edu/ark%3A/67531/metapth451071/m2/1/high_res_d/TX_Longhorn%20Cavern_109327_1967_24000_geo.pdf#page=1",
        issued="Carta fechada en 1967",
    ),
    Resource(
        "teatro-republica", "México", "Monterrey · Nuevo León", "Arquitectura",
        "Teatro de la República", "1957–1958",
        "Bajo la Plaza de la República, en la calle 5 de Mayo entre Zaragoza y Zuazua, "
        "la sala de cámara reunió 207 asientos en torno al escenario. Se inauguró el "
        "2 de mayo de 1957. La reseña no acredita funciones ni apertura en 1967.",
        "Edmundo Derbez García · Memoria UANL, abril de 2012, p. 4",
        "https://memoria.uanl.mx/index.php/mu/article/download/145/145/144#page=2",
        rights="Sólo enlace. Derechos de la fotografía y el cartel sin verificar.",
        issued="Reseña de 2012",
    ),
    Resource(
        "houston-golfo", "Estados Unidos", "Houston · Texas", "Mapa",
        "Houston y la costa del Golfo", "1956",
        "La carta regional a escala 1:250 000 sitúa Houston respecto de Baytown y "
        "Galveston. Permite seguir las grandes vías de comunicación, sin precisar "
        "el trazado de las calles en 1967.",
        "U.S. Army Corps of Engineers · Universidad del Norte de Texas · metapth445014",
        "https://texashistory.unt.edu/ark:/67531/metapth445014/",
        issued="Impresión de 1963",
    ),
    Resource(
        "orleans-ball-room", "Estados Unidos", "Nueva Orleans · Luisiana", "Arquitectura",
        "Orleans Ball Room", "1963",
        "En el número 717 de Orleans Street, en el Vieux Carré, una comunidad religiosa "
        "utilizaba el antiguo salón como escuela. El informe recoge la polémica sobre "
        "su posible conversión en motel. Quedan sin confirmar el uso y el acceso en 1967.",
        "Woodrow W. Wilkins · HABS LA-1155, verano de 1963 · Biblioteca del Congreso, PDF p. 2",
        "https://tile.loc.gov/storage-services/master/pnp/habshaer/la/la0100/la0139/data/la0139data.pdf#page=2",
        rights="Informe federal HABS. Verificar por separado los derechos de terceros.",
    ),
    Resource(
        "arte-colonial", "Cuba", "Sancti Spíritus", "Lugar",
        "Museo de Arte Colonial", "1967",
        "La casa de la familia Reyes Castillo data de 1744. Su inauguración como museo "
        "tuvo lugar el 10 de octubre de 1967. No constan aquí los horarios de aquel año.",
        "Cuba Travel · Cultura, apartado Museo de Arte Colonial · Intervención, 2014, fig. 4, p. 71",
        "https://www.cuba.travel/destinos/trinidad/cultura",
        issued="Referencias retrospectivas",
    ),
    Resource(
        "historico-26-julio", "Cuba", "Santiago de Cuba", "Lugar",
        "Museo Histórico 26 de Julio", "1967",
        "Jorge Rolando García Perdigón fecha la creación del museo el 25 de julio de "
        "1967. Su cuadro menciona colecciones históricas y documentales, sin precisar "
        "la sede, las piezas expuestas ni el acceso del público en aquella fecha.",
        "Jorge Rolando García Perdigón · Intervención, núm. 9, 2014, fig. 4, p. 71",
        "https://www.scielo.org.mx/pdf/inter/v5n9/v5n9a8.pdf#page=7",
        issued="Estudio de 2014",
    ),
    Resource(
        "van-raub-elmendorf", "Estados Unidos", "San Antonio · Texas", "Mapa",
        "Van Raub y Elmendorf", "1967",
        "Dos hojas a escala 1:24 000 permiten comparar el entorno rural al noroeste "
        "y al sureste de San Antonio. Ambas incorporan una revisión fotográfica de "
        "1973. Los cambios de esa revisión no describen el terreno de 1967.",
        "USGS · Universidad del Norte de Texas · Van Raub, metapth451418 y Elmendorf, metapth446514",
        "https://texashistory.unt.edu/ark:/67531/metapth451418/",
        issued="Impresión de 1975 según el catálogo de UNT",
        supplements=(("Elmendorf · USGS", "https://texashistory.unt.edu/ark:/67531/metapth446514/"),),
    ),
    Resource(
        "copredal-acuerdo", "México", "Tlatelolco · Distrito Federal", "Discurso",
        "Alfonso García Robles ante la comisión preparatoria", "12 de febrero de 1967",
        "En la sesión 47, el presidente de la comisión recapitula la negociación y el debate "
        "sobre la entrada en vigor del tratado. Véanse las páginas 12 y 13.",
        "OPANAL · COPREDAL/S/Inf.52", tlatelolco.SPEECH_12,
        issued="12 de febrero de 1967",
    ),
    Resource(
        "copredal-actas", "México", "Tlatelolco · Distrito Federal", "Actas resumidas",
        "Del texto aprobado al Acta Final", "12 a 14 de febrero de 1967",
        "La sesión 47 recoge la aprobación del tratado. Las sesiones 48 y 49, del 13 y 14, "
        "tratan las dos lecturas del Acta Final. Las fechas de reunión preceden a la "
        "distribución de estos resúmenes.",
        "OPANAL · COPREDAL/AR/47, 48 y 49", tlatelolco.MINUTES_47,
        issued="28 de febrero de 1967",
        supplements=(("Sesión 48", tlatelolco.MINUTES_48), ("Sesión 49", tlatelolco.MINUTES_49)),
    ),
    Resource(
        "copredal-clausura", "México", "Tlatelolco · Distrito Federal", "Discurso y acta",
        "La clausura y la apertura a firma", "14 de febrero de 1967",
        "García Robles, al frente de la delegación mexicana, sitúa el acuerdo regional en "
        "el camino hacia el desarme. El acta de la sesión 50 identifica a los países "
        "llamados a firmar. La firma no equivale a la ratificación.",
        "OPANAL · COPREDAL/S/Inf.55 y COPREDAL/AR/50", tlatelolco.SPEECH_14,
        issued="Discurso del 14 de febrero. Acta distribuida el 28 de febrero de 1967",
        supplements=(("Sesión 50", tlatelolco.MINUTES_50),),
    ),
    Resource(
        "tratado-tlatelolco", "México", "Tlatelolco · Distrito Federal", "Tratado",
        "Tratado de Tlatelolco", "14 de febrero de 1967",
        "Texto original en español desde la página 282, con los dos protocolos adicionales. "
        "Los artículos 25, 26 y 28 distinguen firma, ratificación y entrada en vigor. "
        "Las notas del registro incluyen hechos posteriores a la ceremonia.",
        "Naciones Unidas · Colección de Tratados, vol. 634, núm. 9068", tlatelolco.TREATY,
        issued="Registrado por México el 26 de abril de 1968",
    ),
    Resource(
        "fondo-garcia-robles", "México", "Ciudad de México · archivo de la Cancillería", "Directorio",
        "Fondo Alfonso García Robles", "1930–1992",
        "Guía posterior para localizar el fondo. El intervalo corresponde a la documentación. "
        "La relación no identifica expedientes concretos de Tlatelolco ni acredita su acceso.",
        "Secretaría de Relaciones Exteriores · Archivos Particulares",
        "https://portales.sre.gob.mx/acervo/images/dir_archivos/Archivos_Parti.pdf",
        issued="Directorio sin fecha impresa",
    ),
)

PEOPLE = {
    "Vincent Massey": "https://www.gg.ca/en/governor-general/former-governors-general/vincent-massey",
    "Pedro Rodríguez": "https://es.wikipedia.org/wiki/Pedro_Rodr%C3%ADguez_de_la_Vega",
    "Erwin de Vries": "https://en.wikipedia.org/wiki/Erwin_de_Vries",
    "Juan Máximo Martínez": "https://en.wikipedia.org/wiki/Juan_M%C3%A1ximo_Mart%C3%ADnez",
    "Gustavo Díaz Ordaz": "https://es.wikipedia.org/wiki/Gustavo_D%C3%ADaz_Ordaz",
    "Enriqueta Basilio": "https://es.wikipedia.org/wiki/Enriqueta_Basilio",
    "John Love": "https://en.wikipedia.org/wiki/John_Love_%28racing_driver%29",
    "Giovanni Battista Montini": "https://www.vatican.va/content/paul-vi/en/biografia/documents/hf_p-vi_spe_20190722_biografia.html",
}
SITES = {
    "Estadio Universitario": "universitario",
    "Palacio de Bellas Artes": "bellas-artes",
    "El Chamizal": "chamizal",
}

# Only reviewed issue, headline and full name combinations. No keyword scanning.
CONTEXT = (
    ("01-02", "Pedro Rodríguez gana en Sudáfrica", ["Pedro Rodríguez","John Love"]),
    ("03-18", "Trece especialidades en el nuevo hospital de los petroleros", ["Gustavo Díaz Ordaz"]),
    ("03-21", "Díaz Ordaz preside en Guelatao el acto agrario de los Chimalapas", ["Gustavo Díaz Ordaz"]),
    ("03-28", "Bellas Artes lleva la obra de Erwin de Vries al vestíbulo", ["Erwin de Vries","Palacio de Bellas Artes"]),
    ("04-13", "Obras de Piero Aversa en el Palacio de Bellas Artes", ["Palacio de Bellas Artes"]),
    ("05-07", "Pedro Rodríguez suma dos puntos en Mónaco", ["Pedro Rodríguez"]),
    ("05-30", "Un gol por bando al abrirse el Estadio Universitario", ["Estadio Universitario"]),
    ("06-04", "Clark gana en Holanda y Pedro Rodríguez abandona tras 39 vueltas", ["Pedro Rodríguez"]),
    ("06-18", "Gurney se impone en Bélgica con más de un minuto de ventaja", ["Pedro Rodríguez"]),
    ("07-02", "Pedro Rodríguez suma un punto en el Gran Premio de Francia", ["Pedro Rodríguez"]),
    ("07-13", "Los universitarios empatan a dos con el Orizaba en su nuevo estadio", ["Estadio Universitario"]),
    ("07-15", "Pedro Rodríguez llega quinto en Silverstone", ["Pedro Rodríguez"]),
    ("07-29", "Martínez llega cuarto en los diez mil metros", ["Juan Máximo Martínez"]),
    ("08-02", "Bronce para Juan Máximo Martínez en los cinco mil", ["Juan Máximo Martínez"]),
    ("08-04", "Enriqueta Basilio, cuarta en su serie", ["Enriqueta Basilio"]),
    ("08-06", "Hulme gana en Alemania y Pedro Rodríguez ocupa el undécimo lugar", ["Pedro Rodríguez"]),
    ("09-26", "Setenta años de Giovanni Battista Montini", ["Giovanni Battista Montini"]),
    ("10-26", "Díaz Ordaz en la Casa Blanca", ["Gustavo Díaz Ordaz"]),
    ("10-28", "La frontera celebra el acuerdo", ["El Chamizal"]),
    ("12-01", "Díaz Ordaz destaca la paz social al cumplir tres años de gobierno", ["Gustavo Díaz Ordaz"]),
    ("12-30", "Pésame a Canadá", ["Vincent Massey"]),
)


def contextual_links():
    by_slug = {r.slug: r for r in RESOURCES}
    result = {}
    for day, title, names in CONTEXT:
        links = {}
        for name in names:
            if name in SITES:
                entry = by_slug[SITES[name]]
                if not entry.known or date.fromisoformat(entry.known) > date.fromisoformat("1967-" + day):
                    continue
                url = reverse("annual-day-atlas", args=day.split("-")) + "#" + entry.slug
            else:
                url = PEOPLE[name]
                parsed = urlsplit(url)
                if parsed.scheme != "https" or parsed.hostname not in {
                    "www.gg.ca", "www.vatican.va", "es.wikipedia.org", "en.wikipedia.org",
                } or parsed.username is not None:
                    continue
            links[name] = url
        result.setdefault(day, {})[title] = links
    return result
