# EH-03A — federated demand intake (fixtures only)

Issue #671. Static apps.demand; no GitHub client, HTTP route, live webhook,
credential, automatic polling, outbound mutation or deployment. The fixture
provider identifier is github-fixture-v1, deliberately separate from future
live identities. No issue body, comments, contact data or credentials imported.

Explicit owner registration uses a stable repository ID and display name.
Stable issue IDs survive rename and a newer observed transfer to another
registered repository. Unknown/unregistered repository input is denied. A
transfer does not move local demand or confer new scope. Repository and issue
projections are observations; local proposal/request identity and typed record
are independent. Many-to-many issue links never close GitHub issues, alter
local record values, promote proposals or advance workflows. All operations
use the owner-governance service; delegated demand access and UI/MCP adapters
are future milestones (#672, #673, #691).

The fixture inbox verifies HMAC-SHA256 over a bounded strict JSON envelope
containing delivery UUID and issue data. The key is supplied only by a trusted
test adapter and is not persisted. This is a signed fixture contract, not
GitHub's production webhook signature/identity protocol. Exact duplicate
delivery returns the prior durable receipt; reuse with different bytes is a
conflict. Projection and receipt commit together. An older remote update
is retained as evidence without replacing the current projection; different
content at equal updated_at sets a conflict; a newer observation resolves it.
Titles are inert text, not agent instructions. No automated action follows.

Bounded polling accepts only the closed in-memory FixtureSource, up to eight
pages of fifty issues. Page failures (rate-limited, unavailable, incomplete)
preserve already observed data and mark repository freshness degraded.
A bounded incomplete run exposes its next cursor for diagnostics; the next
run begins at page zero, not at an unverified continuation. No claim of
complete live snapshot pagination. Missing issues, even in a complete
fixture snapshot, are stale rather than deleted/closed. A complete generation
marks only its observed issues fresh; conflict and disabled scope stay stale.
Webhooks do not certify a complete repository snapshot. Disabling scope stops
ingestion and preserves prior evidence. No automatic re-enrollment.

All projection writes, immutable observations, inbox receipts and poll
receipts are local transactions with governance audit. The owner reads a
bounded projection with explicit status, timestamps, conflict and stale flags.
Historical data stays visible to the owner after scope disable; it is not
proof of current remote access. Future live integration must separately
review source authentication, secret custody, webhook identity binding,
incremental cursor/reconciliation semantics, retention and provider permission.
No public endpoint or remote action exists in this increment.

Additive migration only. Tests use fixture IDs and isolated databases.

The provisional freshness window is fifteen minutes after the complete poll and individual observation; expiration is computed on reads, not by a worker. Observation/link/creation events persist atomically using EventEnvelope (only local IDs in payloads). No raw titles are broadcast.

Repeated issue IDs or older observations in a poll prevent a complete status. Duplicate webhook content does not refresh poll observation timestamps. Conflicting repository-local issue numbers are rejected atomically rather than merging distinct identities.
