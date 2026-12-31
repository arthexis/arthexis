# Drift · procedencia privada

La migración annual 0002 añade cuatro tablas vacías. El cero designa las noticias
históricas sin campaña ni revisión de origen. No se crea una fila para el cero.
Los números del 1 al 98472 son identificadores únicos y estables. No son permisos
ni umbrales.

Drift conserva por separado la descripción del operador narrativo, el hecho raíz,
la premisa y las consecuencias. Sólo owner y epoch identifican la custodia de la
información, como en Campaign. La fecha y la precisión quedan ambas nulas si se
desconocen. Para mes o año se guarda el primer día del intervalo y sólo se debe
mostrar la precisión indicada. No se infiere la fecha de la primera noticia.

DriftCampaign permite varias campañas por línea y una sola línea por campaña.
Las campañas existentes siguen sin asignación. El vínculo exige igual titular
y época de autorización. No concede acceso a jugadas de otra campaña.

DriftHistoricalReference cita una noticia histórica revisada, con motivo y versión
opcional. Una versión fijada sigue siendo válida después de una corrección.
DriftDerivedEvent clasifica una noticia de la campaña vinculada como antecedente,
detonante o consecuencia. Puede estar en borrador. Su vínculo nunca la aprueba.
Las alternativas conservan la revisión histórica de la misma edición mediante
Article.original. Las ficciones independientes carecen de esa relación.

## Límites de acceso y recuperación

No hay registro administrativo, permisos de modelo predeterminados, endpoints
ni campos extra en la salida editorial. Los modelos son internos y de inserción
única. La base exige claves, unicidad, rango, precisión y clase. Las condiciones
entre tablas se validan en cada inserción ordinaria mediante full_clean. No usar
SQL directo, cargadores de fixtures ni gestores internos para escrituras editoriales.

En el siguiente tramo, usar sólo /workbench/ con sesión activa y autorización
explícita del titular vigente para cada lectura, búsqueda, cambio y previsualización.
Revalidar OwnerState bajo bloqueo, titular y época de Drift, y campaña concreta
dentro de editor.scope. Denegar por defecto incluso a otros administradores.
Exigir POST y CSRF en escrituras, versiones trazables para correcciones y respuestas
privadas sin caché. MCP deberá usar las mismas comprobaciones. Una futura vista
pública sólo podrá proyectar campos de contenido aprobados expresamente para ese
destino. Ni la publicación privada de campaña ni conocer un número la autorizan.

Conservar la copia completa privada de SQLite antes de actualizar. La prueba de
migración ensaya el paso desde 0001, repetición y restauración de una instantánea
completa en una base desechable. Revertir 0002 suprimiría sus cuatro tablas.
El importador histórico y el archivo público no recuperan las notas del narrador.
