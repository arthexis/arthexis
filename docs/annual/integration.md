# Revisión conjunta de 1967

Propuesta única sobre edadc203. Mantener los once borradores como referencias.
Evitar aplicar las ramas por separado tras integrar esta propuesta.

## Orden de revisión y procedencia

- #878 40dfe833a1a9082477096017092bc566a69c8613
- #879 fe062762e4a18f275ad72fcfb67cd83231534bae
- #880 20c9a20d331a8300c6c1ed5d6c29d37b47a16284
- #881 6d6bb2bad7f27b8a62e066c1d70e4981ffd11c2c
- #882 d9edb269ccad8f8827c7ee6a70bd5934e266fd8c
- #883 7aec9b337b042b49a1b70eb082301a884bdd660d
- #884 85b7722c9f5084ae23649c88fde7ae5aa7bbea11
- #885 0cdbf5aa194e3224ab9a261fe4abe3a6fdc5779c
- #886 4c075a00372f81292f9bf3c00b189a1539b86e54
- #887 841e3fc1832e44a923682a41b4d97ee118b9d2d3
- #888 d2dd85428f8de6024f32962621a82d6326b46d76

1. Revisar modelos y permisos de #880 y #883–886. Se preservan los nombres y dependencias de las migraciones. La unión vacía 0004_integrated reúne las cinco hojas independientes. Probar sobre una copia respaldada con migrate annual 0004_integrated y makemigrations annual --check. El retroceso a 0001_initial elimina tablas y UUID nuevos, por lo que sólo se ensaya en memoria. Para conservar datos restaurar la copia previa.
2. Verificar #879 y #881 en el lector común. La selección de día actualiza todas las secciones. La consulta privada requiere dueño y época vigentes. La línea temporal no selecciona campaña. No se define un parámetro drift.
3. En una base aislada, ejecutar seed_annual y annual_coverage --threshold 2. Para revisión opcional desde el repositorio ejecutar seed_newsroom (#878, #882 y tercer lote), seed_press, seed_notices, seed_games, seed_products y seed_supplements. Estos seis comandos sólo preparan borradores. Verificar individualmente citas, fechas y permisos antes de aprobar. Los importadores no reemplazan revisiones anteriores.
4. Contrastar #887 con la simulación transaccional de tests/apps/annual/test_combined.py. Repetir scripts/check_annual_switch.py con Chromium y ejecutar las pruebas de apps/annual, test_annual_tools y tests/arthexis/test_annual*.py. Nunca cargar datos de prueba como contenido de campaña.

## Tercer lote y alcance

Se incorporan 15 síntesis de política y administración mexicanas en third.json. Cada fecha tenía una noticia y carecía de ficha cultural diaria. Se cotejó el título de cada disposición en el índice del Diario Oficial enlazado al final de la ficha. Los enlaces a imagen son localizadores del índice, no constancia de cotejo íntegro del facsímil. Fecha de publicación, sin inferir vigencia, inauguración ni cumplimiento. El 19 de enero agrupa dos disposiciones en una nota. En el primer lote se retiene fuera del importador el 22 de abril por falta de imagen. En el segundo, Helga se limita a país y fecha por discrepancia entre fuentes sobre la ciudad.

Simulación de lectura con 74 notas de las tres colas y ocho de prensa. Las dos semblanzas, los avisos, reseñas, anuncios, fichas culturales, partes repetidos y secciones auxiliares se cuentan aparte. La cifra de 545 corresponde a textos distintos por fecha, título y cuerpo, pendiente de cotejo editorial semántico. La base sigue en 463. Sin resultados de lotería acreditados.

Adiciones auxiliares de esta revisión: ocho formularios de misa, dos efemérides del INEHRM, Lincoln y Darwin el 12 de febrero, dos estrenos mexicanos según el Diccionario de Directores del Cine Mexicano, las damas según The Strong y dos avisos de Forney del 22 de enero (hoja 4, neumáticos y alhajas). No se reproducen datos de contacto ni anuncios originales.

## Cuarto lote sobre #889

La simulación anterior es la base de comparación. seed_newsroom añade
15 borradores de fourth.json en 15 fechas distintas con una noticia y
sin ficha cultural diaria. El índice del Diario Oficial acredita doce
publicaciones. En cada ficha se enlazan el localizador de imagen y el
índice consultado. Revisar los facsímiles antes de publicar. Los permisos
solicitados no se dan por concedidos. Las otras tres fechas corresponden
a los hechos reconstruidos con fuentes retrospectivas de CBS (entrada
Jim Thompson), NASA (Surveyor 3, lanzamiento) y la Oficina del Historiador
de EE. UU. (entrada Somoza Debayle, Anastasio).

Con todos los borradores simulados hay 560 noticias, 206 fechas con una
sola y 184 de ellas sin ficha cultural diaria. Quedan separados los tres
avisos de Texas (Carthage, 29 de junio, hoja 12, y Humble, 13 de julio,
hoja 5) y las tres reseñas de juegos adicionales. Sin aprobación simulada
el corpus histórico sigue en 463 noticias.
