# Documentos del diario de 1967

Se revisaron las referencias públicas del año y las fichas activas del Atlas
en la revisión `4ce58bd7`. Las rutas directas a documentos se agruparon por
URL HTTPS sin fragmento, conservando consultas y barras finales. Se incluyeron
las rutas de descarga sin extensión, los dos boletines del SIDOF, los textos
del SMN y la ruta de PDF del DOF. Las fichas HTML ordinarias quedan intactas.

De 133 URL consultadas por HEAD, 99 devolvieron 200. Hubo 89 respuestas PDF
(18 con `attachment`, 8 con `inline` y 63 sin disposición), 8 HTML y 2 de
texto. Otras 34 quedaron sin confirmar (16 HTTP 403, 15 HTTP 503 y una de
cada código 404, 406 y 500). Un HEAD satisfactorio no garantiza que el
navegador pueda leer el documento. El origen y las preferencias del usuario
siguen decidiendo la descarga. Se consultaron sólo cabeceras y metadatos o
HTML de los destinos candidatos, sin alojar ni transferir documentos a terceros.

## Descargas confirmadas

| URL de origen | Destino comprobado y criterio |
| --- | --- |
| Anales IIE, 2480/2434/2856 | [Catálogo de las exposiciones en 1967](https://www.analesiie.unam.mx/index.php/analesiie/article/view/2480/2434). El archivo del marco PDF.js de la UNAM coincide con la descarga del suplemento de 1968. La Guía del 26 de diciembre y la noticia del 14 conservan `#page=174`. |
| Humanitas y Reforma | El archivo del visor corresponde a [1777/1663/2878](https://humanitas.uanl.mx/index.php/ah/es/article/view/1777/1663) y [241/229/407](https://reforma.uanl.mx/index.php/revista/article/view/241/229), respectivamente. |
| Memoria Universitaria, seis URL | Los visores de [130](https://memoria.uanl.mx/index.php/mu/article/view/130/129), [145](https://memoria.uanl.mx/index.php/mu/article/view/145/145), [170](https://memoria.uanl.mx/index.php/mu/article/view/170/170), [302](https://memoria.uanl.mx/index.php/mu/article/view/302/302) y [399](https://memoria.uanl.mx/index.php/mu/article/view/399/398) identifican los archivos 129, 144, 169, 304 y 400. La [ficha 170](https://memoria.uanl.mx/index.php/mu/article/view/170) cita también la ruta corta 170/170. |
| Diario Oficial, dos URL | [30 de diciembre de 1965](https://dof.gob.mx/index.php?day=30&month=12&year=1965) y [28 de diciembre de 1967](https://dof.gob.mx/index.php?day=28&month=12&year=1967). Se cotejaron edición matutina, identificador de diario, resolución de la zona 25 y segunda sección. Los visores muestran la [página 123](https://dof.gob.mx/nota_to_imagen_fs.php?cod_diario=200016&pagina=123&seccion=2) del diario 200016 y la [16](https://dof.gob.mx/nota_to_imagen_fs.php?codnota=4787511&fecha=28/12/1967&cod_diario=206107) del 206107, según las citas impresas. Sólo sustituyen las páginas PDF 155 y 33 respectivas. |
| Legajos, dos URL con y sin barra final | [Ficha 1855](https://bagn.archivos.gob.mx/index.php/legajos/article/view/1855), PDF 1855/1850 identificado por el metadato de cita. |
| UANL y Oakland | Las fichas de [Reportajes de Alvarado](https://cd.dgb.uanl.mx/handle/201504211/7227) y [The Pontiac Press del 3 de enero](https://our.oakland.edu/items/c03f0530-1024-4a2e-86c5-10a8e9dd4162) enlazan al archivo 19412.pdf, secuencia 1, y al objeto 29425d8e-7eb4-49de-b27f-71493fd58208, respectivamente. |
| Tres descargas sin sustituto verificado | Se conservan y se indican como descarga el informe ERS 479 de AgEcon Search, Cuadernos Americanos núm. 3 de 1967 del CIALC y la Historia del VW Sedán de Volkswagen México. El parámetro explícito de descarga de NTRS 19680025782 se señala como posible descarga, pues devolvió 503. |

Las nueve rutas de revistas abren el visor del propio editor con el archivo
exacto, sin enviarle una URL arbitraria. Se verificó el HTML de los ocho
visores distintos. Las fichas mantienen visible la página de referencia.
La mejora se aplica en el navegador. El HTML sin JavaScript del Atlas conserva
la referencia original. El archivo editorial, los créditos, los buscadores
y los enlaces internos permanecen intactos.

Para comprobarlo sin contactar a los editores se puede ejecutar
`pytest tests/apps/annual/test_document_links.py` con Node instalado y
`python scripts/check_annual_documents.py` con Playwright, Chromium y el
servidor local del proyecto en el puerto 8000 (o `ATLAS_PORT`).
