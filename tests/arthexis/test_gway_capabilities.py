from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 compatibility
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[2]


def test_arthexis_scopes_exclude_embedded_charger_operations():
    with (ROOT / "pyproject.toml").open("rb") as stream:
        document = tomllib.load(stream)

    gway = document["tool"]["gway"]
    scopes = gway["scopes"]

    assert set(scopes) == {"arthexis-read", "arthexis-write"}
    assert "survey" in scopes["arthexis-read"]["operations"]
    assert "watch" not in scopes["arthexis-read"]["operations"]
    for scope in scopes.values():
        assert scope["environment"] == []
        assert not any(
            op.startswith(("ocpp.", "arthexis.ocpp_", "cards.cardcredential.",
                           "cards.authorizationattempt."))
            for op in scope["operations"]
        )
    assert "survey" not in gway
    assert "watch" not in gway
