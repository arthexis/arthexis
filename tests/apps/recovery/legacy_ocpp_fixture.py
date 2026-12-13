"""Synthetic historical receipt fixture; never an application write adapter."""

def seed_legacy_receipt(target, args, report, old_mapping):
    """Build a pre-retirement receipt solely in a disposable test database."""
    from django.db import connection
    from unittest.mock import patch
    from apps.configuration.codec import ConfigurationError, canonical_json, digest
    from arthexis.reconciliation.generation import inspect

    current, archive, rows = inspect(args["source"], args["expected_sha256"])
    assert current == report
    old_report = {**report, "mapping": old_mapping}
    old_digest = digest(old_report)
    # A fresh old-format plan must fail even if its digest matches.
    with patch("arthexis.reconciliation.generation.inspect", return_value=(old_report, archive, rows)):
        try:
            target.apply_locally(**{**args, "expected_plan_digest": old_digest})
        except ConfigurationError as exc:
            assert "Retired mapping" in str(exc)
        else:
            raise AssertionError("Retired mapping created a receipt")
    row = target.apply_locally(**args)
    # Synthetic fixture representing an already-accepted historical version.
    # The production immutable receipt API is intentionally not bypassed there.
    with connection.cursor() as cursor:
        cursor.execute("UPDATE recovery_generationimport SET mapping=%s, report=%s, report_digest=%s, plan_digest=%s WHERE id=%s",
                       [old_mapping, canonical_json(old_report), old_digest, old_digest, row.pk])
    row.event.payload = {"source_sha256": row.source_digest, "plan_digest": old_digest}
    row.event.save(update_fields=["payload"])
    row.refresh_from_db()
    return row, old_report, {**args, "expected_plan_digest": old_digest}
