# Cobertura editorial

Ejecutar python manage.py annual_coverage --threshold 2 > coverage.csv
en una base migrada. El comando no carga semillas ni escribe en la base.
Devuelve 365 filas ordenadas por noticias únicas, sucesos activos, fichas
culturales con día preciso y fecha gregoriana. El resumen va a stderr.
El umbral es estricto. Una base vacía se informa como tal, sin sustituir
datos por la copia estática del navegador. Sin caché ni contadores persistentes.

* articles cuenta revisiones históricas vigentes con revisión y cita, una vez
  por artículo aunque haya varias fuentes. Fecha de edición, no fecha del hecho.
  unique_news reúne títulos y cuerpos idénticos tras normalizar espacios y
  mayúsculas por día. No deduplica paráfrasis ni afirma verificación independiente.
* drafts sólo cuenta la versión histórica más reciente si supera a la publicada.
  Los conjuntos en docs sin importar no son borradores de base de datos.
* El calendario cultural cuenta fichas con día exacto, sin extender fichas
  mensuales. Los campos opcionales valen cero cuando sus módulos no están
  integrados. Cronologías por ID activo y día, no por repetición del relato.
  Películas, estaciones con fila, avisos, locales, santoral, efemérides,
  nacimientos, juegos, publicidad y sorteos se informan por separado.
* No se registran identificadores, títulos ni texto en el CSV. El comando no
  acepta campañas. La función interna admite una campaña verificada contra
  propietario activo, superusuario y época. Nunca junta campañas. El recuento
  de capas es por publicación de origen, no reimpresiones de un aviso.
* Se descarta exponer un MCP adicional en esta fase. En una integración futura
  limitarlo a las mismas columnas públicas y validar al propietario por separado.

Con seed_annual en una base de ensayo de main: 463 noticias, 269 días con una,
94 con dos y dos con tres. Mediana uno. Hay 241 días con una sola noticia y
sin ficha cultural fechada. Cada nueva revisión se recoge al volver a ejecutar.
