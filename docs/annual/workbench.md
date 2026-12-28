# Revisión editorial de 1967 · P1

## Recorrido del propietario

Desde Workbench, abrir «Revisar las 365 ediciones» (/workbench/annual/edition/). Se requiere el propietario activo, miembro del personal y superusuario. La instalación pública debe tener el calendario importado con seed_annual. La migración 0002 sólo crea el registro privado de lectura. No importa ni publica notas.

- Usar «Solo Diario Oficial» para las fechas sin otra noticia o «Dos contando DOF» para las ediciones con una noticia de cada tipo. También se puede filtrar por mes, estado de lectura, menos de dos noticias y falta de guía diaria.
- Abrir la fecha para consultar el periódico, el desglose y los artículos. Guardar notas como pendiente, revisado o por ampliar. «Guardar y pasar al siguiente pendiente» mantiene la densidad y los límites de fecha, salta las ediciones ya revisadas o por ampliar y vuelve al principio si hace falta. El resumen superior es anual. Las notas pertenecen al propietario y época actuales.
- Abrir «Artículos y variantes» (/workbench/annual/article/). Buscar por titular, autor editorial o procedencia de la versión actual. Filtrar por día, sección y estado. Un artículo puede tener una versión publicada y un nuevo borrador.
- Preparar una vista previa y guardar el borrador. Sólo se publica la versión guardada mediante el segundo formulario, con confirmación, motivo de revisión y destino determinado por el registro. Las referencias deben ser HTTPS. No introducir datos sensibles en texto, créditos ni enlaces destinados al lector público.
- «Recuperar como borrador» carga una versión anterior sin reescribirla. Guardar crea una nueva revisión que requiere aprobación para aparecer. Ante conflicto, volver a cargar y comparar las versiones.
- «Crear variante» toma la revisión publicada del original y conserva la fecha y el vínculo. Seleccionar una campaña propia o crearla al guardar. En una variante se admite [[original|reemplazo]]. Publicar en campaña no sustituye la historia pública. No se define ninguna URL ni interpretación de Drift.

## Medición

annual_coverage conserva el inventario por fecha y añade dof y otras. Se exige sección Diario Oficial o Publicación oficial y una fuente con dominio dof.gob.mx o www.dof.gob.mx. Las semblanzas se cuentan aparte. En el corte 3637ce9a, 496 noticias se dividen en 107 oficiales y 389 de otras fuentes. Hay 19 fechas sólo con una oficial, 88 con una oficial y otra noticia, 217 con una sola no oficial, 39 con dos no oficiales y 2 con tres no oficiales. Los datos recurrentes, las campañas y los borradores no elevan la densidad. Sólo una acción explícita cambia el estado de revisión.

## MCP y alcance

El proveedor ya ofrece annual_campaign, annual_index, annual_read, annual_draft y annual_publish. Se añaden annual_density y annual_progress por fecha ISO y annual_mark_day con day, expected, status (pending, reviewed o expand) y notes. Usan el prefijo arthexis_drive_, los mismos permisos de propietario y el mismo bloqueo transaccional. La escritura exige execute. La federación continúa desactivada. La edición abarca los artículos de texto, sin convertir las series, anuncios o fichas del almanaque en artículos.

## P1.1 · imágenes de tinta, sólo diseño

Vincular una imagen a una revisión inmutable, reutilizando el ámbito del artículo. Formulario con autor, fuente, licencia y evidencia de autorización, texto alternativo y vista previa. Almacén privado fuera de la raíz web, claves aleatorias. Ninguna URL pública para el original. Limitar bytes, dimensiones y píxeles antes de decodificar, identificar por contenido JPEG o PNG, rechazar animaciones, archivos corruptos y bombas de descompresión. Corregir orientación y eliminar EXIF y perfiles del derivado.

Generar PNG RGBA con RGB (0,0,0) y alfa redondeada a A_original × (1 − gris/255), gris de luminancia a 8 bits con coeficientes 0.299, 0.587 y 0.114. La página proporciona el papel mediante su CSS. Comprobar blanco opaco → alfa 0, gris 128 → 127, negro → 255, gris 128 con alfa 128 → 64 y transparencia total → 0. Verificar contraste e impresión. Servir sólo el derivado de la revisión pública vigente y aprobada. Para borradores y campañas exigir propietario y ámbito en cada lectura, sin caché compartida. Probar denegación cruzada, retirada, restauración, archivos falsos y licencias incompletas. El MCP futuro referenciará identificadores privados comprobados, sin rutas arbitrarias ni descarga remota.
