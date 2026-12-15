from pathlib import Path



def test_documentation_mentions_gway_only_for_installation() -> None:
    readme = Path("docs/constellation.md").read_text(encoding="utf-8")
    lower = readme.lower()

    assert "https://github.com/arthexis/gway" in readme
    assert "#### Option 2: Install with Gway" in readme
    assert "## Development" not in readme
    assert "arthexis-rebuild" not in lower


def test_documentation_retains_constellation_sections() -> None:
    readme = Path("docs/constellation.md").read_text(encoding="utf-8")

    for heading in (
        "# Constellation",
        "## Purpose",
        "## Suite Features",
        "## Role Architecture",
        "## Quick Guide",
        "## Support",
    ):
        assert heading in readme


def test_documentation_documents_commercial_and_provider_boundaries():
    readme = Path("docs/constellation.md").read_text(encoding="utf-8")
    for term in ("## Operational Capabilities", "energy balances and ledger records",
                 "https://github.com/arthexis/ocpp-csms",
                 "https://github.com/arthexis/ocpp-reports", "/workbench/"):
        assert term in readme
    assert "manage.py fleet" not in readme


def test_documentation_avoids_product_version_migration_framing() -> None:
    readme = Path("docs/constellation.md").read_text(encoding="utf-8").lower()

    for phrase in (
        "current 2.0",
        "fresh 2.0",
        "frozen 1.x",
        "clean reimplementation",
        "legacy reconciliation",
    ):
        assert phrase not in readme


def test_event_system_is_documented_outside_constellation() -> None:
    readme = Path("docs/constellation.md").read_text(encoding="utf-8")
    events = Path("docs/events.md").read_text(encoding="utf-8")

    assert "**Structured events**" not in readme
    assert "### Publish a structured event" not in readme
    for contract in (
        "# Events and Celery",
        "`ocpp.meter_values.received`",
        "`discovery.event`",
        "`events.dispatch_pending`",
        "`events.process`",
    ):
        assert contract in events


def test_github_profile_readme_is_minimal() -> None:
    assert Path("README.md").read_text(encoding="utf-8") == (
        "# I make things that make things.\n\n[arthexis.com](https://arthexis.com)\n"
    )
