# External workflow observations (P0, #755)

ExternalExecution binds a provider/node/task to a committed wait occurrence and a
repository explicitly associated through a current strategic link set. It does
not create ActionIntent, Execution, FixtureReceipt, provider grants or workflow
transitions. A retry is a new provider task identity. An individual failure
does not abandon the initiative. Use the workflow monitor to preview and confirm
owner-attested normalized JSON. The existing workflow-detail MCP operation reads
the same projection; its browser transport observes committed SQL, not a live
AgentOps connection.

Schema v1: exact keys shown in tests/apps/workflows/test_external_observations.py.
Provider gway-agentops, provenance owner-attested-agentops-v1. The repository ID
is the GitHub repository numeric identity from the inventory, not a pull ID.
captured_at is the actual observation time; source_time is the provider's
last-update timestamp. The freshness window is five minutes from capture.
Unreachable/unknown/conflicting capture has no source state, metrics or receipt;
the previous known state remains visible. A terminal receipt remains historical
even when its observation is stale. No raw logs, paths, or arbitrary messages.
Use enumerated diagnostic codes; owner diagnosis is not a provider claim.

A repeated identical document replays its immutable receipt, older/conflicting
captures are rejected, and terminal producer facts cannot regress. The
projection is bounded (16 bindings, 256 observations per binding, latest eight
history entries). It never estimates percent complete. New bindings require
a current reviewed repository + workflow association; repository stays disabled.

No authenticated background poller or write MCP operation is enabled in P0.
A separate follow-up must establish a scoped authenticated read-only adapter,
bounded collection, producer timestamp/receipt verification, and generation
migration mapping. Until then native generation export fails closed on populated
external observation tables rather than dropping them. Ordinary SQLite
migrations retain records. No automatic dispatch, retry, merge or TV deployment.


For a real AgentOps compute task, obtain task_status using the existing
authenticated read-only GWay tool outside Arthexis, then call
`normalize_task_status(status=..., node=..., task_id=..., repository_id=...,
repository=..., captured_at=...)`. The helper verifies task/repository identity,
producer receipt hash using the AgentOps encoding, cleanup evidence, and
timestamps, and discards all non-allowlisted fields. It is not an authentication
mechanism: the owner confirms provenance and the normalized document before
import. Failed/cancelled tasks may lack a process exit code (e.g. preflight).
An old unavailable capture is stale too, while its availability remains in history.


## Failed attempts and recovery

The monitor derives a separate operational state from external evidence: blocked,
ready_for_retry, in_progress, unknown, verified_success, or waiting. The committed
workflow remains active at the same occurrence; no new graph edge or fake
transition is manufactured. A failed attempt is counted once using its first
terminal failure receipt and cause, not each repeat observation. Cause counts and
correction history are exposed in the existing workflow detail projection.
A correction is an immutable owner-reviewed record (category and optional
commit/issue reference); it neither edits the failure nor launches a task.
Non-failure routing is fenced until unresolved failures are reviewed and a
distinct successful retry explicitly linked to the correction has a source time
after the correction. Set optional `retry_of` in the observation document (the
numeric recovery ID, not the failed execution ID); the normalizer supports it.
A retry that fails has its own failure and correction, and its eventual
successful successor satisfies the full chain. An unrelated success cannot
clear the original failure. A cancelled attempt can be reviewed and retried through the same mechanism,
but is counted separately from failures and excluded from failure cause metrics.
The history records the elapsed seconds from the producer terminal timestamp to
the correction review. It is not a measure of the time spent fixing code. Unresolved or stale ongoing attempts cannot advance.
Explicit terminal failure routes remain available. The first failure cause is
historical, not silently rewritten if a later observation adds a diagnosis.


## Resource admission

AgentOps is the durable queue owner. Submission returns a task identity instead
of holding the workflow request open. Its existing worker polls admission
resources every five seconds and proceeds automatically once allowed; no new
submission, failure recovery, or operator approval is needed during that wait.
Arthexis distinguishes queued and waiting_resources from active work, displays
the allowlisted pressure reason, and does not count either state as a failure.
A stale observation is unknown, not an assertion of live availability.
The producer's existing bounded end-to-end task deadline is unchanged.
This change does not introduce a second scheduler or authenticate live refresh.

## Owner-bound refresh contract (#814, not active)

