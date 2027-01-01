# Federación editorial de 1967 en laboratorio

La integración sigue desactivada. El único proveedor es `arthexis` en la
arquitectura Drive existente. La base canónica de ABB contiene las ediciones,
las revisiones y los recibos. El gateway GWay Remote sólo enruta llamadas
autenticadas. El operador no recibe acceso a SQL, comandos, despliegues,
credenciales, GitHub ni otras operaciones nuevas.

## Contrato bajo revisión

`ANNUAL_MCP_ENABLED = False` retira las herramientas del catálogo y del
despacho. Cuando las pruebas habilitan el perfil `historical`, se
agregan las operaciones históricas siguientes, más la edición de Bitácoras
descrita en [su contrato](bitacoras.md). El perfil previo `campaigns` es
excluyente. Un valor de perfil desconocido no ofrece operaciones editoriales.
La PR [#896](https://github.com/arthexis/arthexis/pull/896) de Workbench
sigue separada. Se reutilizan `annual.editor`, sus revisiones y su revisión
firmada. No se presupone que la mesa de esa PR esté instalada.

Cada llamada canónica especifica `node=ocpp-abb-1`. GWay retira ese
argumento antes de entregar la solicitud al proveedor. El prefijo público
es `arthexis__arthexis_drive_annual_`. En el socket se usa
`arthexis_drive_annual_`. Los esquemas cerrados de entrada y salida se
generan en `apps/integrations/annual_tools.py`.

| Sufijo | Permiso mínimo | Datos y efecto |
|---|---|---|
| index | read | `day` ISO de 1967. Identificadores históricos, última versión y versión publicada de la edición. |
| read | read | `day`, `article`, `version`. Devuelve la revisión, procedencia, citas, nota y `review_digest`. |
| draft | execute | `command_id`, `day`, `article`, `expected`, `copy`. Crear con artículo nulo y versión 0 o corregir el mismo artículo con su versión actual. |
| bitacora_read | read | Identidad de bitácora/entrada; copia y digest de edición. |
| bitacora_edit | execute | UUID, identidad, copia, digest esperado y nota de revisión; recibo inmutable. |
| publish | execute | Otro `command_id`, `day`, `article`, `expected`, `review_digest`, `destination=historical` y nota `review` obligatoria. Publica una revisión. |

El borrador exige título, cuerpo, lugar, categoría, procedencia y de 1 a 16
fuentes HTTPS distintas sin credenciales. La polaridad opcional sigue el
contrato de la mesa. Para comparar citas se normalizan servidor, puerto
HTTPS predeterminado y ruta vacía. Se conservan consulta y fragmento.
Se rechaza la coincidencia de título **o** cuerpo con otro artículo de la
misma fecha, en su última versión o en la publicada. Se compara en NFC sin
distinguir mayúsculas y compactando espacios. Una coincidencia parcial o
una paráfrasis requiere revisión humana. El servicio no descarga referencias.

Leer la versión exacta después del borrador y cotejarla con las fuentes
antes de autorizar una publicación. El digest identifica el objeto leído.
No acredita el cotejo humano. La versión debe seguir vigente. Ni el
borrador ni la lectura mueven el puntero público. Sólo la firma cambia
la edición visible, conservando las revisiones anteriores y sus citas.
El visor habitual requiere las 365 fechas en la base, pues un año incompleto
activa la copia incluida de lectura. La procedencia interna y la nota de
revisión no se vuelcan automáticamente en la noticia pública.

Cada escritura usa un UUID canónico distinto. Una respuesta perdida se
concilia repitiendo exactamente la solicitud y su UUID con la misma
asociación todavía autorizada. El recibo inmutable fija revisión, edición,
artículo, versión publicada entonces, operación, huella de solicitud,
época y vínculo de operador. No contiene credenciales ni una copia del
texto. El reintento devuelve el resultado original incluso si hay cambios
posteriores. Un UUID con otro contenido, acción o identidad genera conflicto.
Una discrepancia de versión requiere nueva lectura y decisión. Si falla el
recibo se revierte también la escritura en la transacción local.

## Comprobación reproducible sin nodo

El conjunto normal prueba admisión, esquema, socket Unix por pares, perfil
apagado, revocación, errores, reintentos, vista pública y migración. La
prueba adicional usa las funciones oficiales del código de GWay Remote
[3f984fed](https://github.com/arthexis/gway-remote/tree/3f984fed0eff163cc33c8e4d33666c6e4ba54eb0)
disponible localmente. Sin el paquete se omite sólo la prueba cruzada.

```sh
python -m pytest -q tests/apps/integrations/test_historical_provider.py tests/apps/annual/test_historical.py tests/apps/annual/test_drift_migration.py
PYTHONPATH=/ruta/al/checkout/gway-remote python -m pytest -q tests/integration/test_annual_federation.py
```

La prueba cruza `SourceRegistration`, `abb_drive_registration`, catálogo
del nodo, rutas canónicas, selección de alcance y operador verificado,
puente de Arthexis, admisión del par local, proveedor y resultado federado.
Usa una revisión sintética y un operador de prueba. No abre conexiones
externas ni modifica el registro instalado. No prueba OAuth real, confianza
de archivos del sistema, disponibilidad del nodo ni permisos efectivos en ABB.

## Pendiente para una habilitación autorizada

1. Revisar código y migración aditiva `annual.0005`, respaldo y restauración.
   Confirmar que el calendario de la base canónica cubre las 365 ediciones.
2. Obtener orden independiente de activación y despliegue. El interruptor
   sigue fijado en falso en la configuración del proyecto. Sólo para el
   perfil histórico se revisaría su cambio. No se necesita un push por nota.
3. Comprobar en lectura, mediante el mecanismo oficial, el formato realmente
   instalado de `/etc/gway-mcp-providers/arthexis.json`. Según el
   [runbook de GWay Remote](https://github.com/arthexis/gway-remote/blob/3f984fed0eff163cc33c8e4d33666c6e4ba54eb0/docs/operations/arthexis-abb-auto.md),
   el despliegue ordinario todavía escribe los cuatro campos originales, con
   `revision` y puente fijados a `/opt/arthexis/releases/<revision>/source`.
   El formato estable de tres campos, sin `revision`, con puente fijo
   `/opt/arthexis/current/scripts/drive-provider-bridge.py`, corresponde a
   un corte separado tras verificar el lector dual. No es requisito para
   integrar este perfil desactivado. En ambos casos, verificar la resolución
   a la revisión activa de 40 caracteres, UID del par, socket
   `/run/arthexis-drive.sock` y base canónica `/var/lib/arthexis/db.sqlite3`.
   Una activación pendiente debe bloquearlo.
4. Verificar admisión OAuth existente, cuenta `gway-remote` vinculada al
   propietario vigente, asociación `OperatorBinding` inscrita, activa y
   de la misma versión. La identidad se recibe del transporte. El cliente
   no la puede indicar como argumento. Ninguna prueba crea una cuenta real.
5. Verificar descubrimiento autenticado y lectura de una fecha. Toda
   escritura real requiere una autorización editorial específica. No
   realizar una publicación para probar el transporte.
