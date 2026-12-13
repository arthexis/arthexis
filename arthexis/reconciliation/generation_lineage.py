"""Verified, bounded receipt lineage without restoring executable ledgers."""

from datetime import datetime

from apps.configuration.codec import ConfigurationError, canonical_json, digest, loads
from apps.workflows.definitions import positive

from .generation import MAX_ROWS, _shape, _uuid
from .native_generation import _fingerprint

MAX_HOPS = 8
MAPPINGS = {"normalized-fixture-1-to-2-v2", "normalized-fixture-1-to-2-v3", "normalized-fixture-1-to-2-v4", "normalized-fixture-1-to-2-v5", "native-fixture-2-to-2-v2", "native-fixture-2-to-2-v3", "native-fixture-2-to-2-v4", "native-fixture-2-to-2-v5", "native-fixture-2-to-2-v6", "native-fixture-2-to-2-v7"}


def _check(condition):
    if not condition:
        raise ConfigurationError("Historical migration receipt or reference differs.")


def extract(extractor, time):
    # Read only the specific migration event; never other outbox payloads.
    for row in extractor.select("recovery_generationimport", "id source_digest plan_digest mapping report report_digest release_id actor_id owner_epoch event_id created_at"):
        pk = row["id"]
        event = extractor.connection.execute("SELECT event_type, producer, payload FROM events_eventenvelope WHERE id=? AND event_type=?",
                                             (row["event_id"], "recovery.generation.imported")).fetchone()
        _check(event is not None)
        receipt = {key: row[key] for key in ("source_digest", "plan_digest", "mapping", "report_digest", "release_id", "actor_id", "owner_epoch", "event_id")}
        receipt.update(report=loads(row["report"]), created_at=time(row["created_at"]),
                       event={"event_type": event["event_type"], "producer": event["producer"], "payload": loads(event["payload"])})
        extractor.put("prior_import", pk, receipt)
    for row in extractor.select("recovery_historicalreference", "id migration_id kind source_id document digest"):
        document = loads(row["document"])
        _check(digest(document) == row["digest"])
        extractor.put("prior_reference", row["id"], {"migration": row["migration_id"], "kind": row["kind"],
                       "source_id": row["source_id"], "document": canonical_json(document), "digest": row["digest"]})
    # Older draft receipts did not retain a separate record snapshot. They
    # can be carried only when the exact current records still match.
    for pk, receipt in extractor.rows["prior_import"].items():
        if not any(row["migration"] == pk and row["kind"] == "record" for row in extractor.rows["prior_reference"].values()):
            next_id = max(extractor.rows["prior_reference"], default=0) + 1
            for source_id, document in extractor.rows["record"].items():
                extractor.put("prior_reference", next_id, {"migration": pk, "kind": "record", "source_id": source_id,
                               "document": canonical_json(document), "digest": digest(document)})
                next_id += 1


def validate(rows, *, namespace, depth=0):
    from .generation import KINDS, EXTENDED_KINDS
    from .native_generation import NATIVE_KINDS

    _check(depth <= MAX_HOPS)
    receipts = rows.get("prior_import", {})
    references = rows.get("prior_reference", {})
    grouped = {pk: {} for pk in receipts}
    for item in references.values():
        _shape(item, "migration kind source_id document digest")
        positive(item["migration"])
        positive(item["source_id"])
        _check(item["migration"] in receipts and item["kind"] in NATIVE_KINDS)
        document = loads(item["document"])
        _check(canonical_json(document) == item["document"] and digest(document) == item["digest"])
        kind = grouped[item["migration"]].setdefault(item["kind"], {})
        _check(item["source_id"] not in kind)
        kind[item["source_id"]] = document
    sources = set()
    for pk, receipt in receipts.items():
        _shape(receipt, "source_digest plan_digest mapping report report_digest release_id actor_id owner_epoch event_id created_at event")
        stamp = receipt["created_at"]
        _check(type(stamp) is str and stamp.endswith("Z"))
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        _check(parsed.tzinfo is not None and parsed.utcoffset().total_seconds() == 0)
        for field in ("release_id", "actor_id", "owner_epoch", "event_id"):
            positive(receipt[field])
        for field in ("source_digest", "plan_digest", "report_digest"):
            _fingerprint(receipt[field])
        _check(receipt["source_digest"] not in sources and receipt["mapping"] in MAPPINGS)
        sources.add(receipt["source_digest"])
        report = receipt["report"]
        _shape(report, "mapping source_generation target_generation source_sha256 archive_digest release_digest source_namespace counts digests uncertain_references dispatch cutover_authorized")
        _uuid(report["source_namespace"])
        _check(report["source_namespace"] != namespace and report["mapping"] == receipt["mapping"]
               and report["source_sha256"] == receipt["source_digest"] and report["dispatch"] is False
               and report["cutover_authorized"] is False and report["target_generation"] == 2
               and report["source_generation"] == (1 if receipt["mapping"].startswith("normalized") else 2)
               and digest(report) == receipt["report_digest"] == receipt["plan_digest"])
        for field in ("archive_digest", "release_digest"):
            _fingerprint(report[field])
        _shape(receipt["event"], "event_type producer payload")
        _check(receipt["event"] == {"event_type": "recovery.generation.imported", "producer": "recovery",
                                    "payload": {"source_sha256": receipt["source_digest"], "plan_digest": receipt["plan_digest"]}})
        release = rows.get("release", {}).get(receipt["release_id"])
        _check(release is not None and release["origin"] == "restore" and release["digest"] == report["release_digest"])
        known = (set(EXTENDED_KINDS) if receipt["mapping"] in ("normalized-fixture-1-to-2-v3", "normalized-fixture-1-to-2-v5") else
                 set(KINDS) if receipt["mapping"].startswith("normalized") else set(NATIVE_KINDS))
        counts, digests = report["counts"], report["digests"]
        _check(type(counts) is dict and type(digests) is dict and counts.keys() == digests.keys()
               and set(KINDS) <= counts.keys() <= known and not (grouped[pk].keys() - counts.keys()))
        if receipt["mapping"] != "native-fixture-2-to-2-v2":
            _check(counts.keys() == known)
        old = {kind: grouped[pk].get(kind, {}) for kind in counts}
        _check(sum(len(items) for items in old.values()) <= MAX_ROWS)
        for kind, items in old.items():
            _check(type(counts[kind]) is int and counts[kind] == len(items)
                   and digests[kind] == digest([[source_id, digest(document)] for source_id, document in sorted(items.items())]))
        _check(type(report["uncertain_references"]) is int and report["uncertain_references"] == sum(row["state"] in ("dispatching", "accepted", "running", "uncertain")
                                                   for row in old["execution"].values()))
        if old.get("prior_import") or old.get("prior_reference"):
            validate(old, namespace=report["source_namespace"], depth=depth + 1)
        from .generation_purchase import entries, validate as validate_purchases

        from .generation_reversal import entries as reversal_entries

        from .generation_consumption import entries as consumption_entries

        if receipt["mapping"] == "native-fixture-2-to-2-v7":
            _check(bool(consumption_entries(old)))
        else:
            _check(not consumption_entries(old))
            _check(bool(entries(old)) == (receipt["mapping"] in ("native-fixture-2-to-2-v5", "native-fixture-2-to-2-v6")))
            _check(bool(reversal_entries(old)) == (receipt["mapping"] == "native-fixture-2-to-2-v6"))
        validate_purchases(old, namespace=report["source_namespace"])
