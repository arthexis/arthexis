# Almanaque público de 1967

## Alcance y conciliación

Base pública 51e360d4. Se mantienen 496 noticias, una semblanza y 60 fichas de guía cultural (55 fechadas en 42 días y cinco mensuales). Las propuestas anteriores son simulaciones sobre otra base. Las cifras de noticias excluyen las semblanzas y auxiliares. No se suman las ramas.

| Revisión | Noticias | Fechas con una | Juegos en simulación |
|---|---:|---:|---:|
| Producción 51e360d4 | 496 | 236 | 0 |
| #889 9a9f3cbb | 545 | 221 | 8 |
| #891 bb1307aa | 560 | 206 | 11 |
| #892 773601f4 | 589 | 177 | 11 |
| #893 b5e5b65b | 625 | 141 | 11 |
| Esta propuesta | 496 | 236 | 0 |

En las cuatro simulaciones hubo 22 efemérides, 10 nacimientos en cinco fechas, 18 formularios, cinco eventos en 185 fechas, 671 registros meteorológicos, 365 cálculos lunares, seis estrenos en 76 fechas y cinco productos en 365 fechas. Ninguno de esos módulos independientes se sirvió en 51e360d4. La guía cultural existente sí incluye referencias de cine y programación.

## Material seleccionado

Los datos complementarios públicos están versionados como recursos del paquete y se proyectan por fecha en Django. No se ejecutan las migraciones, comandos de borradores ni interfaces de campaña de las ramas anteriores. No hay escritura en la base ni acceso externo durante la generación de la página. La selección es independiente de los artículos. La mesa privada no recibe este módulo. Excluidas las 174 piezas retenidas, incluidas las once reseñas de juegos. La presentación de juegos queda vacía hasta que haya fichas revisadas. Sin resultados de lotería.

- En un día como hoy cubre 22 fechas. Quedan 343. Resúmenes propios y fuentes por efeméride, anteriores a 1967. Nueve nacimientos en cinco fechas, dos en 12 de febrero, 6 de julio, 26 de septiembre y 27 de diciembre. Sólo Ibsen el 20 de marzo. Se excluye la ficha coincidente con la semblanza retenida de García Robles. Las otras 360 fechas no tienen nacimientos. La semblanza aprobada de Montini sigue intacta.
- Santoral cubre 18 fechas y quedan 347. Formularios del misal de 1962 como referencia general. No certifican uso local ni son un leccionario moderno aplicado a 1967. Pascua del 26 de marzo y Pentecostés 49 días después. La proyección pública incluye únicamente el nombre de la celebración. El pie de la edición remite al [calendario general](https://media.churchmusicassociation.org/pdf/missale62.pdf#page=47) y a la [tabla de fiestas móviles](https://media.churchmusicassociation.org/pdf/missale62.pdf#page=44) del Missale Romanum de 1962. Los pasajes y enlaces de lecturas quedan en el archivo de trabajo hasta verificar su uso en México. El nombre histórico de la columna CSV `santoral_dhh` se conserva por compatibilidad y cuenta celebraciones, sin implicar lecturas verificadas. Sin reproducción de traducciones ni archivos litúrgicos.
- Seguimiento de Expo 67, Oriente Próximo, Monterey, Glassboro y Jartum. Fechas inclusivas, 201 presencias en 185 días y 14 partes fechados. Cuando no hay actualización se conserva el enlace inicial. Síntesis con enlaces a las cronologías de colaboradores de Wikipedia, crédito y CC BY-SA 4.0 en el pie, y fuentes institucionales para 6 y 23 de junio. No se cuentan como noticias adicionales.
- Iluminación lunar aproximada en 365 fechas a las 18 UTC. Algoritmo de Meeus, capítulo 48, con argumentos medios truncados al término cuadrático. No predice la visibilidad local. No se usa horóscopo. Ver [datos meteorológicos y derechos](weather.md). Tacubaya 365 observaciones y Monterrey 306. Sin interpolación ni pronósticos.
- Cartelera con tres estrenos mexicanos y dos estadounidenses. Se excluye Helga por cruce con el conjunto retenido. Ventanas editoriales inclusivas de hasta 14 días, truncadas en diciembre. 67 apariciones en 62 días, sin selección en 303. El enlace acredita el estreno. Las salas mencionadas corresponden al estreno, sin asegurar continuidad.
- Publicidad con cinco recreaciones en rotación durante 365 días. Dos mercados, México y Japón. La variante de cuatro puertas sólo participa desde junio, tras su introducción en mayo. Las referencias del fabricante acreditan el producto de época. No prueban existencias diarias, fecha de anuncio o patrocinio. No se reproducen anuncios originales, imágenes, lemas ni precios.

## Control editorial

Ejecutar python manage.py annual_coverage --below 2 para obtener el CSV completo desde la proyección histórica sin campañas. El umbral sólo afecta la prioridad. A señala fechas por debajo del umbral sin guía diaria y B las que sí la tienen. El corte actual produce 209 y 27 respectivamente. Mínimo 1, mediana 1 y máximo 3 noticias. Las columnas de estación indican disponibilidad. Luna es porcentaje y anuncio es la clave del producto. Ningún contador queda almacenado.

Probar 1 de enero (efeméride y liturgia), 8 de junio (intervalo sin parte), 15 y 29 de junio (estreno y fin de ventana), 25 de diciembre (dos películas y liturgia) y 27 de diciembre (dos nacimientos).
