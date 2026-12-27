"""Check the local weather proof with synthetic observations."""

import pytest

from apps.annual.weather import station

HEADER = ["ESTACIÓN : 9048", "FECHA PRECIP EVAP TMAX TMIN"]
ROW = "1967-12-31 0 NULO 12 NULO"


def test_calendar():
    days = station([*HEADER, "1966-12-31 1 2 3 4", ROW], "09048")["days"]
    assert len(days) == 365 and "02-29" not in days
    assert days["01-01"] is None
    assert days["12-31"] == {"mm": 0, "maximum": 12, "minimum": None}


@pytest.mark.parametrize(
    "rows",
    [
        [ROW],
        [*HEADER, ROW, ROW],
        [*HEADER, ROW.replace("12-31", "02-29")],
        [*HEADER, "1967-01-01 NaN 0 0 0"],
        [*HEADER, "1967-01-01 0 0 2 4"],
        ["ESTACIÓN : 19049", *HEADER[1:], ROW],
    ],
)
def test_bad_source(rows):
    with pytest.raises(ValueError):
        station(rows, "09048")
