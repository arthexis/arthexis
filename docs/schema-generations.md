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

normalized-fixture-1-to-2-v2 is a source-owned normalized fixture format,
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

## Native disposable fixture extension

The explicit native-fixture-2-to-2-v2 mapping rehearses a finalized current
generation capture into another independent current-generation database.
It does not establish generation 3 or claim compatibility with arbitrary
legacy or future graphs. Export from a finalized hashed disposable fixture:

```sh
python manage.py schema_generation export-native --source CAPTURE --source-sha256 HASH --destination NEW_NORMALIZED_CAPTURE --confirm-local-operator --confirm-disposable-clone
```

The source is read from a private copy of the exact verified bytes, without
opening the original SQLite file. Native extraction maps only explicit
columns; unsupported populated tables block with the table name. Provider
ledgers, user credentials and live channels are excluded by explicit
policy and reported as counts, not copied. Mutable draft content is not
migrated; published definition heads, revision digests and dependency
closure must match the accepted release. Source-scoped actor IDs and
epochs, release and publication history, transition commands, advanced
correlation groups, child tokens and terminal settlement evidence remain
immutable non-runnable historical references. No source account or
permission is recreated. Native node extension records retain their
logical Node IDs; target nodes are inactive, without links or enrollment.
External repository/issue/pull and demand identities are historical only.

Both normalized generation-1 and native generation-2 rehearsals support the
same strict OCPP retained subset (generation-1 input cannot reference native
nodes). Mapping v2 requires a fresh exact plan digest, not a replay of v1.
The OCPP retained subset integrates with the existing legacy asset
importer; exact session and meter history is restored separately to avoid
defaulted values and duplicate meter collapse. Imported chargers are
disabled and sessions are historical. Original statuses and identities
remain in immutable references. The secondary metadata retained by the legacy importer (profiles,
reservations, variables, certificate metadata, notifications, monitoring and
operational statuses) is preserved as immutable historical references, not
live OCPP rows. Original metadata counts, identities and times are verified.
Raw payloads, reservation tags and variable values are not selected or copied;
these can contain credentials or secrets. Session credential associations,
unsupported OCPP tables and nonempty station integration notes fail closed. Counts, values
and references are checked against the normalized mapping on import and
retry. Existing legacy reconciliation and protocol behavior unchanged.

Remaining limitations: a future major version still needs its own
reviewed actual mapping and migration graph. Workspace/package/deployment metadata, node links, designer layouts and
simulation receipts are preserved as closed, source-scoped historical
references with validated IDs and dependency closure. They cannot restore
active reservations, approvals, device links or provider admission.
Free-text override reasons and effect documents are represented by verified
digests, not copied as potentially secret-bearing content.
Unsupported populated native domains (including energy accounts, cards,
additional OCPP protocol ledgers and prior generation-import history) block
this rehearsal rather than being discarded. The current
mapping is not a full database backup; source credentials and provider
private receipts must never be imported. Historical actor IDs are
namespace-scoped references, not impersonated local users. Actual
cutover, live restore, provider activation and deployment are unavailable.
The disposable within-generation upgrade test constructs the previous
recovery migration graph, publishes a release, and applies ordinary Django
migrations while checking the marker, prior archive and paused state.
Independent backup retention remains an operator requirement; the verified
source and normalized captures are never overwritten. Do not close #686 until all accepted
retained-domain fixtures and verification gates are satisfied.

Native export stages a protected archive, verifies it independently, then publishes it without overwriting an existing path. Historical attribution is strictly shape-checked; original action input and execution-event evidence digests are retained without copying their contents. Receipt retry verifies the entire accepted artifact set and required outbox evidence.
