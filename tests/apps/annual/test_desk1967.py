"""1967 editorial references, with no dependency on today's clock or host time zone."""

from datetime import date, timedelta
from math import cos, radians, sin
from zoneinfo import ZoneInfo

from apps.annual.almanac import almanac
from apps.annual.sky1967 import EAST, LAT, angles
from apps.annual.sports1967 import MONTERREY, SOURCES


def test_solar_ingresses_and_monterrey_eastern_horizon():
    from datetime import datetime

    local = ZoneInfo("America/Monterrey")
    seen = []
    previous = None
    for key, row in almanac()["calendar"].items():
        day = date.fromisoformat("1967-" + key)
        sign = row["sky"]["sun"]
        if sign != previous:
            seen.append((key, sign))
            previous = sign
        for hour in (6, 12, 18):
            when = datetime(day.year, day.month, day.day, hour, tzinfo=local)
            assert when.utcoffset() == timedelta(hours=-6)
            d = (day - date(2000, 1, 1)).days + (hour - 6) / 24
            theta = radians(280.46061837 + 360.98564736629 * d + EAST)
            eps = radians(23.439 - 0.00000036 * d)
            longitude = radians(angles(day, hour)[1])
            x = cos(longitude)
            y = sin(longitude) * cos(eps)
            z = sin(longitude) * sin(eps)
            assert abs((x * cos(theta) + y * sin(theta)) * cos(LAT) + z * sin(LAT)) < 0.0001
            assert y * cos(theta) - x * sin(theta) > 0
    assert seen == [
        ("01-01", "Capricornio"), ("01-21", "Acuario"), ("02-19", "Piscis"),
        ("03-21", "Aries"), ("04-21", "Tauro"), ("05-22", "Géminis"),
        ("06-22", "Cáncer"), ("07-23", "Leo"), ("08-24", "Virgo"),
        ("09-23", "Libra"), ("10-24", "Escorpio"), ("11-23", "Sagitario"),
        ("12-22", "Capricornio"),
    ]


def test_recent_results_and_announcement_boundaries():
    calendar = almanac()["calendar"]
    assert len(MONTERREY) == 39 and "09-23" not in MONTERREY
    assert calendar["01-01"]["sky"]["rising"] == ["Sagitario", "Aries", "Cáncer"]
    for key, row in calendar.items():
        codes = [code for _, code, _ in row["sports"]]
        assert ("notice" in codes) == ("01-03" <= key < "01-15")
        assert ("notice-west" in codes) == ("12-21" <= key < "12-23")
        assert ("packers" in codes) == ("12-09" <= key <= "12-15" or "12-23" <= key <= "12-29")
        assert ("notice-nfl" in codes) == ("12-26" <= key < "12-31")
        assert ("football" in codes) == ("01-15" <= key <= "01-21")
        for played, code, label in row["sports"]:
            assert SOURCES[code][1].startswith("https://")
            if code == "notice-west":
                assert played == "12-23" and "Milwaukee" in label and "28" not in label
            elif code == "notice-nfl":
                assert played == "12-31" and "Lambeau Field" in label
            elif code == "notice":
                assert played == "01-15" and "35" not in label
            else:
                elapsed = date.fromisoformat("1967-" + key) - date.fromisoformat("1967-" + played)
                assert 0 <= elapsed.days <= 6


def test_desk_coverage_and_opening_identity():
    from apps.annual.almanac import _load

    desk = almanac()["calendar"]
    agenda = _load("annual.json")["agenda"]
    assert len(desk) == 365 and all(row["sports"] for row in desk.values())
    assert ("05-17", "selection", "México 0–1 Cruzeiro en León") in desk["05-17"]["sports"]
    assert ("12-23", "packers", "Final del Oeste · Green Bay 28–7 Los Ángeles") in desk["12-23"]["sports"]
    assert ("12-23", "league2", "Nuevo León 1–1 Veracruz") in desk["12-29"]["sports"]
    assert ("12-24", "league2", "Atlas 0–1 UNAM") in desk["12-30"]["sports"]
    assert not any(k == "12-23" for k, _, _ in desk["12-30"]["sports"])
    assert not any("Atlante" in line for _, _, line in desk["12-30"]["sports"])
    assert all(row.get("ad") for row in desk.values())
    assert sum(len(v) for v in agenda.values()) == 60
    duplicates = []
    days_with_cinema = set()
    for key, row in desk.items():
        films = row.get("films", [])
        listings = [x for x in agenda.get(key, []) if x["m"] == "Cine"]
        if films or listings:
            days_with_cinema.add(key)
        for film in films:
            for entry in listings:
                if film["original"] == entry["t"]:
                    assert film["source"] == entry["u"] and entry["h"] == "—"
                    assert entry["v"] in film["note"] and entry["p"] in film["territory"]
                    duplicates.append((key, entry["t"]))
    assert len(days_with_cinema) == 66
    assert duplicates == [("08-17", "Los caifanes")]
    assert desk["12-29"]["films"][0]["original"] == "The Graduate"
    assert desk["12-29"]["films"][0]["estimated"]
    assert agenda["12-29"][0]["t"] == "El bueno, el malo y el feo"
