# EH-05B — controlled dispatch fixture adapters

Issue #676. Extend the existing typed workflow action registry and durable
Execution/ActionIntent/ExecutionEvent lifecycle, not a second scheduler.
fixture.github.dispatch and fixture.agentops.submit are closed simulations.
No actual GitHub Actions, AgentOps, GWay call, Codex process, deployment,
credential, remote reservation, provider activation, service or network route.

The explicit prepare service freezes a selected active wait workflow, local
request reservation, reviewed package and linked fresh scoped open issue and
PR from the same repository. Exact issue ID/number, repository ID, PR ID,
head/base SHA, canonical frozen UTC and fixture destination are persisted in
typed inputs; digest binds the current package review, issue observation,
reservation, occurrence and owner epoch. Frozen time must be within 15 minutes.
Prepare is not approval; existing execution preview/queue/claim/dispatch
still require exact owner authorization. Fresh evidence is rechecked before
possible delivery, including on direct generic registry calls. This first
slice conservatively requires reviewed green package evidence before dispatch;
no implicit scheduling, native policy bypass, or independent work queue.

The simulated provider ledger has separate fixed destination policies:
GitHub native fixture runner or denied destination; AgentOps Watchtower-
coordinated, node-owner or denied destinations. Mode is selected by the
fixture destination policy, not a caller-provided override. These are distinct
fictional identities, not actual installed nodes or policy evidence. One
admitted active job per fixture destination, independent of the configurable
Arthexis workstream limit. Provider admission is serialized in its own local
transaction after durable possible-delivery; exact invocation, frozen
assignment identity and fence are checked. Duplicate admitted assignment is
denied even after terminal report. No automatic failover, TTL release,
retry or direct access to any real provider ledger. Fixture provider denial
has explicit terminal failure evidence; missing or invalid evidence stays
uncertain. Reconciliation reads only existing evidence.

Provider accepted/running are not terminal outcomes; only the trusted
source-owned fixture driver simulates later reports. Heartbeat is telemetry,
not workflow or functional progress. Local execution history records verified
receipt sequence, provider mode, admission and terminal evidence. Old,
missing, inconsistent or mismatched receipts never authorize replay.
Successful report never proves code merge, package acceptance, installation
or deployment. Workflow transition is blocked until terminal evidence;
owner must explicitly transition. Cancellation after possible delivery is
uncertain. Recovery may reconcile but cannot redispatch. Releasing procedural
capacity never releases provider capacity.

Additive fixture tables only. No actual provider admission claims; both
simulated ledgers share disposable SQLite during tests. Before live
integration, independently prove installed Watchtower/node-owned policy,
scope and exact native GitHub ref/admission semantics. Shared domain APIs
are intended for manual/MCP parity #691; no live tools or registration here.

The fixture provider ledger is bounded to 1024 reports per job; incomplete receipt sequences cannot establish a free provider slot. A repeated identical reconciliation does not append redundant execution evidence.

Admission verifies full terminal receipt history before releasing fixture capacity, failing closed on invalid history or a 1024-job verification budget. The issue projection must match its canonical observation digest before dispatch.

## Managed execution mode (Arthexis #791)

New AgentOps fixture assignments use action contract version 2 with an explicit
execution_mode=automatic. Version 1 remains readable for frozen historical
intents; it is not offered for new previews. The provider identity/deduplication
key is unchanged. This is a closed simulation, not a live AgentOps adapter.
The mode is not a grant: the owner, destination, review, lease and receipt
contracts remain authoritative. Any future live adapter must send the same
explicit field to the AgentOps MCP provider and preserve its security denials.
