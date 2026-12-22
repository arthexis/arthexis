# EH-07A — archived designs and live graph validation

Issue #679. The same WorkflowDefinition/WorkflowRevision publication services
validate schema v1 sequential graphs and schema v2 structured advanced graphs.
Published v2 revisions pin child revision ID and digest with immutable FK
dependency rows; children must be published v1 graphs on the exact same
subject revision. No nested advanced subflows or arbitrary code. Outer DAG
validation uses the existing typed guard and reachability validator. Each
fork has two to four named branch tokens, a unique correlated join, and
no alternate entrance to that join. Join, loop and subworkflow nodes must
declare explicit success, failure and cancellation routes. Counted loops
have at most eight iterations. Expanded trace budget is 160 records.

Historical simulation receipts remain available for strategic evidence.
Verification checks the result digest, pinned graph, subject version and
absence of effects. A successful simulation cannot establish implementation
or publication. New simulations and replay have been removed.

Under #839, existing /workbench/workspace/designer/ links are read-only.
The owner can inspect saved drafts, layouts and published revision digests.
Authenticated POST requests with valid CSRF tokens return HTTP 410.
The editor, simulator, publication and start controls have been retired.
The underlying ledger and internal definition services support existing workflows.

Live v2 parents now use existing WorkflowInstance and Transition receipts, with immutable TokenGroup, ChildToken and GroupSettlement records. Open, settle, route and cancel are explicit owner preview/CAS commands. Each child is an existing pinned v1 workflow instance with its own occurrence and action intent; controlled remote and deployment dispatch are denied on managed children. Parent control nodes never dispatch; root wait nodes and managed child wait occurrences admit only local fixture actions. Root cancellation also drains its own unresolved effects. Atomic group settlement requires every token terminal; failure or cancellation drains siblings, cancelling only pre-delivery actions and waiting for reconciliation of possible delivery. No implicit effect or redispatch. Bounded loops create distinct child instances. Parent and child monitoring uses SQL projections over the existing Channels route; workspace excludes managed children from selection. No deployment, provider activation or production migration. Full manual/MCP parity #691 remains required; shared domain services are the future adapter contract.

Workflow command preview and confirmation use CSRF-protected POST routes; the existing read-only monitor socket remains unchanged. Portable workflow context includes redacted token metadata and a complete group fingerprint so child changes invalidate context even if the parent sequence is unchanged. No provider dispatch is exposed by the new browser controls.

Workspace prerequisite success requires valid advanced group evidence, and unresolved child delivery is visible as a procedural blocker. Channels reconnect tests cover child changes without a parent sequence increment. Explicit child cancellation outcomes propagate to the correlated join and drain remaining siblings.
