# Atlas de 1967 · Revisión de enlaces

## Procedimiento antes de incorporar o sustituir una referencia

1. Abrir la tarjeta en escritorio y móvil con sesión anónima. Hacer GET por HTTPS y validar certificado, cada redirección y URL final. Detenerse ante HTTP, errores TLS o peticiones de excepción.
2. Leer el contenido. Descartar desafíos automáticos, accesos con contraseña, avisos de error y portadas genéricas aunque respondan 200. En aplicaciones con JavaScript esperar la ficha y contrastar el identificador con el catálogo. En PDF cotejar el plano, pie, página y año.
3. Buscar un destino institucional estable o una copia de archivo con procedencia y derechos verificables. Mantener institución, signatura y derechos. Cuando no haya un destino corroborado, conservar la cita con `online=False`. No incrustar ni redistribuir las obras.
4. Anotar el resultado, comprobar filtros y regreso a la edición y ejecutar `pytest tests/apps/annual/test_atlas.py`. Las pruebas locales no consultan sitios externos. Repetir la verificación manual al cambiar destinos.

## Inventario de la revisión

Los códigos HTTP son observaciones del entorno de prueba. No prueban una caída general. Chromium rechazó el certificado del proxy en la navegación externa directa, incluso para fichas válidas. Se hicieron consultas HTTPS independientes con validación TLS y cotejo de contenido mediante un segundo lector web. Los destinos Commons se verificaron por el lector web, con restricciones locales. No se certifica compatibilidad universal.

| Referencia original | Destino | Evidencia |
|---|---|---|
| `https://conl-mx.s3.amazonaws.com/documents/document_files/000/000/180/original/Ciudad_dispersa.pdf?1629499673=#page=16` | Se conserva | PDF de 92 páginas. Mapa 1.8 en p. 16. |
| `https://actas.uanl.mx/index.php/revista/article/view/83` | Se conserva | Ficha de Actas, UANL. Plano panorámico con selección comercial. |
| `https://documents1.worldbank.org/curated/en/126171468282926535/pdf/multi0page.pdf#page=38` | Se conserva | 403 en la salida local. Segundo lector HTTPS abrió el informe de 38 páginas del Banco Mundial. |
| `https://digitalcollections.library.tamu.edu/node/5587` | Consulta en archivo | La ficha indexada acredita el plano de Francisco Rojo García de 1963, identificador local 1198264 y signatura G4924.H3 1963 .T8. El acceso directo devolvió 403 y el segundo lector no pudo volver a abrirla. |
| `https://www.loc.gov/item/2002627935/` | `https://commons.wikimedia.org/wiki/File:Cuba._LOC_2002627935.jpg` | 403 local. Commons identifica el mismo número de control y el origen federal del mapa. |
| `https://texashistory.unt.edu/ark:/67531/metapth455015/` | Se conserva | Ficha UNT de Laredo East. |
| `https://texashistory.unt.edu/ark:/67531/metapth113808/` | Se conserva | Ficha UNT del Texas Almanac, 1966–1967. |
| `https://store.usgs.gov/product/867153` | Consulta en archivo | 403 local. El catálogo indexa 867153, sin acceso directo comprobado. |
| `https://www.loc.gov/item/la0024/` | `https://commons.wikimedia.org/wiki/Category:Le_Pretre_Mansion,_New_Orleans` | 403 local. Galería Commons del inmueble con fotografías HABS de 716 Dauphine. No atribuir a HABS todas las fotos. |
| `https://www.loc.gov/item/sanborn01309_018/` | `https://commons.wikimedia.org/wiki/Category:Sanborn_Fire_Insurance_Map_from_Miami,_Dade_County,_Florida,_Volume_1,_1950` | 403 local. Volumen 1 de 1950 en Commons, 97 archivos. |
| `https://digitalcollections.library.miami.edu/digital/collection/arc5000/id/46/` | Consulta en archivo | 503 local. Identificación indirecta del plano en el catálogo arc5000/46. Derechos del creador. |
| `https://biblioteca.tec.mx/cervantina/fototeca` | `https://tec.mx/es/patrimonio-cultural` | 404 local. Patrimonio Cultural del Tec identifica el archivo de Mario Pani en su Fototeca. |
| `https://collections.lib.uwm.edu/digital/collection/agdm/id/32855/` | Se conserva | El HTML sin JS es sólo la aplicación CONTENTdm. Ficha 32855 corroborada con metadatos del documento y manifiesto IIIF de UWM. |
| `https://www.analesiie.unam.mx/pdf/96_77-107.pdf#page=11` | Se conserva | PDF de 31 páginas. Figura 5 en p. 11. |
| `https://vidauniversitaria.uanl.mx/campus-uanl/estadio-universitario-testigo-de-las-maximas-hazanas-felinas/` | `https://www.uanl.mx/noticias/estadio-universitario-50-anos-de-grandes-historias-2/` | 503 local. La crónica de la UANL documenta la inauguración de 1967. |
| `https://inba.gob.mx/prensa/22803/efiartes2023` | `https://sic.cultura.gob.mx/ficha.php?table=teatro&table_id=396` | 403 local. SIC Teatro 396 acredita 29/09/1934. |
| `https://www.inah.gob.mx/foto-del-dia/barroco-en-las-alturas-el-obispado-de-monterrey` | `https://sic.cultura.gob.mx/ficha.php?table=museo&table_id=612` | 403 local. SIC Museo 612 acredita 20/09/1956. |
| `https://inah.gob.mx/foto-del-dia/museo-nacional-de-antropologia-icono-de-la-cultura-en-mexico` | `https://sic.cultura.gob.mx/ficha.php?table=museo&table_id=807` | 403 local. SIC Museo 807 acredita 17/09/1964. |

