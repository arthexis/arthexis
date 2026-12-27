# Mesa de 1967

La URL pública /1967 siempre proyecta el último texto histórico revisado.
El propietario activo puede abrir /1967/mesa y elegir una campaña privada.
Cada cambio de fecha conserva la edición. La campaña tiene rótulo de ficción,
marca textual en cada relato alterado y enlace a las fuentes originales.
No existe acceso para jugadores ni publicación pública de campañas.

## Edición por MCP

La integración está desactivada por defecto. ANNUAL_MCP_ENABLED controla tanto el catálogo como las llamadas directas. Se requiere autorización independiente para su activación.

Usar el proveedor Drive autenticado con la asociación vigente del propietario.
El prefijo de las cinco herramientas es arthexis_drive_annual_. El transporte
aporta la identidad. Las escrituras requieren execute y una revisión explícita.
El catálogo local no activa la federación externa por sí solo.

1. Consultar index con day 1967-04-29 y read con article y version para
   recuperar el identificador de la revisión del Metro y su procedencia.
2. En este ejemplo ficticio un jugador propone un concurso de diseño.
   Crear campaign con name Taller y tomar su identificador. En draft enviar
   article nulo, expected 0, day 1967-04-29, campaign igual a ese identificador
   y original_revision igual a la revisión leída. En copy dar title «Un plano
   para la estación», body «Se anuncia un concurso», place «Ciudad de México»,
   category «Ciudad», provenance «Ejemplo ficticio» y sources vacío. Nunca
   poner secretos de la partida en titulares ni enlaces. Para una ficción
   independiente original_revision es nulo.
3. Leer la versión devuelta. Para editar, conservar fecha, campaña y origen,
   enviar article y expected de la última lectura. Ante conflicto volver
   a leer, sin repetir la creación. Publicar con publish, article, expected,
   destination private y review con el motivo. Verificar /1967/mesa.
4. Para una corrección documental trabajar sobre el artículo histórico con
   campaign y original_revision nulos, referencias HTTPS y procedencia que
   explique la enmienda. Revisar las fuentes antes de usar destination
   historical. Esa acción cambia la edición pública. No reciclar el texto
   de ficción como corrección. read conserva el historial numerado.

No hay despacho de infraestructura desde estas herramientas. La autorización
no sustituye el cotejo humano de una cita. El visor descarga todo el año
de la campaña seleccionada al navegador privado del propietario.
