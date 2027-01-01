# Bitácoras de Terminal · El Correo del Mundo

La cronología es retrospectiva, distinta del calendario de edición de 1967.
Sus páginas son `/1967/bitacoras` y `/1967/bitacoras/<slug>`. El enlace público «Bitácoras de Terminal» aparece inmediatamente después de «Atlas del Anillo Dorado» en el pie del periódico y abre el índice de personajes publicados.

## Modelos y edición

- **Bitacora**: identidad estable por slug, personaje, descripción y publicación.
- **BitacoraEntry**: fecha inicial/final, precisión (día, mes, año o
  intervalo), título, resumen propio, lugar opcional, fuente HTTPS, nota
  de evidencia, estado publicado y marca de contexto cuando el hecho
  está relacionado con la persona pero no constituye una acción suya.
  Los límites de mes y año sirven para ordenar, no afirman la fecha exacta.
- **BitacoraArticle**: relación a una revisión histórica revisada. El
  artículo no se copia. El enlace público se presenta únicamente si la
  revisión sigue siendo la publicada de ese artículo y el calendario
  canónico contiene los 365 días. Las variantes privadas y las
  revisiones retiradas no se proyectan.

El Workbench mantiene sus modelos de evidencia de solo lectura. El
propietario autenticado puede usar **Bitácoras de 1967** en el índice de
administración, o `/workbench/bitacoras/`, para crear y modificar
cronologías y entradas, consultar revisiones históricas por fecha y
relacionarlas por identificador. La sesión de piloto de navegador no
se amplía. El servicio requiere una nota de revisión y una decisión
explícita de visibilidad; una entrada no publicada es un borrador.
Editar una entrada ya publicada cambia su contenido público cuando se
confirma el formulario (no existe una publicación programada).
No se elimina una entrada: puede retirarse de la vista pública.
El identificador no cambia una vez creado.

El servicio compartido valida límites, fechas, fuente HTTPS sin
credenciales y hasta 16 revisiones históricas actualmente publicadas.
No descarga fuentes. La persona que confirma es responsable de cotejarlas.
El formulario incluye CSRF, UUID y un digest de lectura. Una edición
concurrente requiere volver a abrirlo. La migración 0007 agrega recibos
inmutables con antes/después, revisión, identidad y época; una escritura
y su recibo se confirman juntos. Un reintento exacto devuelve el recibo
original; una reutilización del UUID con otro contenido se rechaza.
La vista pública requiere que entrada y bitácora estén publicadas.

### MCP federado

El perfil histórico de Arthexis incorpora dos herramientas, con el mismo
vínculo de operador y alcance de GWay que las noticias:
`arthexis__arthexis_drive_annual_bitacora_read` (read) y
`arthexis__arthexis_drive_annual_bitacora_edit` (execute).
Destino: ABB, `node=ocpp-abb-1`. Las herramientas se registran con el
despliegue del proveedor Drive existente; las escrituras mantienen el alcance
execute, el vínculo vigente del operador y los recibos.

Lectura: `{"bitacora":"pablo-vi","entry":"populorum"}` retorna
`copy`, `expected` y el objetivo. Una entrada vacía representa
la cabecera de la cronología; si no existe el objetivo, se devuelve
`copy:null, expected:""`. Para crear o editar, envía esos campos de
objetivo, el digest exacto (vacío para alta), un UUID nuevo, la copia
completa y una nota `review`. La cabecera requiere `title, summary,
published`; el evento agrega `start, end, precision, place, source,
evidence, context, revisions` (IDs de revisiones).
`published` es obligatorio: no se publica implícitamente. Relee el
objetivo antes de editar; una relación obsoleta debe volver a revisarse
o retirarse. No se modifican noticias, fuentes existentes ni campañas.
El resultado contiene el recibo y el nuevo digest.


## Primer catálogo

La semilla inicial incluye Alfonso García Robles, Pablo VI, Alípio Cristiano de Freitas, Atenágoras I, Alva Myrdal, U Thant, Carl Sagan y Frank Drake. Los
documentos institucionales permiten verificar cada entrada: semblanzas de
El Colegio Nacional, Gaceta UNAM, Instituto Nobel Noruego, actas de la ONU
y archivos ya utilizados de COPREDAL; perfil y documentos de la Santa Sede,
más declaraciones presidenciales del archivo UCSB. Los textos de la
cronología son propios y breves. Se distingue la fecha real del documento
de la fecha de edición de una noticia, por ejemplo Populorum progressio
(26 de marzo de 1967; edición del 28). Las dos noticias de Tlatelolco se
enlazan a sus revisiones históricas número 2; la canonización de Pablo VI
se identifica como contexto posterior, nunca como nota de 1967.

