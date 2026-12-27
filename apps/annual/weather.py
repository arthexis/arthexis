"""Offline review of daily 1967 SMN station observations. No network access."""

from datetime import date, timedelta
from math import isfinite
from pathlib import Path

ROOT = "https://smn.conagua.gob.mx/tools/RESOURCES/Normales_Climatologicas/Diarios/"
STATIONS = {"09048": ("df", "Tacubaya Central (Obs)"), "19049": ("nl", "Monterrey")}


def _number(text):
    if text == "NULO":
        return None
    value = float(text)
    if not isfinite(value):
        raise ValueError(text)
    return value


def station(lines, code):
    """Read one SMN file, leaving missing dates and individual NULO fields distinct."""
    region, name = STATIONS[code]
    days = {
        (date(1967, 1, 1) + timedelta(days=i)).isoformat()[5:]: None for i in range(365)
    }
    verified = columns = False
    for line in lines:
        fields = line.split()
        if not fields:
            continue
        if fields[0].startswith("ESTACI") and ":" in line:
            if line.split(":", 1)[1].strip().lstrip("0") != code.lstrip("0"):
                raise ValueError("station")
            verified = True
        if fields[0] == "FECHA":
            columns = fields == ["FECHA", "PRECIP", "EVAP", "TMAX", "TMIN"]
        if fields[0].startswith("1967-"):
            if not verified or not columns:
                raise ValueError("header")
            day, rain, _, high, low = fields
            key = day[5:]
            if key not in days or days[key] is not None:
                raise ValueError(day)
            p, hi, lo = map(_number, (rain, high, low))
            if (p is not None and p < 0) or (
                hi is not None and lo is not None and lo > hi
            ):
                raise ValueError(day)
            days[key] = {"mm": p, "maximum": hi, "minimum": lo}
    if not any(days.values()):
        raise ValueError("no 1967 observations")
    return {
        "name": name,
        "code": code,
        "url": f"{ROOT}{region}/dia{code}.txt",
        "days": days,
    }


def observations(folder: Path):
    """Load the two local station files for offline normalization."""
    result = []
    for code in STATIONS:
        with (folder / f"dia{code}.txt").open(encoding="latin1") as source:
            result.append(station(source, code))
    return result
