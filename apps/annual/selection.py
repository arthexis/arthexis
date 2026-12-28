"""Reviewed supplement to the immutable #862 calendar."""

import json
from importlib.resources import files


def selection():
    """Project the 34 authorized facts with attribution independent of the byline."""
    source = files("arthexis").joinpath("annual_selection.json")
    result = {}
    for row in json.loads(source.read_text(encoding="utf8")):
        credit = ["Síntesis de Arthexis", row["fuente"]]
        for key, label in (
            ("emisor", "Emisor"), ("firma_fuente", "Firma de la fuente"),
            ("publicacion", "Publicación de la fuente"), ("documento", "Documento"),
            ("hecho", "Hecho"),
        ):
            if row.get(key):
                credit.append(f"{label} {row[key]}")
        refs = row["referencias"]
        for ref in refs:
            if "pagina" in ref:
                credit.append("p. " + ref["pagina"])
        result[row["edicion"][5:]] = {
            "title": row["titulo"], "body": row["resumen"], "section": row["tipo"],
            "place": row["lugar"], "refs": [ref["url"] for ref in refs],
            "credit": " · ".join(credit),
        }
    return result