La cronología de Alípio distingue el mes del ingreso al asilo (abril de
1964) de los hechos fechados del 16 y 17 de abril. La investigación
de Daniela Morales Muñoz, El Colegio de Michoacán (2016), remite a
*O Jornal* y al correo aéreo de García Robles a Relaciones del 17 de
abril (AHGE–SRE, exp. 2904–8 I). Se agrega ese informe también a
García Robles, sin inferir una conversación privada. La sucesión de
Costa e Silva en 1967 se enlaza a la noticia correspondiente como
contexto, no como actuación o presencia documentada de Alípio.
La fecha de muerte del 13 de junio de 2017 se apoya en la ficha de RTP
y el voto municipal de Lisboa; el aviso sindical tiene metadatos
de fecha inconsistentes y no se utiliza para fechar el fallecimiento.
No se reproducen fotografías, grabaciones ni texto de las fuentes.

La bitácora de Atenágoras I combina fuentes oficiales del Patriarcado
Ecuménico de Constantinopla, la Archidiócesis Ortodoxa Griega de América
y la Santa Sede. Los encuentros del 5 y 6 de enero de 1964 se registran
por separado, incluido el obsequio del encolpion del segundo día.
La declaración de 1965 no equivale a restablecer la plena comunión.
Los encuentros compartidos figuran también en la bitácora de Pablo VI.
La noticia del 25 de julio de 1967 se vincula desde ambas cronologías;
no se inventan vínculos para las reuniones de octubre, sin noticia
directa en el corpus actual.

La bitácora de Alva Myrdal se basa en la semblanza de Maria Sjöberg
(SKBL), el archivo oficial de SIPRI y las actas de Naciones Unidas.
Se registra el respaldo de la delegada sueca a las propuestas mexicanas
del 25 de marzo de 1969 (ENDC/PV.397, p. 29, párrs. 108–109) en ambas
cronologías. La reanudación de las sesiones de febrero y la resolución
de diciembre de 1967 se marcan como contexto para Myrdal, sin atribuirle
una presencia no acreditada. La presentación de Tlatelolco por García
Robles en Ginebra el 21 de febrero cuenta con su propia acta.

La bitácora de U Thant utiliza perfiles, actas y comunicados de Naciones
Unidas, el archivo de su secretaría y discursos de la Santa Sede. La
visita de Pablo VI del 4 de octubre de 1965 y la recepción con presentes
a la ONU, la correspondencia publicada el día 5 y la visita de 1969
constan también en la cronología de Pablo VI. Se enlazan seis noticias
de 1967 sobre actuaciones del secretario general o su contexto
institucional; la prórroga de Chipre es una decisión del Consejo.

Las bitácoras de Carl Sagan y Frank Drake documentan la reunión de
Green Bank del 1–2 de noviembre de 1961 (archivo NRAO), el artículo
conjunto con Linda Salzman Sagan del 25 de febrero de 1972, Pioneer
10, el mensaje de Arecibo de 1974 y las dos Voyager de 1977. Los
registros de 1967 incluyen la propuesta de formación biológica del
programa Apolo, el artículo de Sagan sobre Venus y el trabajo de
Simon y Drake sobre fuentes de radio. Las tres relaciones con el
periódico corresponden a contexto científico o profesional, sin
inventar presencia o colaboración en 1967.

La fecha del fallecimiento de García Robles se toma de El Colegio Nacional
y Gaceta UNAM (2 de septiembre de 1991); el artículo del INEHRM consultado
difiere, por lo que no se usa para esa fecha.

La migración 0006 crea solo tablas y restricciones. El comando `seed`
llama a `seed_annual` y luego a `seed_bitacoras` en el sitio público;
la segunda semilla añade bitácoras, fuentes y relaciones exactas por identidad
de semilla, número de revisión y título. Es idempotente y nunca reescribe
correcciones manuales. Las entradas con recibos editoriales se omiten por completo para no reintroducir enlaces retirados. Una relación no comprobada se omite y se contabiliza.
La semilla de noticias permanece independiente y no modifica las bitácoras. La semilla biográfica no modifica las noticias ni la API editorial. No despliega la
aplicación ni ejecuta operaciones MCP.

Pruebas: `pytest tests/apps/annual/test_bitacoras.py tests/apps/annual/test_bitacora_editor.py tests/apps/integrations/test_historical_provider.py tests/arthexis/test_admin_site.py`.
