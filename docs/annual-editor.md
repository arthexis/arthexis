# Mesa de 1967

La URL pública /1967 siempre proyecta el último texto histórico revisado.
El propietario activo puede abrir /1967/mesa y elegir una campaña privada.
Cada cambio de fecha conserva la edición. La campaña tiene rótulo de ficción,
marca textual en cada relato alterado y enlace a las fuentes originales.
No existe acceso para jugadores ni publicación pública de campañas.

## Edición por MCP

Las herramientas editoriales se registran con el proveedor Drive existente al desplegar Arthexis. No requieren un interruptor ni una autorización de activación adicional. Cada llamada sigue usando la identidad autenticada, su alcance y la asociación vigente del operador.

El perfil seleccionado es `historical`. Su contrato de noticias y Bitácoras,
pruebas y requisitos de acceso están en [Federación editorial](annual-federation.md).
No habilita campañas. El ejemplo siguiente corresponde exclusivamente
al perfil previo `campaigns`, que es excluyente del perfil histórico.

### Perfil de campañas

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

## Cintas de intervención

El tipo se deduce de los vínculos del artículo. El editor devuelve `kind`
al consultar el índice o una revisión y al guardar.

| Tipo | Vínculos | Interpretación de título y cuerpo |
| --- | --- | --- |
| historical | Sin campaña | Texto literal de la revisión histórica |
| fiction | Campaña propia, sin antecedente | Relato ficticio literal |
| alternative | Campaña propia y revisión histórica fijada | Versión alternativa con cintas opcionales |

Sólo el último tipo interpreta `[[original|reemplazo]]`. Por ejemplo,
`[[ferrocarril metropolitano|tranvía eléctrico]]` centra el reemplazo
sobre una cinta. Para elegir el ancho a mano, `[[          |nuevo]]`
reserva diez espacios. Se conservan todos los espacios del lado izquierdo.
El servidor suma los avances nominales de la fuente Capital del campo,
sin kerning, con una unidad em para caracteres sin métrica. Una palabra
más larga ensancha la cinta y, al alcanzar el ancho disponible, puede
partirse en varias líneas. Al imprimir se usa tinta negra y subrayado.

Los corchetes simples son literales. Para escribir dobles corchetes
literales, usar `\[\[texto\]\]`. Dentro de una cinta escribir `\|` para
una barra vertical y `\\` para una barra invertida. Una barra vertical
fuera de cinta es texto corriente. Se rechazan cintas anidadas, incompletas,
sin ancho, con separadores adicionales o con reemplazo vacío. La comparación
visual del script de prueba reúne tres ejemplos para revisión. En la mesa
real una alternativa sustituye sólo a su antecedente en esa campaña.

El operando izquierdo es una indicación de ancho escrita por el editor.
No verifica por sí solo una cita. La referencia documental es la revisión
histórica vinculada. La lectura MCP del propietario conserva el borrador
exacto. Al navegador llegan el reemplazo y el ancho, nunca el operando
izquierdo como campo oculto, texto transparente o atributo. Una longitud
puede sugerir información y el texto histórico sigue accesible. No incluir
secretos en la sintaxis. El enlace de la edición histórica abre el día
público vigente, que puede haber recibido correcciones posteriores.

Para comprobar los ejemplos en un entorno local con Django, Playwright y
Chromium, ejecutar `python scripts/check_annual_ribbons.py`. Definir
`RIBBON_PREVIEW_DIR` para guardar las capturas y las dos pruebas PDF
fuera del repositorio. No se requieren cuentas, servidor ni datos de partida.

### Optional editorial polarity

The existing owner editor accepts `copy.polarity` in `annual_draft`.
Use the public Particle convention, Daga ♠ (`daga`), Copa ♥ (`copa`),
Hilo ♣ (`hilo`) or Velo ♦ (`velo`). Omission preserves the previous
revision of the same article. A new article starts unmarked. Send
`""` to clear the mark. Check `annual_read` before publishing.
The field follows the same review and audience rules as the article body.

For new seed material, omit the key or provide one of the four codes at
article level. Keep existing imports immutable. A mark on historical copy
is public metadata. Never derive it from private campaigns or drafts.
Hover over a marked story, tab to it or tap the text to see its named
symbol at the end. Printed editions omit the interaction.
