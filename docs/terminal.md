# Terminal: expedientes de ficción autenticados

Las páginas históricas de `/1967` y `/1967/bitacoras` continúan públicas.
Las capacidades ficticias se guardan aparte de hechos, fuentes y noticias.
La migración 0008 crea tablas vacías, sin divulgar datos narrativos.

- El enlace «Nuestros suscriptores» se sitúa inmediatamente a la derecha de
  «Enlace de esta edición» en el periódico público.
- `/1967/terminal/acceso`: pantalla de suscriptores con inicio de sesión de lector con la autenticación
  de Django y el mismo presupuesto de intentos que Workbench. No hay registro
  público: el botón «Solicitar una nueva suscripción*» está deshabilitado,
  con una nota narrativa sobre la activación de la Partícula Alexia.
  No se crean cuentas ni permisos administrativos mediante la web.
- `/1967/terminal/siddhis/<clasificacion>`: biblioteca de habilidades
  observadas, por nivel 1–5, con referencias a los personajes y su veredicto.
  Solo cuentas activas autenticadas pueden acceder. No se muestran ni
  expedientes borrador ni personajes no publicados.
- En la ficha de personaje, cada habilidad conserva su nombre propio,
  descripción y clasificación descriptiva (Siddhi y nivel). La restricción
  común vive una sola vez en el expediente, no se inventa una por habilidad.
  La clasificación no promete a otro personaje ninguna variante equivalente.
- La ficha histórica varía por sesión y no es almacenable en caché; las
  vistas con ficción llevan noindex, nofollow y no-referrer. La biblioteca
  no presenta datos a una sesión anónima y no exporta a feeds ni al MCP
  editorial histórico.

## Carga privada y publicación autenticada

No se almacenará un manifiesto de ficción en Git ni se incluirá en el
paquete, los procesos de seed históricos o los fixtures públicos.
El operador autorizado puede suministrar un JSON privado local con forma:

```json
{"version":1,"dossiers":[{"bitacora":"identificador-existente","restriction":"Veredicto de ejemplo","abilities":[{"name":"Ejemplo sintético","description":"Manifestación de ejemplo","siddhi":"prapti","level":1}]}]}
```

`manage.py load_terminal_dossiers /ruta/privada/catalogo.json` valida y
muestra únicamente recuentos; no escribe. Con `--apply` crea expedientes
borrador. Con `--apply --publish` autoriza su vista **solo** para lectores
autenticados. Una segunda carga idéntica es idempotente y puede publicar
borradores idénticos; una que difiere rechaza toda la transacción.
No se sobrescriben correcciones ni se elimina información.
Los lectores usan las cuentas activas existentes. El comando local
explícito `manage.py create_terminal_reader NOMBRE` solicita una contraseña
interactiva, valida la cuenta y crea únicamente usuarios ordinarios activos,
sin grupos ni privilegios administrativos; no modifica cuentas existentes.
No hay ruta web pública de alta. No se toca la política de acceso de Workbench ni de los MCP.

El sistema no incluye contenido ficticio real hasta que exista un
manifiesto privado expresamente cargado. Una instalación local de laboratorio
debe usar un fichero sintético y evitar credenciales de producción.

## Perfil y bitácoras de suscriptores

El enlace del diario cambia a «Manejar Suscripción» para una cuenta activa
autenticada. Se reutiliza la cuenta Arthexis existente; no se exige otro
registro ni se modifican sus permisos. El perfil muestra el usuario,
permite cerrar sesión y editar su bitácora (personaje, resumen y eventos
con fechas, lugar, fuentes y referencias a revisiones públicas de 1967).
La creación requiere un guardado explícito; la visita no crea datos.
La bitácora de suscriptor es independiente del catálogo editorial, está
visible exclusivamente a otros usuarios activos autenticados y solo su
titular puede escribirla. No aparece en el periódico público ni en los
feeds, seeds, editor o MCP editoriales históricos. Las referencias a
noticias se vuelven a verificar al leer. La migración 0009 crea las tablas
vacías, sin cuentas ni contenido.