## Segunda selección · Estados Unidos y Cuba

Se conservan las 18 referencias anteriores. Las seis incorporaciones son de consulta independiente. No generan enlaces desde noticias. Las fechas de apertura no garantizan visitas, tarifas ni horarios en un día determinado. Sólo se cita el material, sin reproducir imágenes ni transcribir datos personales.

| Referencia | Comprobación y decisión |
| --- | --- |
| Baytown | Ficha de UNT, metapth1582422, 1967, incluye Highlands. |
| Casa Natal | Cuba Travel, entrada del museo en la guía de La Habana. Se usa la fecha de fundación y se excluyen horarios y dirección actuales. |
| Palacio de Bellas Artes | IRD 7423, página digital 3. Carta de 1956 sobre la apertura de 1955. |
| Comandancia, Cabildo y Vizcaya | El texto institucional consultado por lector secundario acredita los hitos. Los GET directos devolvieron 403 en la red de prueba. Se conserva la referencia de archivo sin enlace activo. |

El Obispado y el Museo Nacional de Antropología ya tienen ficha. Se reserva el número de julio de Interfolia hasta ubicar un documento geográfico concreto.

## Tercera selección · México, Texas, Florida y Cuba

Se cotejaron los títulos con las 24 fichas publicadas y se revisaron las respuestas HTTPS completas. Las siete fichas son independientes de las noticias. No se incorporan facsímiles, datos personales, tarifas ni horarios actuales.

| Ficha | Evidencia y límite |
| --- | --- |
| Torre de Rectoría | La cronología de la UANL sitúa la inauguración el 8 de septiembre de 1961. La página de Memoria Universitaria 107 devolvió un error con estado 200 y se descartó como destino. |
| Anuario | La ficha 12617 fecha la edición el 1 de junio de 1968. Uso retrospectivo del curso 1967–68. No se presupone acceso al volumen íntegro. |
| Roma | El texto del informe HABS TEX-3129, páginas digitales 2 y 6, se consultó por lector secundario. El PDF directo devolvió 403. Cita sin enlace. Se fecha el informe de 1962 y se omite el año de construcción. |
| Bigfoot | UNT distingue la fecha de la hoja de la de impresión. Se toman escala, proyección y datum de la ficha. |
| Overtown | El pie de la página digital 3 identifica el plano de 1967. No se trasladan proyectos del informe posterior. |
| Felipe Poey | Savia 82, página digital 1. El relato de 2019 sitúa la apertura en el Capitolio en 1964. Los dioramas y el planetario se mencionan para una etapa, sin atribuirles función diaria. |
| Artes Decorativas | La guía de 2020, página digital 37, da el 24 de julio de 1964. Se omiten cifras de acervo y condiciones de visita modernas. |

