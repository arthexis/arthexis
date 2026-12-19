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

### Continue and reconcile (Drive extension)

The v1 report and handoff schemas are unchanged. Use
`arthexis_drive_release_train_checkpoint` to save the usual v1 report with
the exact inspection ID and digest in a separate immutable, scoped record.
Use `arthexis_drive_release_train_checkpoint_reference` to inspect it later.
The reference is historical evidence, not a current acceptance verdict.

Use `arthexis_drive_release_train_refresh` to request scoped collection
through the existing GitHub work collector. A native merge is observed only
from the exact merged pull identity and frozen head, with a real merge SHA
(not GitHub's synthetic open-PR merge commit). Older merged projections
without that SHA need refresh; a changed base after merging does not imply
that the frozen base was used.

The context's per-component next step distinguishes native merge admission,
dependency checks, reconciliation and runtime verification. An admitted
external operation can be correlated using
`arthexis_drive_release_train_track_effect`. A merge uses the frozen head
with empty target/request ID. A deployment uses the actual merged revision,
native target and request ID. No call dispatches either operation. Use the
existing GitHub exact-head merge and GWay release mechanisms independently
under their existing authorization; reconcile rather than dispatch again
when the outcome is unknown.

`arthexis_drive_release_train_reconcile` reads the native GitHub projection
or existing imported terminal deployment receipt, matching exact identities.
No receipt or expired source observation means reconciliation is required;
a terminal failed receipt is not a grant to retry. A successful deployment
receipt is historical and never proves current runtime activation. Targets
or providers not covered by the existing collector remain unverified. The
release train introduces no new deployment executor, permission or runtime
activation proof.

### Explicit activation targets and native merge intent

Manifest schema 2 adds an ordered, canonicalized list of activation targets to
each component. An activation dependency requires a nonempty target list on
its provider. Existing schema 1 manifests remain valid but cannot infer
activation from unspecified destinations. The existing scheduled catalog
collector now imports fresh runtime observations for AgentOps on gway-001
(active CLI and provider entrypoint, no agent invocation), GWay Remote on
gway-001 (pinned MCP service process and authenticated loopback initialization),
GWay Remote on Watchtower (both pinned gateway/link processes, active private
bridge, local OAuth discovery and native gateway HTTP 405), and Arthexis on
ocpp-abb-1 (pinned process, listener and application health). Watchtower is
observed via the existing host-key-checked operator SSH route without sudo.
The collector uses its existing SSH route and confirmed local owner import.
A missing, stale, conflicting, rolled-back or unknown observation is not
activation evidence; every declared destination must match the native merged
revision. Unsupported targets remain unverified. A Watchtower observation
never substitutes for gway-001 or an authenticated end-to-end tool call.
An observed active AgentOps entrypoint is not proof of a running assignment or
of end-to-end provider compatibility. No extra privileges or services.

For a bound Drive context with fresh source evidence and satisfied dependencies,
`arthexis_drive_release_train_prepare_merge` atomically records a merge intent
and returns the exact repository, pull number, head and expected base. The
caller must independently verify native GitHub admission, including live
required checks, exact base, review rules and mergeability, and use the
existing authorized exact-head merge operation. An intent is not authority
and no external write is executed by Arthexis. A repeated intent returns
reconciliation only, including after a new handoff. A lost outcome is never
automatically resubmitted. Ordinary deployment workflows remain responsible
for installation. Track their existing receipt IDs and reconcile; the
collector does not trigger deployment. Where an ordinary deployment is
unavailable, the release remains blocked rather than dispatching an extra one.

### Owner-bound ReleaseTrain setup in Chat

The same native owner operations are available through the fixed Arthexis
provider. Use `arthexis_drive_release_train_declare` with a canonical command
UUID and the manifest document. It freezes a plan and returns the exact digest;
it never checks CI, authorizes execution, or performs a deployment.
`arthexis_drive_release_train_describe` reads the immutable plan and latest
historical inspection digest. `arthexis_drive_release_train_binding_preview`
returns the current reviewed story link-set identity and existing binding, if
any. Use the exact returned IDs and digest with the existing bind operation.
Binding changes the Drive context and requires a current handoff.

`arthexis_drive_release_train_inspect` takes the train key, expected manifest
digest and the existing closed array of check observations. It uses the same
owner-imported inspection ledger as Admin; identical assessments reuse the
same immutable receipt. A reported-green inspection is not native admission:
the caller still verifies live required checks, base, head, reviews and
mergeability at the existing native merge boundary. A stale or changed check
cannot authorize a merge. No provider grants, source writes, external effects,
or execution authorization are introduced by these four operations.
