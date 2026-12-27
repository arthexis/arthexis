from datetime import date, timedelta

from apps.annual.chronicle import EVENTS, Event, chronicle


def test_calendar_and_ranges():
    days = chronicle()
    assert len(days) == len({row["ifc"] for row in days.values()}) == 365
    assert days["01-01"]["ifc"] == "domingo, 1 de enero de 1967"
    assert "1 de Sol" in days["06-18"]["ifc"]
    assert "28 de Sol" in days["07-15"]["ifc"]
    assert "28 de diciembre" in days["12-30"]["ifc"]
    assert "fuera de semana" in days["12-31"]["ifc"]
    for i, (key, row) in enumerate(days.items()):
        assert key == (date(1967, 1, 1) + timedelta(days=i)).strftime("%m-%d")
        assert 0 <= row["moon"] <= 100
        assert {e["id"] for e in row["events"]} == {
            e.key for e in EVENTS if e.start <= key <= e.end
        }
    for e in EVENTS:
        assert e.at(e.start)["status"] == "Inicio" and e.at(e.end)["status"] == "Cierre"
        assert all(
            e.start <= k <= e.end and url.startswith("https://")
            for k, (_, url) in e.reports.items()
        )
    assert not next(e for e in days["06-08"]["events"] if e["id"] == "oriente-67")[
        "update"
    ]
    open_event = Event(
        "example", "Test", "12-01", None, {"12-01": ("start", "https://example.org")}
    )
    assert open_event.at("12-31")["status"] == "En curso"
