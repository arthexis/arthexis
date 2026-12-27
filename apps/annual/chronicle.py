"""Historical day precision throughout. IFC is a masthead label only."""

from dataclasses import dataclass
from datetime import date, timedelta
from math import cos, radians, sin

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "Sol", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
WEEK = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"]


def ifc(day):
    """Port of Android FixedCalendar.kt restricted to this non-leap edition."""
    if day.year != 1967:
        raise ValueError
    n = (day - date(1967, 1, 1)).days
    if n == 364:
        return "Día del Año de 1967 · fuera de semana"
    return f"{WEEK[n % 7]}, {n % 28 + 1} de {MONTHS[n // 28]} de 1967"


def moon(day):
    """Meeus, Astronomical Algorithms, 2nd ed., ch. 48, approximate geocentric fraction."""
    t = (day.toordinal() - date(2000, 1, 1).toordinal() + 0.25) / 36525
    elongation = 297.8501921 + 445267.1114034 * t - 0.0018819 * t * t
    sun = radians(357.5291092 + 35999.0502909 * t - 0.0001536 * t * t)
    anomaly = radians(134.9633964 + 477198.8675055 * t + 0.0087414 * t * t)
    d = radians(elongation)
    phase = (
        180
        - elongation
        - 6.289 * sin(anomaly)
        + 2.100 * sin(sun)
        - 1.274 * sin(2 * d - anomaly)
        - 0.658 * sin(2 * d)
        - 0.214 * sin(2 * anomaly)
        - 0.110 * sin(d)
    )
    return round(50 * (1 + cos(radians(phase))))


@dataclass(frozen=True)
class Event:
    key: str
    title: str
    start: str
    end: str | None
    reports: dict[str, tuple[str, str]]
    precision: str = "day"

    def at(self, key):
        """Resolve within 1967, using only dated evidence available by this edition."""
        if key < self.start or (self.end and key > self.end):
            return None
        status = (
            "Inicio"
            if key == self.start
            else "Cierre"
            if key == self.end
            else "En curso"
        )
        update, ref = self.reports.get(key, ("", self.reports[self.start][1]))
        return {
            "id": self.key,
            "title": self.title,
            "status": status,
            "start": self.start,
            "update": update,
            "ref": ref,
        }


def chronicle():
    """Build the historical reference column independently of campaign revisions."""
    result = {}
    for i in range(365):
        day = date(1967, 1, 1) + timedelta(days=i)
        key = day.strftime("%m-%d")
        result[key] = {
            "ifc": ifc(day),
            "moon": moon(day),
            "events": [row for event in EVENTS if (row := event.at(key))],
        }
    return result


EVENTS = (
    Event(
        "montreal-67",
        "Expo 67 · Montreal abre sus puertas al público",
        "04-28",
        "10-29",
        {
            "04-28": (
                "Abre el recinto al público.",
                "https://en.wikipedia.org/wiki/April_1967#April_28,_1967_%28Friday%29",
            ),
            "10-29": (
                "Se clausura la exposición.",
                "https://en.wikipedia.org/wiki/October_1967#October_29,_1967_%28Sunday%29",
            ),
        },
    ),
    Event(
        "oriente-67",
        "Conflicto en Oriente Próximo",
        "06-05",
        "06-10",
        {
            "06-05": (
                "Comienzan las hostilidades.",
                "https://en.wikipedia.org/wiki/June_1967#June_5,_1967_%28Monday%29",
            ),
            "06-06": (
                "El Consejo de Seguridad reclama el alto el fuego.",
                "https://www.un.org/unispal/en/document/auto-insert-180871",
            ),
            "06-07": (
                "Israel y Jordania aceptan la tregua.",
                "https://en.wikipedia.org/wiki/June_1967#June_7,_1967_%28Wednesday%29",
            ),
            "06-09": (
                "Nasser anuncia su intención de dimitir.",
                "https://en.wikipedia.org/wiki/June_1967#June_9,_1967_%28Friday%29",
            ),
            "06-10": (
                "Siria e Israel acuerdan el cese del fuego.",
                "https://en.wikipedia.org/wiki/June_1967#June_10,_1967_%28Saturday%29",
            ),
        },
    ),
    Event(
        "monterey-67",
        "Festival de música pop de Monterey",
        "06-16",
        "06-18",
        {
            "06-16": (
                "Se inaugura el festival.",
                "https://en.wikipedia.org/wiki/June_1967#June_16,_1967_%28Friday%29",
            ),
            "06-18": (
                "The Who actúa en la jornada final.",
                "https://en.wikipedia.org/wiki/June_1967#June_18,_1967_%28Sunday%29",
            ),
        },
    ),
    Event(
        "glassboro-67",
        "Conversaciones de Glassboro",
        "06-23",
        "06-25",
        {
            "06-23": (
                "Primera entrevista de Johnson y Kosygin.",
                "https://www.presidency.ucsb.edu/documents/the-presidents-toast-luncheon-honoring-chairman-kosygin-the-soviet-union-glassboro-new",
            ),
            "06-25": (
                "Los dos dirigentes vuelven a reunirse.",
                "https://en.wikipedia.org/wiki/June_1967#June_25,_1967_%28Sunday%29",
            ),
        },
    ),
    Event(
        "jartum-67",
        "Conferencia árabe de Jartum",
        "08-29",
        "09-01",
        {
            "08-29": (
                "Se abre la conferencia en Sudán.",
                "https://en.wikipedia.org/wiki/August_1967#August_29,_1967_%28Tuesday%29",
            ),
            "08-31": (
                "Egipto y Arabia Saudita tratan el conflicto de Yemen.",
                "https://en.wikipedia.org/wiki/August_1967#August_31,_1967_%28Thursday%29",
            ),
            "09-01": (
                "Se adopta la resolución de Jartum.",
                "https://en.wikipedia.org/wiki/September_1967#September_1,_1967_%28Friday%29",
            ),
        },
    ),
)
