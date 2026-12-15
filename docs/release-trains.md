# ReleaseTrain

A ReleaseTrain is an owner-declared, immutable coordination manifest for
multiple PRs. It is distinct from a change package (accepted change lineage),
ProductRelease (declared artifacts) and deployment plan (installation
authority and observations). It introduces no executor, provider grants,
automatic approvals or distributed transaction.

## Initial scope

In owner administration, open **Demand → Release trains → ReleaseTrain
operations**. Freeze a manifest using a caller-generated command UUID. A
manifest contains the GitHub repository and pull IDs, PR number, full head
and base SHAs and dependencies requiring a merge or activation. Reordering
input components does not change the canonical topological order or digest.
Cycles, duplicates, ambiguous SHAs and unknown/retiring repositories are
rejected. The key is immutable; a changed plan needs a new train key.

Refresh the existing GitHub work catalog with its scoped collector, then
reconcile the train with a JSON array of owner-imported check observations.
An empty array inspects source membership alone. Evidence must be complete,
fresh (five minutes), exact-head and base-bound at observation time, include
all reported required checks and contain only successful check conclusions
to report green. This is not native branch protection, review approval,
mergeability or proof that the base was tested by the CI provider. No CI
evidence is synthesized from the compact work projection.

An inspection stores the exact manifest digest, source projection and cache
identity, normalized check evidence and dependency blockers. Identical
assessments reuse the existing immutable snapshot. A changed head or base,
missing/expired evidence or incomplete check coverage prevents a green
source assessment. Imported CI is explicitly owner-imported evidence; it
cannot authorize a merge. Historical snapshots remain readable but are not
freshness assertions. Activation prerequisites always remain unverified in
this increment; terminal deployment receipts alone do not prove current
runtime activation. The next action is advisory, not a dispatch.

## First package: #791

- [Manifest](examples/release-train-791.json)
- [Captured exact-head checks](examples/release-train-791-checks.json)

These are actual observed GitHub identities and checks captured on 2026-12-15
UTC, not simulated CI. They are historical examples, not a production database
seed and cannot be reused as fresh evidence after expiration. Use the
existing scoped work collector and a fresh owner check observation for a
new reconciliation. The provider must activate before Remote activates;
mixed versions otherwise reject new assignments. The three PRs remain
unmodified by this implementation. No deployment is authorized.

Subsequent increments should bind native merge/admission evidence and
exact activation/rollback receipts, expose a bounded Drive continuation,
and reuse the existing merge and deployment interfaces. Do not introduce
a second deployment engine, a bypass for missing evidence or automatic
retries of uncertain external effects.

## Drive integration boundary (next increment)

Reuse the current Drive story/product/workflow, handoff, checkpoint and
Continue/Inspect lifecycle. The current Drive v1 wire schema is closed;
do not add arbitrary new fields or reinterpret existing checkpoint evidence.

1. Add an explicit governed relationship from a strategic story revision to
   a frozen train. Bind the relationship and manifest digest to the existing
   context baseline, with a new versioned contract if needed. Resolve it
   server-side, not from a chat-provided key. Reject stale link or owner epoch.
2. Resolve the next bounded advisory step from current train inspection,
   using its exact manifest digest and immutable inspection identity. A
   historical green inspection is not current readiness. Reconcile source
   evidence before any external operation; a changed revision requires a
   newly frozen plan, never silently edit the current one.
3. Add scoped inspection evidence to checkpoint references through the
   existing typed link/evidence validation. A checkpoint remains a report,
   not proof of merge, deployment or completed quality gates.
4. Reuse exact-head GitHub merge, existing deployment admission and
   terminal-receipt reconciliation; distinguish an uncertain external
   effect from a definitively unstarted operation. Verify current runtime
   activation before downstream activation. Never retry an uncertain write
   simply because a Drive handoff expires.

Test old Drive v1 handoffs/checkpoints unchanged, wrong train/story/epoch,
stale manifest or observation, partial release and uncertainty recovery.
No AgentOps invocation, permission expansion or new release executor is
needed to prepare or inspect a train. Actual external effects remain
outside this MVP.

### Drive attachment

A governed owner may attach a frozen train to the current reviewed story
link set using `arthexis_drive_release_train_bind`. Supply the story revision,
link set, train key, expected manifest digest and command UUID. The binding
is immutable and enters the existing Drive baseline digest. Unbound Drive v1
handoffs are unchanged; prior handoffs for a newly bound story become stale.
A replacement reviewed link set requires a new explicit attachment.

Use `arthexis_drive_release_train_context` with the existing Drive locator
(drive ID, attempt ID and handoff digest). The train is resolved server-side,
not selected by the chat. It returns frozen component revisions, dependency
blockers, last inspection identity and freshly re-evaluated local source
projection/check evidence. It cannot grant execution authority. A historical
inspection is not a current CI or runtime receipt. Native merge, deployment,
scoped checkpoint evidence and uncertain-effect reconciliation remain
separate subsequent increments.