Se validaron seis destinos directos con HTTPS y sin redirecciones en la red de prueba. La disponibilidad puede variar según la red de consulta.

## Lote IV · Siete fichas y nueve destinos documentales

Las 31 fichas anteriores se conservan. De las 38 resultantes, 29 llevan enlaces y nueve se consultan en archivo. Hay 31 enlaces activos, contando la segunda hoja de Brownsville y la corroboración de Finca Vigía. Sin incorporar planos, fotos ni facsímiles. Ninguna alta enlaza desde una crónica.

Se leyó el contenido de los nueve destinos por GET con TLS verificado (200). En un segundo cotejo de los libros de Nuevo León hubo un 406 y el cliente de navegador no resolvió sus dominios. Ambos se conservan sin enlace activo. El acceso puede variar según la red.

| Ficha | Evidencia y límites |
|---|---|
| Fraccionamientos | Geografía de Nuevo León, mapa 3, p. 151, PDF 153. Aprobaciones de 1961 a 1966 reconstruidas a partir del Plan Director de 1967. La leyenda fecha en 2020 la mancha urbana. |
| Ferrocarril | Índice de Reportajes de Alvarado, PDF 9–10, capítulo de 16 mm, entrada 78. El 27 de junio de 1997 fecha la introducción. No hay estación identificada ni película consultada. |
| Mercado Juárez | Vizcaya, PDF 121, p. 103. Inauguración de 1909. Datos editoriales en PDF 6. Sin inferir el estado del inmueble en 1967. |
| Brownsville | Fichas de UNT, campos Date on Map e Imprint Year. Oeste 1956/1959, este 1955/1961. Sin verificar pasos fronterizos ni reproducir hojas. |
| Biblioteca Nacional | Revista de la Biblioteca Nacional José Martí, fascículo nominal de octubre a diciembre de 1957. El edificio se describe en PDF 7. El encabezado y la nota del discurso inaugural en PDF 15 acreditan el 21 de febrero de 1958. Sin fecha precisa de impresión. |
| Metro | Boletín M68 núm. 73 de 2022. Ceremonia del 19 de junio de 1967. La inauguración de 1969 y sus fotografías quedan fuera de la ficha histórica. |
| Finca Vigía | Cuba Travel, PDF 57, fecha la conversión en museo. Patrick Steel, 2005, corrobora el uso museístico sin precisar el día. Sin trasladar restauraciones, horarios ni condiciones actuales. |

## Lote V

Las ocho consultas HTTPS devolvieron 200 sin redirecciones. Sólo se enlazan cuatro fichas con material gráfico y el suplemento de Galveston. Las tres citas de archivo conservan su localizador en el registro. No se reproduce cartografía.

| Referencia | Alcance comprobado |
|---|---|
| IIS/5966 | Metadatos del catálogo de Jáuregui O., 1968. Sin consulta del PDF ni acreditación de los mapas individuales. |
| Monterrey | DOF, 24 septiembre 1970, p. 17, considerando tercero. Autorización del 7 junio 1967. No identifica la estación sin localizar del índice UANL. |
| Carso | Cartela de la Academia de Ciencias de Cuba, PDF 1, 1968. |
| ICGC | Revista BNJM, enero–abril 1970, PDF 64, Fuentes cartográficas, entrada 2. Verificación visual de sigla y números. Sin hojas individuales. |
| San Antonio East | UNT, Date on Map 1967, Imprint Year 1969. |
| San Luis Pass | UNT, notas de la hoja sobre fotografías y comprobación en tierra, 1942 y 1943. Edición de 1955. |
| Galveston | UNT, informe de 1971. PDF 37, impresa 25, cuadro 1 y puente. Láminas en PDF 93 y 95, sin trasladar propuestas al año 1967. |

