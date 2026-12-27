# El tiempo · prueba local de 1967

Fuentes del [SMN, CONAGUA](https://smn.conagua.gob.mx/es/climatologia/informacion-climatologica/informacion-estadistica-climatologica).
La consulta es pública. No se ha confirmado licencia específica de redistribución
para estas series. Conservar los archivos y la vista de prueba fuera de Git.
La ruta pública no carga datos meteorológicos.

Guardar localmente [dia09048.txt](https://smn.conagua.gob.mx/tools/RESOURCES/Normales_Climatologicas/Diarios/df/dia09048.txt)
y [dia19049.txt](https://smn.conagua.gob.mx/tools/RESOURCES/Normales_Climatologicas/Diarios/nl/dia19049.txt).
Desde el shell Django, con la ruta local correspondiente:

```python
from pathlib import Path
import json
from django.template.loader import render_to_string
from apps.annual.weather import observations

folder = Path("/tmp/smn")
rows = observations(folder)
assert [sum(bool(d) for d in s["days"].values()) for s in rows] == [365, 306]
context = {"edition": json.loads(Path("arthexis/annual.json").read_text()), "observations": rows}
(folder / "preview.html").write_text(render_to_string("base/annual/index.html", context))
```

Usar el selector para revisar la fecha gregoriana de estación. Orden de cotejo:
precipitación de 24 h en mm (no espesor de nieve), máxima y mínima en °C.
NULO es dato ausente. Se omite evaporación. No interpolar ni cambiar de estación.

| Fecha | Tacubaya Central (Obs) 09048 | Monterrey 19049 |
|---|---|---|
| 11 enero | 4.5 / 6.5 / 0.3 | sin registro |
| 27 diciembre | 0 / 21.4 / 3.2 | 0 / 24 / 2 |
| 31 diciembre | 0 / 23 / 6.3 | 0 / 15 / 7 |

Monterrey carece de filas del 1 de enero al 28 de febrero inclusive.
