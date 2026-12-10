# EH-02B — typed fixture actions and durable reconciliation

Issue #670. This increment is exclusively simulated; no network, subprocess,
external credential, provider registration or automatic worker. The closed
code-owned registry exposes versioned fixture.inspect (read) and fixture.apply
(simulated write), strict typed bounded inputs, provider identity and effect
class. Future interfaces must call the same domain services. No dynamic tool
or executable name in configuration. No real provider can be selected.

An owner explicitly previews and queues one action per active sequential
wait occurrence. The digest binds exact action, version, effect, inputs,
provider, workflow revision/occurrence, subject version and owner epoch.
A UUID identifies queue intent; identical retry returns the existing
execution; changed intent is rejected. Invocation UUID is immutable and
persisted before admission. No delegated execution is allowed yet.
The initial action attachment is explicit on a wait, not an automatic
action node. It never advances the workflow. A pending or uncertain action
blocks transition; a terminal receipt becomes part of the next transition
preview. A failed/cancelled fixture is not success.

State: queued -> claimed -> dispatching -> succeeded/failed or uncertain.
A pre-delivery claim expires after 60 seconds; only an expired claim may be
reclaimed with an incremented fence. Admission checks the fence, lease,
version, owner epoch and current workflow/subject digest under the existing
governance lock, then commits possible delivery before any fixture call.
Dispatch rejects an enclosing transaction. A crash before admission leaves
a reclaimable pre-delivery claim. A crash after admission, including before
the simulated effect, leaves possible delivery: never automatically replay.
The fixture ledger uses a separate transaction and unique invocation UUID.
Observation reads the ledger only. A valid receipt matches invocation,
provider, action/version, digest, fence and typed deterministic result.
Missing, mismatched or unavailable evidence is uncertain. Cancellation
before admission is terminal; after admission it is uncertain until
verified. A stale worker cannot dispatch with an older fence. A previously
admitted action is not undone by revocation or cancellation. Recovery by
the current owner may reconcile or cancel older intents, not dispatch them.

State, append-only execution evidence, existing EventEnvelope notification
and governance audit commit together; no broker call on the mutation path.
Separate simulated receipt persistence deliberately exercises the uncertain
boundary. It is not proof of real external exactly-once execution or
independent provider admission. No procedural slot or external reservation
is acquired. Future real providers need separately reviewed contracts.
Owner-only services include catalog, preview, queue, claim, dispatch,
inspect, reconcile and cancel. Manual/MCP adapters and trusted principal
binding remain #673/#691; no endpoint or live activation.

Additive migration only; preserve accepted history. Default tests use
disposable SQLite and fixtures, no provider credentials or external effects.

The fixture adapter independently requires a committed possible-delivery event and matching fence, and reads the stored immutable intent instead of caller-mutated model values. Boolean fence/version evidence is rejected.
