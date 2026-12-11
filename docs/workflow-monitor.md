# EH-04B — durable live workflow monitor

Issue #674. Read-only owner workspace route and independent Channels browser
route. No new migration, worker, provider, GWay scope, OCPP path, mutation
or automatic execution. Existing OCPP websocket route and consumer unchanged.

Open /admin/workspace/workflow/<instance_id>/ from a selected workspace workflow.
The initial HTML includes committed state and keyboard-accessible text tables.
The SVG diagram is a deterministic layered layout of the pinned sequential
graph, with current/visited nodes and named route text alternative. No guard
values, subject field values, approval digests or execution parameters are
included. User-defined identifiers are rendered as text, never HTML.
The owner can share the existing redacted workflow context.

SQL remains authoritative: snapshot checks pinned graph digest and subject
schema, contiguous transition sequence and committed routes, and latest
execution-event sequence/state. Workflow and each execution have independent
aggregate sequences. The cursor is a SHA-256 comparison fingerprint of the
bounded redacted snapshot, not authorization. Read service uses a consistent
SQLite transaction, rechecks designated owner and optionally the subscription
epoch, and does not acquire a write lock or add an audit row every heartbeat.
No inference of progress from timers, queued events or provider status.

A browser sends a bounded sync request over its instance-scoped websocket
every 750 ms, with cursor and local request sequence. An unchanged reply
contains only request ID and cursor; changed replies replace the complete
bounded projection, including durable history. No dependence on channel-layer
group delivery, broker availability, or global event IDs. Missed responses,
duplicates, old cursors and reconnects recover from SQL; no client event
application or speculative increments. One request in flight; stale display
on timeout/disconnect, bounded reconnect backoff. The browser rejects wrong
instance, revision, epoch, regressing sequences and mismatched request IDs.
The browser cannot invoke any mutation. This is a pull-over-WebSocket live
projection, not unsolicited broadcast; efficient push hints may be added
later without altering the ledger or correctness.

Only the monitor route requires an exact same-host browser Origin, allowed
Host and existing revocable Django database session. No bearer or query
identity. On every sync reload the session from DB, verify authenticated
user and designated owner with the original ownership epoch. Logout, owner
recovery or demotion closes the socket; no protected projection is returned.
An expired or corrupted projection becomes unavailable, never guessed.
Other session engines are intentionally not supported by this initial route.
An ordinary owner HTTP refresh remains available if websocket unavailable.
MCP parity #691 must expose the same read snapshot service using a separately
approved principal binding; do not add live tools or registrations here.

Acceptance tests cover two authorized clients, reconnect with old cursor,
duplicate syncs, subject changes, execution state, origin and revocation,
ledger inconsistency, no writes on reads and escaped/manual text. The
provisional healthy local p95 commit-to-browser target is <=2 seconds.
The source-owned Channels communicator benchmark measures commit-to-message,
including simulated browser cadence; it does not measure DOM painting or
deployed network latency. Real browser timing remains an explicit acceptance
gate; no deployment to measure it.

Origin scheme must match the ASGI websocket scheme as well as Host; a future TLS proxy must convey the trusted scheme correctly. Execution history count must agree with its terminal sequence. Browser recovery rejects missing execution identities and clears the projection on epoch/identity mismatch; back-forward cache restoration reloads rather than showing an inactive socket as live.
