# Workbench coordination and historical records

Under #839 the owner overview shows current GitHub observations, delivery
evidence, active Drives and historical closures. Use GitHub for PR review
and merge decisions. Existing in-scope PR links show recorded checks and
the native GitHub URL. An old action parameter cannot generate a prompt.

The owner-only /workbench/workspace/ route retains GET pagination, catalog
filters, recorded milestones, workflow links and context exports. The page
has no capacity or planning controls. Authenticated submissions with valid
CSRF protection return HTTP 410. The read-only inbox still supplies evidence
links for Packages. ReleaseTrain, checkpoint history, and owner authorization
continue to use their existing contracts.

## Historical domain behavior (EH-03B)

The following describes retained internal services and stored evidence.
These operations are no longer offered on the workspace page.

Issue #672. Local owner-only domain operations, no provider admission, remote
calls, dispatch, deployment or credential change. All state remains in SQLite.
WorkspacePolicy defaults to three slots; no database row is created by a
dashboard read. Owner can set 1–100. All mutations serialize via the governance
lock and compare workspace version, append immutable WorkspaceEvent with actor,
owner epoch and evidence, and publish an EventEnvelope in the same transaction.
The first mutation initializes policy version 1 and commits version 2.

Select exactly one existing workflow instance whose subject is the demand's
record. No automatic selection of the latest instance, no implicit workflow
start, and no reassignment in v1. Request/proposal and external issue identities
remain independent. Dependencies are directed prerequisite edges, cycle checked
within a 10,000-edge budget; removal is a recorded deactivation, not deletion.
A prerequisite is complete only when its selected workflow has a successful
terminal transition for its current subject version. Changing the subject
invalidates that completion evidence. A request with no active selected
workflow, incomplete prerequisite or uncertain current execution is not ready.
Capacity override cannot bypass readiness or duplicate reservation checks.

Reserve requires a UUID and exact expected workspace version. Exact retries
return the original reservation, including after release. A changed intent
conflicts. One active reservation per request; capacity check and creation
serialize under SQLite. Owner may exceed capacity explicitly with a reason;
lowering limit below occupancy also requires an explicit reason. Release is a
separate recorded action with reason; it neither cancels external work nor
asserts any effect. Reservations never expire implicitly or release when a
GitHub issue closes. Owner recovery preserves occupied slots and history;
new owner must explicitly release them. No provider slot, lease, scheduler,
automatic assignment or guarantee of infrastructure admission is created.

Dashboard uses keyset pagination (up to 50 demands and repositories per call),
optional local repository filter, committed milestones (no fabricated percent),
stale/conflict observation indicators, incomplete dependency IDs, capacity and
active reservation references. Issue summaries per demand are bounded and
flag truncation. The default candidate order is stable creation ID; there
is no automated fairness scheduler in this milestone. The owner may choose
which ready request to reserve. No delegated dashboard access is exposed yet.
Shared services are the future MCP/manual contracts (#673/#691); live browser
updates and advanced monitor are #674. No OCPP routes or behavior changed.