An existing current-owner task binding can produce one due, read-only
`agentops.task_status` intent (60-second cadence, 15-second pinned SSH read timeout,
bounded exponential outage backoff up to 300 seconds). The current wait
occurrence, repository association, owner epoch and observation tail are
rechecked. The consumer only accepts an independently resolved, owned
gateway receipt through the existing trusted owner-bound relay. It validates exact identity, bounds and timestamps, and reuses
the existing immutable observation ledger and terminal receipt validation.
Gateway provenance cannot be supplied through the manual preview/import path.
Terminal observations stop polling; repeated receipt IDs cannot rewrite
history. The existing observation budget remains authoritative.

The paired GWay Remote #1092 relay obtains the due binding under existing
owner association, uses the exact read-only task_status route, and enriches
only the existing execute-admitted observation append. Public callers pass
only an execution ID, never a task ID or receipt. Automatic triggering and
live acceptance are not established by source changes. The intent itself
neither schedules nor performs I/O.
No new credentials, scheduler, provider registration or live data mutation.


## Autonomous delivery continuation (#814)

The existing `workflow.external.observed` SQL outbox event is a **hint**,
not a provider observation or authorization. The private `event_hint` adapter
resolves a persisted event under a current authenticated owner, validates its
exact producer, type, payload, instance and tail sequence, and emits only
`execution_id` and `expected_tail` if due. A terminal, superseded or early
event emits nothing. Existing `due_hints` planning scans one page of at most
four current owner-bound gway-001 executions; advance the cursor by examined
ID (including terminal and not-due entries) and restart at zero on the next
existing lifecycle pass. All candidates recheck the same strategic links,
wait occurrence, cadence and immutable tail. A conflict denies delivery.
Neither helper schedules, sends, publishes, claims or appends anything.

The current SQL outbox/Celery dispatcher transports event IDs and has no
authenticated GWay principal. The existing owner-local GitHub collector has
repository/runtime collection authority, not the verified dual-scope
Watchtower observation relay admission. Do not use a database owner object,
a collector credential, a Feed publisher or an event payload to manufacture
that admission. The paired private GWay hint adapter requires a currently
verified read+execute credential and rechecks the tail before the source
read. No public MCP operation, new scheduler, credential, grant or live
automatic consumer is introduced. Wiring an autonomous consumer is blocked
until an existing permitted lifecycle context is independently established.
One-shot refresh remains production-accepted and unaffected.


### Owner-authorized machine delivery

The owner approved the scoped existing collector policy. Use the already
installed `arthexis-catalog-sync.timer` on gway-001 (service account arthe)
and existing pinned SSH connection to ABB (ubuntu with existing sudo access
to arthexis). No new key, bearer, listener, sudo rule, provider registration,
timer or generic execution permission is needed. This route does **not**
claim a Watchtower OAuth principal. The collector runs the fixed GWay
installed-source `collector_receipt` helper locally. It verifies host/user,
installed provider registration and the exact live read-only task_status
declaration in one bounded session. The receiver's private
`observation_collect` management command checks ABB service-user boundary,
explicit configured owner/epoch, unique active GWay association, current
binding and tail. The association ID/version are fenced again during append.
Owner flags identify the authorization anchor, not the authenticated caller.

Trust model: the existing pinned SSH and sudo/OS trust boundary is the
machine admission; trusted OS shell/service-account operators are already
inside that boundary. This does not assert SSH peer attribution against an
arbitrary operator who already controls those accounts. No public request can
supply a collector receipt or claim its provenance. The persisted
`collector-owned-agentops-v1` provenance distinguishes this route from
`gateway-owned-agentops-v1`; the dedicated local governance audit
`workflow.external.collect` records the actual local UID and owner anchor.
Both routes share producer receipt verification, immutable append,
freshness, backoff and terminal suppression. Historical digests are unchanged.

The existing collector lock serializes one bounded page (up to four bindings)
per scheduled cycle, with an atomic non-authoritative scan cursor in its
existing private state directory. Stale hints are re-planned immediately
before a read, lost append acknowledgments are not blindly retried, and
later cycles re-plan the current tail. The existing collector configuration
must explicitly opt in with `ARTHEXIS_OBSERVATION_DELIVERY_ENABLED=1`; default
is disabled. No activation or installation is included in source acceptance.
Previously documented HTTP dual-scope requirements remain unchanged for the
interactive relay; the separately authorized private OS route does not use
or reconstruct an operator bearer.
