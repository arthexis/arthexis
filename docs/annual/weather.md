# El tiempo · anuario de 1967

Fuente: Servicio Meteorológico Nacional, Comisión Nacional del Agua (SMN-CONAGUA),
Base de Datos Climatológica Nacional, registro diario histórico.
La [sección histórica](https://smn.conagua.gob.mx/Es/Climatologia/Informacion-Climatologica/Informacion-Estadistica-Climatologica)
enlaza los [términos del SMN](https://wwwsmn.conagua.gob.mx/es/terminos-y-condiciones).
El SMN permite uso y distribución con crédito explícito. Prohíbe reproducir
el original exacto con lucro directo. Exige valor añadido para comercializar
derivados, respeto a los derechos de autor y evitar apariencia de canal oficial.
La calidad e interpretación de esta reconstrucción son responsabilidad editorial.
Respetar los ciclos de actualización y evitar peticiones masivas.

Los archivos de estación identifican la misma base y organismo. No se encontró
un aviso específico incompatible. El periódico compara dos estaciones en la
fecha de cada edición y distingue faltantes de ceros. Sólo se empaquetan
datos de 1967 en arthexis/weather1967.json. No hay consultas externas
durante la lectura. Las referencias se abren a petición del lector.

## Reproducción sin conexión

Guardar localmente [dia09048.txt](https://smn.conagua.gob.mx/tools/RESOURCES/Normales_Climatologicas/Diarios/df/dia09048.txt)
y [dia19049.txt](https://smn.conagua.gob.mx/tools/RESOURCES/Normales_Climatologicas/Diarios/nl/dia19049.txt).
Desde el shell Django, con la ruta local correspondiente:

```python
from pathlib import Path
import json
from apps.annual.weather import observations

rows = observations(Path("/tmp/smn"))
assert [sum(bool(d) for d in s["days"].values()) for s in rows] == [365, 306]
assert rows == json.loads(Path("arthexis/weather1967.json").read_text())
```

Cada estación lleva código, nombre y enlace. days usa MM-DD de 1967.
mm es la precipitación, maximum y minimum son temperaturas en °C.
Para 671 filas hay 2 013 medidas. Los otros 59 días-estación son null.
Usar el selector para revisar la fecha gregoriana de estación. Orden de cotejo:
precipitación de 24 h en mm (no espesor de nieve), máxima y mínima en °C.
NULO es dato ausente. Se omite evaporación. No interpolar ni cambiar de estación.

| Fecha | Tacubaya Central (Obs) 09048 | Monterrey 19049 |
|---|---|---|
| 11 enero | 4.5 / 6.5 / 0.3 | sin registro |
| 27 diciembre | 0 / 21.4 / 3.2 | 0 / 24 / 2 |
| 31 diciembre | 0 / 23 / 6.3 | 0 / 15 / 7 |

Monterrey carece de filas del 1 de enero al 28 de febrero inclusive.
