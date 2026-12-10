# EH-02A — persistent sequential workflows

Issue #669. Internal domain services only; no deployment, provider connection,
action dispatch, web endpoints or MCP activation. Future manual and MCP
adapters share these services (#673, #691). The initial owner-only admission
uses #683 and does not create delegated workflow capabilities.

A workflow definition is a draft with a CAS version. Review binds the exact
canonical JSON digest and current owner epoch; publication produces an
immutable numbered graph revision pinned to a published configuration
subject schema (definition key + revision). Editing invalidates review.
Recovery invalidates approval through the epoch check. Existing instances
remain pinned; there is no in-place migration.

Example (YAML interchange via configuration codec):

```yaml
schema_version: 1
subject: {definition: work, revision: 1}
start: review
steps:
  review:
    kind: decision
    edges:
      approve: {target: wait, guard: {field: ready, equals: true}}
      reject: {target: failed}
  wait:
    kind: wait
    edges:
      continue: {target: done}
  done: {kind: terminal, result: success}
  failed: {kind: terminal, result: failure}
```

One active step; named outcomes are explicit, never inferred. Guards are
typed scalar equality on the current subject, with missing fields failing
closed. All nodes must be reachable, edges valid, terminal paths finite;
cycles, parallelism, subflows and action nodes are rejected in this v1.
A wait is durable and only advances on an explicit admitted command; no
worker or timer runs. A terminal cannot reopen. A cancelled terminal may
be reached only by a declared edge. No arbitrary code, expressions or SQL.

Start uses exact subject schema and version. Transition preview binds
instance version, pinned graph digest, subject version, source, outcome,
target and owner epoch/identity. A digest is not a bearer credential or
proof of approval: the authenticated owner must explicitly invoke the
transition. Preview has no workflow effect, but is recorded in governance
audit. Every command uses a UUID; exact retries return the original receipt,
not current state; changed intent or stale revision is rejected. Recovery
invalidates old approval previews. All state changes serialize through
the governance SQLite transaction, with CAS for instance state; immutable
transition history and existing EventEnvelope outbox intent commit together.
Event payloads contain only instance ID and sequence. No broker call on the
transition path; existing outbox machinery is reused. No automatic dispatch,
provider admission or OCPP changes.

Inspect returns the graph, current state and ordered history for a future
visual monitor. Internal trusted callers must not expose ORM objects or
accept caller-supplied actor identities. #670 owns typed action dispatch,
execution/receipt reconciliation and uncertainty; #679 owns advanced graph
semantics, bounded loops, fork/join tokens and pinned subflows. The future
delegated admission and approval separation must use explicit operation
registration and exact task scope; no delegated approval is enabled here.

Additive migration creates only workflow tables. No seed, existing data
rewrite, production migration or deployment. Preserve history if disabling
the feature after acceptance.

The concurrency regression uses independent connections against a disposable file-backed SQLite database: two commands compete for the same approval, only one commits, and retrying its UUID returns the original receipt.
