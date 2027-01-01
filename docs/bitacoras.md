# Bitácoras de El Correo del Mundo

La cronología es retrospectiva, distinta del calendario de edición de 1967.
Sus páginas son `/1967/bitacoras` y `/1967/bitacoras/<slug>`.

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

El Workbench permite al propietario inspeccionar bitácoras, entradas,
fuentes y relaciones, sin CRUD genérico ni modificaciones en línea.
La creación inicial se realiza mediante el catálogo versionado y el
comando `seed_bitacoras`; una interfaz editorial de escritura deberá
usar un servicio gobernado explícito, no el administrador genérico.
Una entrada sin fuente válida o con fechas incoherentes no se guarda.
La vista pública requiere que entrada y bitácora estén publicadas.

## Primer catálogo

La semilla inicial incluye Alfonso García Robles y Pablo VI. Los
documentos institucionales permiten verificar cada entrada: semblanzas de
El Colegio Nacional, Gaceta UNAM, Instituto Nobel Noruego, actas de la ONU
y archivos ya utilizados de COPREDAL; perfil y documentos de la Santa Sede,
más declaraciones presidenciales del archivo UCSB. Los textos de la
cronología son propios y breves. Se distingue la fecha real del documento
de la fecha de edición de una noticia, por ejemplo Populorum progressio
(26 de marzo de 1967; edición del 28). Las dos noticias de Tlatelolco se
enlazan a sus revisiones históricas número 2; la canonización de Pablo VI
se identifica como contexto posterior, nunca como nota de 1967.

La fecha del fallecimiento de García Robles se toma de El Colegio Nacional
y Gaceta UNAM (2 de septiembre de 1991); el artículo del INEHRM consultado
difiere, por lo que no se usa para esa fecha.

La migración 0006 crea solo tablas y restricciones. El comando `seed`
llama a `seed_annual` y luego a `seed_bitacoras` en el sitio público;
la segunda semilla añade bitácoras, fuentes y relaciones exactas por identidad
de semilla, número de revisión y título. Es idempotente y nunca reescribe
correcciones manuales. Una relación no comprobada se omite y se contabiliza.
La semilla de noticias permanece independiente y no modifica las bitácoras. La semilla biográfica no modifica las noticias ni la API editorial. No despliega la
aplicación ni habilita el MCP.

Pruebas: `pytest tests/apps/annual/test_bitacoras.py` y
`pytest tests/apps/annual/test_seed.py`.
