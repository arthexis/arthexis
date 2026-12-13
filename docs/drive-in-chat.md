# Drive in Chat: local handoff ledger

The first governed domain slice (#764) persists a Drive for an explicit story,
product and workflow association, then immutable attempts and checkpoints.
The local service is not a registered live MCP provider, model runner, scheduler,
or authorization to change source, release, deploy, or spend.

- `preview` derives the context from current product/story revisions and the
  story's reviewed workflow link. `prepare` requires the exact context digest
  and expected attempt sequence; it returns a compact locator prompt.
- `record_checkpoint` validates the current pins, expiry and authenticated
  owner epoch, resolves scoped native evidence references, and appends a
  model-reported summary. Evidence existence is not verification. A checkpoint
  never accepts a story, changes a gate, or transitions its workflow.
- `inspect` and paginated `history` retain context and reports independently of
  any conversation; actual chat state is unknown.
- `abandon` explicitly closes an unresolved local handoff, including stale
  handoffs or ones from a previous owner epoch. It is not cancellation of
  external work or release of a capacity reservation.
- Command replays return historical receipts, not fresh authorization.
  Owner governance serializes these local changes. No external calls occur in
  the transaction.

The v1 bootstrap pins catalog and declaration digests, not verified artifact
baselines, executable gate sets, or resource policies. Those real bindings,
workspace conflict exclusion, authorization for work, controlled workflow
transitions, typed MCP/Admin adapters, and the ChatGPT launch/clipboard
integration remain subsequent slices. A handoff with changed pins must be
inspected and explicitly resolved before starting another attempt.
