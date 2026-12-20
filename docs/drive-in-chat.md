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
transitions and live MCP acceptance remain subsequent slices. A handoff with changed pins must be
inspected and explicitly resolved before starting another attempt.


## Typed fixture operations

`DriveFixtureProvider` uses the existing trusted fixture principal and current
owner epoch/namespace; it is explicitly unregistered. Its seven closed input
and result contracts are preview, prepare, context, checkpoint, inspect,
history and abandon. These call the same local domain service; no new approval
system or execution grant is introduced. The context operation retrieves the
pinned product, story, criteria, constraints, workflow stage and previous
checkpoint from canonical storage. The locator is not an authentication token.
A replacement fixture session can resume without a previous transcript.
History is bounded to three attempts per call at the fixture boundary.

The catalog reports shared manual coverage for the seven Drive operations. Do not expose
the fixture as a network endpoint; a real driver must establish trusted
principal binding and owner-directed scope using the existing authority model.

## Owner Admin and navigation

Strategic story rows link to Drive in Chat. Select an eligible explicitly
linked current product and workflow, prepare the durable handoff, then use
Drive in Chat to request clipboard copy and open a blank ChatGPT tab in the
same gesture. Manual Copy prompt and Open chat remain available. The browser
does not confirm tab creation or message submission. Paste and submit manually.
No undocumented prefill URL, transcript import, or inference API is used.

Inspect displays immutable attempt history, current/stale and missing-checkpoint
state. Continue returns to current story selection; preparation still requires
the exact preview digest and sequence. The manual Drive operations page exposes
all seven typed operations through the shared dispatcher, including abandon,
without adding a separate approval step. Checkpoint results contain an exact
Admin inspect path (relative to the authenticated Arthexis origin) and a
copyable continuation prompt. Neither is execution authority.

Live MCP registration and actual desktop/mobile Plus acceptance remain pending.

## First product pilot

The reusable example graph in
`docs/examples/software-development-workflow.json` covers design,
implementation, refinement, exact-head CI/review, release planning,
deployment observation, health review and recovery. It is a configurable
manual decision/wait graph, not a deployment executor or a gate evaluator.
The disposable self-host acceptance creates Arthexis as an ordinary product,
links its story to a published revision, checkpoints design, explicitly
transitions using the existing owner-governed workflow service, and resumes
implementation under the same Drive with the previous checkpoint intact.
The deployment stages do not grant deployment authority. Native release
evidence, actual gate and resource policy pins, and a second live product
pilot remain to be integrated.

## GWay owner-bound provider candidate

The fixed `manage.py drive_provider` stdio entrypoint implements the seven
Drive tools. Static discovery does not require a principal or read the database.
Every tool invocation requires the relay-provided GWAY_PROVIDER_PRINCIPAL
(24 lowercase hex digits) and GWAY_PROVIDER_SCOPE (read/execute); writes require
execute. Existing ExternalAccount association (provider gway-remote, exact
subject) must be active in the current owner epoch. Governance serializes the
association check and shared domain call; caller-supplied identities are not
accepted. Account revocation and owner recovery invalidate access. No new
credential, grant or interactive approval is introduced.

This is an unregistered candidate. Companion GWay PR #1034 enables the
owner-bound source on both sides
before any live installation, bind the actual owner principal through existing
governance, and verify the exact manifest and deployment target. Never register
it as a legacy source. The fixed relay environment is trusted only at the
existing authenticated ingress, not as protection from authorized node shell
operators. No production account association is created by this PR.

## Canonical production database

Production Arthexis runs on ocpp-abb-1 under the private arthexis service
identity. The fixed, revision-pinned bridge uses /run/arthexis-drive.sock
and the existing relay account. The socket service checks Linux peer UID
and the active release revision; it admits only the seven typed Drive
operations and uses the same /var/lib/arthexis/db.sqlite3 as Admin. No
database copy, widened database mode, external listener or additional
credentials are required. The relay account is already trusted at the
node-operator boundary; the socket is not isolation from that account.
Only a valid current owner account association permits invocation.

GWay #1034 stages the socket units and the exact manifest with the existing
ABB application release after guarded migration and health acceptance.
The units are stopped with arthexis.service and reject activation-pending
or revision-mismatched requests. Live deployment, real principal association
and ChatGPT Plus acceptance remain separate from local tests.

## Drive an existing GitHub issue

Use the owner-only Drive operations page or the equivalent MCP operations:

1. Call `arthexis_drive_issue_lookup` with `locator` (a catalog-scoped
   GitHub issue URL or `owner/repo#number`). The repository must be the
   unique, non-retiring, non-archived canonical `github-inventory-v1`
   inventory-only row. It remains disabled for fixture polling; issue
   ingestion does not activate it or grant provider authority. A pending
   result queues an exact source read through the existing catalog collector;
   repeat lookup after capture. Closed and missing issues are not startable.
2. Call `arthexis_drive_issue_preview` with the locator and returned
   `source_digest`. Review the original issue body, candidate products,
   unresolved requirements and existing mapping.
3. Call `arthexis_drive_issue_start` with those same pins, reviewed
   `criteria` and `constraints` arrays, `product_revision_id` and
   `feature_id` (nullable for unambiguous/default mapping),
   `execution_mode: "automatic"` and a new nonzero `command_id` UUID.
   The result contains the ordinary Drive identity and current pins.
4. Inspect the Drive and resolve its current handoff using the existing
   context/checkpoint operations. The context contains exact source
   provenance; no issue body, handoff or checkpoint grants execution.

For the local CLI, invoke `manage.py issue_drive lookup|preview|start`
with the existing owner ID, epoch and `--confirm-local-operator`, supplying
the same JSON arguments on stdin. The web surface uses the same typed contracts.

The source cache expires after five minutes; lookup again to refresh.
A changed issue requires a new reviewed Story revision, not another Drive
or Workflow. Resolve any stale outstanding attempt before preparing a
new one. Ordinary catalog polling continues to exclude issue bodies.


## Bounded continuation advisory

`drive.inspect` includes an additive versioned `continuation` projection
derived from the pinned handoff and current local evidence. Its digest binds
the recommendation to the handoff and policy, and to the selected immutable
train manifest, inspection and component evidence when applicable. A stale,
expired, abandoned or blocked attempt requires review; a model checkpoint is
not acceptance. A resolved checkpoint requires a fresh authorized handoff.
For active train-bound attempts, the existing ReleaseTrain advisory prioritizes
uncertain-effect reconciliation, changed source, failure and missing evidence
before native admission. Observed activation suggests acceptance review, not
issue closure. An unbound issue suggests inspection of existing work before
implementation. The result does not acquire capacity, dispatch, merge, deploy,
retry or approve an effect. Native admission, independently verified runtime
acceptance and current owner authority remain mandatory.

### Historical ReleaseTrain reconciliation

A resolved ReleaseTrain checkpoint keeps its original report and inspection.
If an already-correlated native deployment receipt arrives after the handoff
expires or the source issue closes, call `arthexis_drive_release_train_reconcile`
with that exact Drive, attempt and handoff digest. The historical path requires
the original checkpoint evidence, current authenticated owner identity and epoch,
and matching immutable binding/inspection digests. It only projects the existing
effects and their receipts; no new attempt, checkpoint rewrite, current activation
claim, retry, merge, deployment or story acceptance is authorized. An unresolved
or abandoned attempt still requires the ordinary active-handoff checks.
