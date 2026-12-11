# EH-04A — portable context, MCP and agent skills

Issue #673. This is an unregistered read-first foundation, not a live MCP
server. Arthexis continues to use GWay for installed MCP transport,
authentication and provider admission. No changes to provider manifests,
OAuth scopes, relay, OCPP or deployment. The JSON-RPC message-level fixture
supports initialize, ping, tools/list and tools/call. Only explicit fixed
read-only tools exist. The test harness supplies a trusted local principal
out of band; each invocation rechecks the designated active owner, namespace
and owner epoch in the governance transaction. No actor, grant, role or
credentials may come from tool arguments. Local privileged operators remain
outside the isolation claim. Before registration, separately review actual
GWay trusted principal binding, transport, exact source revision, scoped
admission and replay handling; do not infer availability from declarations.

Context v1 is portable canonical JSON: namespace UUID, owner epoch, kind and local stable
ID, issued/expiry UTC timestamps (five minutes), allowlisted structural
snapshot, exact skill pin and SHA-256 checksum. UUID is created with the
owner singleton (additive migration for existing owner); remains stable on
recovery. It is a local locator namespace, NOT proof of federated instance
identity or ownership. Clones may share it; #688 must explicitly distinguish
cloning and recovery before federation. No hostnames, URLs, credentials,
account identities, record values, draft graphs, issue titles, arbitrary
metadata, action parameters or approvals are exported. The digest is not a
signature. Context comparison is owner-authorized, local-only and reports
current, stale, expired, foreign or unavailable; never imports supplied
state or authorizes operations. Current means the allowlisted snapshot
matches, not that hidden fields, all linked evidence, or an external system
are unchanged. Bounded ID lists are explicitly truncated. Read operations
write only existing governance audit, never business state or external effects.

Manual /admin/workspace/ links export the workspace, demand, record, selected
workflow, issue and repository contexts as JSON attachments. The generic
authenticated context route supports configuration and execution locators
too; future significant screens should link to the same shared service.
No agent-specific URL or automatic transmission. User chooses how to share.
The fixture MCP tools use exactly the same export/check service, plus
reviewed skill catalog and exact-version retrieval. Skill v1 is declarative,
code-owned and immutable by release contract; changed content requires a new
version, retain historical versions. No dynamic skill execution, import,
credential handling or installation. The snapshot is deliberately metadata-only.

Full MCP parity #691 remains mandatory: add typed mutation adapters and
manual paths using shared domain services, not generic ORM/shell or a
parallel execution path. This read-first milestone does not claim parity,
provider activation, complete wire-level MCP conformance or federation.
No live registration or deployment. Source-owned isolated tests only.

Owner recovery makes existing envelopes stale even if their redacted state has not changed. Issue metadata includes conflict and freshness, and workflow snapshots include bounded execution state/version evidence. These are local observations, not external assertions.

The fixture requires initialize followed by notifications/initialized before tool discovery or invocation; repeated initialize is rejected. Notifications do not execute tools or emit responses. Fixture principal identifiers must be bounded portable integers and the namespace an exact UUID.
