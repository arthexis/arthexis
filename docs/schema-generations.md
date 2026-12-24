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

The explicit native-fixture-2-to-2-v4 mapping rehearses a finalized current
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

Native v4 uses the same strict retained subset and source hashes as v3,
but retains all normalized OCPP evidence solely in immutable, source-scoped
HistoricalReference rows. It does not recreate native chargers, station
models, connectors, sessions, meters or admission policy. Commercial tariffs,
accounts and exact ledger values remain native; the session reference retains
the original account association without importing credentials. Existing
accepted v3 receipts remain verifiable against their original report and
native evidence; their digests are not rewritten. A new v4 plan cannot
replace an accepted v3 receipt. The normalized generation-1 v4/v5 fixture mappings now also retain OCPP
only as historical references. Prior v2/v3 plans remain verifiable using
the original reports. The raw 1.x importer still requires a separate
commercial mapping; it is not the final architecture. Source custody and complete successor
coverage must be verified before physical schema removal.

Remaining limitations: a future major version still needs its own
reviewed actual mapping and migration graph. Workspace/package/deployment metadata, node links, designer layouts and
simulation receipts are preserved as closed, source-scoped historical
references with validated IDs and dependency closure. They cannot restore
active reservations, approvals, device links or provider admission.
Free-text override reasons and effect documents are represented by verified
digests, not copied as potentially secret-bearing content.
All legacy-retained energy, card, topology, sigil and OCPP identity
classes now have explicit native or archival mappings. Unknown populated
tables still block rather than disappear. The current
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


## Retained-domain classification

* Native: published configuration and workflow definitions/revisions,
  typed records/relations, inactive logical nodes, inactive energy tariffs
  and customer accounts, exact energy ledger entries. Native v4 restores
  no OCPP model; earlier mappings retain their original verification rules.
* Historical only: card primary-key identities, account links and original
  actor IDs; authorization attempt card links, outcome and time; original
  active flags; node links and sigil roots; procedural/advanced workflow
  history and prior migration receipts. Card external_id can itself be a
  raw credential, so neither it nor a reversible/guessable tag hash is
  retained. Source numeric IDs are scoped by the original namespace.
* OCPP historical only (native v4): station/charger/connector identities,
  sessions and exact meter evidence with original account references;
  legacy-retained profile, reservation, variable,
  certificate, notification, monitoring and operational-status metadata;
  standalone meter-batch identity/time, compatibility observations,
  timeline progress, protocol-operation correlation/status and original
  policy metadata. No raw payload, variable value, enrollment, connection,
  delivery token or active reservation is recreated. Standalone batch
  payloads were outside the legacy retained contract and are not imported.
* Excluded with counts: live charger connections, inbound replay ledger,
  user/auth/session tables, provider-private ledgers and mutable outbox
  state. Source remains the independently retained authoritative backup.
  Unknown populated tables and nonempty station notes block explicitly.
* Native v4 has no OCPP admission policy or other native OCPP rows. Earlier
  fixture mappings use restricted policy. Imported accounts/tariffs/nodes
  are inactive; no card credentials or source users/permissions are recreated.

Prior migration receipts are retained as historical evidence, not new
GenerationImport authority. Each prior receipt retains its original plan,
report, release reference, source namespace, attribution and exact outbox
evidence. Each prior reference retains the original kind, ID, canonical
document and digest. Original record snapshots are also retained to verify
per-kind counts and digests even after subsequent changes. Older draft
receipts lacking record snapshots require exact current-record matches.
Nested prior receipt evidence is recursively verified under bounded codec,
row, file and hop limits (8 hops; an earlier budget can reject). No
unbounded lineage claim: oversized archives fail closed. New migration
imports are independent and dispatch-disabled, not a replay of previous
receipts. Tests create separate disposable databases and read-only backups,
check original hashes, reject backup overwrite, verify atomic rollback,
reject tampered ancestry and exercise subsequent migration and recursive
export. Current mapping remains a fixture contract, not a new major
generation or actual authority cutover.

The normalized generation-1 source formats keep the original exact table shapes. New plans use `normalized-fixture-1-to-2-v4` (base) or `normalized-fixture-1-to-2-v5` (extended financial evidence). Existing accepted v2/v3 receipts retain their original plan digests and native evidence verification. Unknown meter values and original account links remain historical, never active protocol records.

### Raw legacy reconciliation boundary (#737)

Raw legacy reconciliation now imports only commercial energy records and
the existing unrelated topology/sigil records. It never creates card
credentials, authorization attempts, charger assets, sessions, meters or
protocol metadata, and does not copy account OCPP tags. The receipt records
populated technical tables as deferred counts; their source-scoped identity,
relationships, and exact values remain in the original verified capture.
This is not a successful external transfer. Rehearsal/cutover verification
checks the source independently and remains NO-GO for populated technical
tables until a separate verified CSMS/Reports custody contract is implemented.
Prior accepted historical receipt files are not modified.

### Retirement of the embedded implementation

No application code can create a new receipt using a retired OCPP-bearing
mapping. The old write adapter is removed; synthetic old receipts are
constructed only in disposable tests. Old receipts can still be verified
against the original exact native evidence while their legacy tables remain.
Historical model definitions remain in the migration graph. The guarded
migrations below remove the operational tables only when their preconditions
hold. Preserve predecessor captures for receipt verification.

### Guarded credential schema retirement

New migrations cards.0005 and energy.0004 remove the two credential and
authorization tables and the account protocol tag. They reject populated
technical tables or nonempty tags before removal; no bypass or implicit
transfer is provided. An existing populated database remains blocked until
a separate verified custody procedure is available. Keep the empty cards
app registered for the applied Django migration graph. The native capture
reader distinguishes the predecessor and retired schemas by their applied
migration markers and uses frozen predecessor column sets, not runtime
credential models. Unknown columns, missing predecessor tables and partially
retired schemas fail closed. Historical card/account associations remain in
existing immutable references, without credential values.

### Guarded removal of the protocol schema

Migration ocpp.0028 removes all 19 legacy protocol models, after verifying
that every legacy OCPP table is empty and checking every generation import.
At this migration boundary the only accepted mappings are
`normalized-fixture-1-to-2-v4`, `normalized-fixture-1-to-2-v5` and
`native-fixture-2-to-2-v4`. Any other mapping blocks removal even when all
protocol tables are empty. Preserve blocking receipts and the original
database for custody review. This historical allowlist applies only to
the transition through ocpp.0028. Existing populated predecessors remain blocked.
The migration does not certify external custody, copy credentials, rewrite
old receipts, or change the schema generation. The empty ocpp and cards
apps remain installed solely to retain Django migration history.

Native export recognizes the retired schema only by its applied migration
marker and absence of the entire protocol table inventory; predecessor
captures still require the frozen legacy inventory and columns. A retired
target cannot attest the original native projection of an older receipt:
the exact original receipt and historical reference lineage remain
readable in preserved captures, and old-plan replay fails closed instead
of weakening the original verification contract. A separate verified
custody procedure is required before upgrading a populated predecessor.
