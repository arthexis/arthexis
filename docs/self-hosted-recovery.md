# EH-07B — independent configuration recovery

Issue #680. Static apps.recovery provides a versioned accepted configuration
release, publication proposal and singleton recovery state. It never loads
code dynamically, changes credentials, activates providers, deploys software
or alters OCPP/GWay contracts.

## Independent path

Run normal clone-local Django migrations and select an existing local
superuser using governance_owner. Then the explicitly authorized OS
operator can invoke configuration_recovery with --confirm-local-operator:
diagnostics, bootstrap --owner-id ID, export --owner-id ID --file NEW_PATH,
pause --owner-id ID --expected-version VERSION, or rollback --owner-id ID
--expected-version VERSION --release-id ID --expected-digest SHA256.
Bootstrap installs the fixed declarative release-review schema and graph,
publishes their initial immutable revisions, and records the first release.
No workflow, broker, GitHub, AI, or external service is required. Local
operator events record OS attribution. No emergency operation resumes
dispatch or changes provider permission. Diagnostics read structural health
and counts only; invalid drafts do not invalidate the last accepted release.
This is a read-only diagnostics path, not a global read-only mode for all
legacy Django applications.

## Normal publication

Owner preview captures all published configuration/workflow revision
histories (bounded to 128 artifacts and the existing canonical codec
budget), exact skill and code-owned action contracts. A proposal binds this
snapshot, current release/state version and current owner epoch, creating
a fresh typed subject with the exact release digest and a pinned built-in
review workflow. Explicit approval through normal workflow services and
explicit acceptance revalidate the exact snapshot, subject and terminal
review receipt. Revision publication and release selection are atomic
with required SQL evidence. Drafts and unrelated runtime records are not
accepted artifacts. Previous release snapshots are immutable. Rollback
appends a new accepted release pointer, not destructive schema edits or
rewriting existing workflow instances. Individual definition heads and
existing pinned instances are not rewound: this is a release selection
boundary, not dynamic application schema activation.

## Archive and restore rehearsal

The archive is canonical JSON with an independently retained SHA-256 digest,
source namespace, accepted release sequence and artifact snapshot digest.
The hash detects corruption, not sender authenticity. Export must be trusted
and kept private: declarative definitions may contain operator-entered
sensitive literals. No raw record values, unpublished drafts, user accounts,
delegations, credentials, provider receipts/ledgers, database migration
history, OCPP data, or active workflow instances are included. The archive
retains published artifact history through the selected release, not all
prior release decisions or operational history. Full data/generation
migration is #686. Use a fresh disposable SQLite data location with the
same compatible code and an independently selected owner, then
configuration_recovery restore --owner-id ID --file ARCHIVE
--expected-digest SHA256 --confirm-local-operator --confirm-disposable-clone.
Import requires empty configuration/workflow/authority tables and a different
namespace, preserves exact revision IDs and dependency digests, validates
the entire restored snapshot and seed, and commits only after verification.
Imported revisions are locally attributed to the restoring operator;
source namespace/release/archive digest are retained in the restore event.
No source account is impersonated. This path is intentionally not exposed
as an HTTP or MCP mutation.

## Dispatch gate

Existing uninitialized installations retain legacy behavior; no automatic
migration-time activation. Bootstrap and every accepted release change pause
new dispatch. The gate is checked inside the durable possible-delivery
transaction and validates accepted workflow membership. Already admitted
possible deliveries are not reset or replayed; observation, cancellation
and reconciliation remain available. Normal authenticated owner resume is
explicit, exact-version/digest-bound and requires all outstanding execution
evidence resolved. Restored clones are permanently dispatch-disabled in
this milestone: actual identity/authority recovery requires #688/#690 and
separate approval. No provider registration or live restore. Shared normal
services are intended for full MCP/manual parity #691; protected OS
recovery is an explicit exception to remote operations.

Independent owner recovery also pauses initialized instances atomically; a restored instance retains its permanent fence. A missing recovery state with existing release history fails closed. The emergency path cannot enable dispatch.

Bootstrap refuses preexisting published revisions rather than implicitly accepting them. Existing artifact adoption needs a separately reviewed path. Offline archive verification validates dependency order and graph closure without accessing installed revision rows. The release chain is checked before dispatch, and restored origin cannot be resumed by changing its mutable mode alone. Local CLI export is explicitly attributed to the OS operator.