## Lote VI

Cinco fichas y un suplemento. Se preservan los 45 registros previos. El único vínculo nuevo desde el periódico se limita a la mención de El Chamizal del 28 de octubre. La conmemoración ya figuraba en esa edición.

| Recurso | Cotejo y límites |
|---|---|
| El Paso | El [índice de UT Austin](https://maps.lib.utexas.edu/maps/topo/texas/e.html) indica 1967 y dominio público. El JPEG directo por HTTPS abrió con 3642 × 4500 píxeles. Cartela de 1955 y revisión en morado con fotografías de 1967 sin verificación en tierra. No usar para deslindar. The Prospector, UNT, 8 de diciembre de 1967, es una ficha de un ejemplar incompleto. |
| El Chamizal | Declaración presidencial y nota de la Casa Blanca en UCSB, texto y fecha comprobados. El Acta 228 del 19 de octubre se conoce aquí por esa nota. El PDF de la comisión (Min228.pdf) devolvió 403 y la reseña de CILA, 503. Sin enlace público a estos dos recursos ni al plano anexo. El cambio de jurisdicción del 28 no acredita la apertura del canal. |
| The Southwesterner | Referencia de archivo de la investigación previa, 1 de abril, p. 2. El GET redirigió a un desafío automático. No se cotejó directamente el anuncio en esta pasada. Sin enlace activo. |
| Aula Magna | Memoria, abril de 2019, PDF 11. El pie documenta el homenaje a Garfias de julio de 1967. Sin dirección ni horarios añadidos. La noticia de agosto sobre el entierro trata de otro lugar. |
| Longhorn Cavern | Cartela del PDF de UNT, fotos de 1966, campo de 1967, escala 1:24 000. Sólo enlace, sin reproducir el mapa. |

Los cinco destinos activos respondieron por HTTPS con 200 y contenido concordante en la comprobación documental. La disponibilidad puede variar según la red.

## Lote VII

Se conservan las 50 fichas y los 21 contextos previos. Seis fichas nuevas elevan el
total a 56, con 43 enlaces principales, cinco suplementos y 13 consultas en archivo.
Los siete destinos añadidos respondieron a GET por HTTPS con certificado válido,
estado 200 y contenido concordante, sin redirecciones. Se enlazan las fichas ARK
de UNT para los mapas. También se comprobaron las tres cartelas en sus PDF.
El acceso puede variar según la red. Sólo se incluyen enlaces, sin reproducir imágenes.

| Recurso | Cotejo y límites |
|---|---|
| Teatro de la República | Memoria UANL, abril de 2012, p. 4 (PDF 2). Inauguración y aforo original. El relato de 1957–1958 no acredita actividad en 1967. |
| Houston | UNT metapth445014. Carta regional del Cuerpo de Ingenieros fechada en 1956, impresión de 1963. |
| Orleans Ball Room | HABS LA-1155, PDF 2. El informe de Wilkins sitúa la escuela en 1963 y describe una conversión en discusión. Se desconoce su desenlace en 1967. |
| Museo de Arte Colonial | Cuba Travel, apartado del museo en Cultura. El 10 de octubre de 1967 coincide con la figura 4 de Intervención enlazada en la ficha de Santiago de Cuba. |
| Museo Histórico 26 de Julio | Intervención, 2014, p. 71 (PDF 7), figura 4 cotejada directamente. La fecha de creación es el 25 de julio de 1967. No se deducen condiciones de visita. |
| Van Raub y Elmendorf | UNT metapth451418 y metapth446514. Ambas cartelas dicen «Photorevised 1973» bajo la fecha de 1967. El año de impresión 1975 procede de las dos fichas de UNT. |
