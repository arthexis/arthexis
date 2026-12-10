# EH-07C — schema generations and independent migration

Issue #686. Arthexis remains at major generation 2, recorded by the existing
base.SchemaGeneration marker. No VERSION bump, squashed legacy migrations,
in-place replay of a different major graph, or production migration.
Minor/patch changes retain normal reviewed Django migrations within one
generation. Business metadata and workflow changes use configuration
revisions rather than per-customer migration files.

A major generation requires a separately reviewed fresh initial migration
graph, explicit source-to-target mapping contract, verified independent
backup, compatibility and loss classification, disposable target rehearsal,
and separately authorized authority cutover. Source is preserved read-only
and remains authoritative until independent cutover. Retain previous data
directory for rollback; do not overwrite or drop it.

## Implemented mapping

normalized-fixture-1-to-2-v1 is a source-owned normalized fixture format,
NOT a supported real legacy production schema or proposed generation 3.
It uses the existing generation marker and exact tables/columns documented
in arthexis/reconciliation/generation.py. Unknown tables, columns, malformed
documents, missing references, duplicate identities, changed hashes, WAL or
journal sidecars, invalid SQLite integrity, and unsupported data block the
entire plan. Source is a finalized independently hashed capture, read-only
SQLite URI, bounded to 16 MiB and 1024 logical rows. Do not point this at
a live DB. Source capture and production OCPP reconciliation remain under
the existing arthexis.reconciliation tooling and legacy migration contract.

Plan uses an exact SHA-256 and validates the independent accepted archive,
revision order and dependency closure, exact typed record values and
relations, sequential workflow history and external/uncertain invocation
references. Reports contain counts and digests, not record values.
Apply checks exact plan digest, current selected owner, target generation,
fully applied current Django migrations and independent empty file-backed
target. One SQLite transaction restores native published revisions and
record IDs/links; immutable historical references retain original workflow,
transition, external identity and execution identities, rather than
reconstructing runnable intents or provider ledgers. No automatic replay.
Target counts/digests and SQLite integrity/FK checks precede commit.
A repeated exact source/plan returns the existing verified receipt; a
changed target rejects retry. Interrupted transaction rolls back; retry
requires same source and plan. Imported records use local attribution;
historical references preserve original normalized IDs. No source users,
credentials, permissions, live sockets or provider ledgers are imported.

Example (only for a finalized fixture and a fresh disposable migrated DB):
```sh
python manage.py schema_generation plan --source SOURCE --source-sha256 HASH --confirm-local-operator
python manage.py schema_generation apply --source SOURCE --source-sha256 HASH --plan-digest PLAN --owner-id ID --confirm-local-operator --confirm-disposable-clone
```

Restored state is permanently fenced by #680; the migration receipt cannot
authorize resume or cutover. Ordinary authenticated operations and shared
read/planning services must reach #691 parity; local OS import is an
explicit emergency/recovery exception, not an MCP action.

## Remaining acceptance work

This is a fixture mapping foundation. Native v2 operational data export,
advanced token/transition and release decision history, native node
extension mapping, complete historical actor attribution, and integration
with the existing OCPP importer and its count/identity/historical-gap
verification are not yet implemented. A nonempty OCPP fixture fails closed
rather than dropping records or claiming compatibility. Arbitrary actual
legacy SQLite databases are unsupported by this new mapping. Existing
legacy OCPP importer and runtime are untouched. No actual generation bump
or cutover. Do not close #686 until the complete retained-domain mapping
and backup/restore acceptance are verified.
