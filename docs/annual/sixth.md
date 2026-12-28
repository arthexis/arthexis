# Sexto lote · 36 fechas

Se parte de #892, revisión 773601f402d775ccc75d87117d12ac611cc3d267.
Se eligieron 36 de las 155 fechas con una sola noticia y sin ficha cultural
diaria en la simulación. Se compararon los temas con el titular y el texto
de cada edición. Por ejemplo, el comienzo de las obras del Metro del 19
de junio ya estaba cubierto y no se incorporó una segunda vez.

## Trece piezas con fecha documental

seed_press incorpora trece borradores en _periodicals.py. La fecha de la
edición corresponde a la fuente. La fecha del acontecimiento queda vacía
si la fuente no la precisa. Se puede cotejar la ficha de cada pieza por el
identificador de archivo, la fecha, la publicación y la firma conservada.

| Fecha | Archivo | Pieza o asunto | Atribución |
|---|---|---|---|
| 03 feb | RHTM 8516 | La mandrágora en Coyoacán | Armando de Maria y Campos |
| 27 mar | RHTM 8535 | García Lorca en la prensa | Armando de Maria y Campos |
| 14 abr | American Presidency Project | Declaración de Punta del Este | Lyndon B. Johnson |
| 24 may | RHTM 6376 | Proceso Oppenheimer | Rafael Solana |
| 07 jun | RHTM 6377 | Picnic | Rafael Solana |
| 09 jun | RHTM 8553 | Pirandello | Armando de Maria y Campos |
| 13 jul | UNT 1060131, hoja 1 | Proyecto de parque | Pie de foto sin firma identificada |
| 10 ago | RHTM 8580 | El vodevil | Armando de Maria y Campos |
| 30 ago | RHTM 8590 | Teatro rumano | Armando de Maria y Campos |
| 27 sep | UNT 1647720, hoja 1 | Crecida del río Bravo | UPI |
| 04 oct | UNT 521385, hoja 3 | Semifinalistas de becas | Sin firma identificada |
| 09 dic | RHTM 8644 | Teatro checoslovaco | Armando de Maria y Campos |
| 21 dic | UNT 82230, hoja 1 | Concurso de Navidad | Sin firma identificada |

Para las seis columnas de El Heraldo de México y las dos de Siempre! se
consultaron las transcripciones indexadas de la Reseña Histórica del Teatro
en México. La apertura directa de algunas fichas encontró una pantalla de
verificación o error de acceso. Se mantienen los identificadores para el
cotejo. Se conserva la grafía de firma del repositorio. Para Armando de
Maria y Campos no se verificó una entrada biográfica inequívoca. La opinión
se atribuye al columnista y la síntesis es propia. No se toma una reseña
por el estreno de una obra. Se excluyó una ficha del 8 de enero cuyo
contenido no se pudo comprobar suficientemente.

Los cuatro casos de Texas proceden del texto OCR de The Portal to Texas
History. Verificar columnas y firmas en imagen antes de aprobar. La mención
de un lunes en Bartlett no se traduce automáticamente a una fecha exacta.
La intención de crear un mercado común se presenta como propuesta.

## Veintitrés reconstrucciones por fecha del hecho

seed_newsroom incorpora sixth.json desde el repositorio. Cada ficha enlaza
sus fuentes. Son reconstrucciones con registros posteriores. No se atribuye
una fecha de publicación de 1967 a estas fuentes ni se asume que la prensa
local informó el mismo día. En particular:

- El Sistema de Información Cultural documenta las aperturas de Campeche,
  Hermosillo y Cajeme. La ficha de Raúl de Anda identifica la sala y el
  estreno de Sí quiero. La UNAM documenta el clásico contra el Poli Guinda
  y la aprobación del reglamento de mérito.
- Para los encuentros de Copa y Liga se cotejaron fechas y marcadores
  en los registros de RSSSF y del Toluca según la ficha. Se omiten los
  goleadores del partido del 19 de febrero ante versiones discordantes.
- Las pruebas de automovilismo se contrastaron con los resultados de
  Fórmula 1. Los hechos espaciales se apoyan en los registros de NASA.
  Para el desfile del 23 de noviembre sólo se usó la descripción fechada
  de una fotografía de NBC. No se incorpora la imagen.

## Control

Con los dos comandos en una base aislada, ejecutar annual_coverage antes de
aprobar. La base se mantiene en 463. La prueba transaccional de lectura
conjunta simula 625 noticias distintas, 141 días con una y 119 de ellos
sin ficha cultural diaria. Se excluyen las secciones auxiliares del total.

Las 18 coincidencias OCR de facsimiles-3-4.csv siguen siendo coincidencias
de texto. Este lote no certifica inspección visual, no autoriza publicación
y no cambia estados de revisión anteriores.
