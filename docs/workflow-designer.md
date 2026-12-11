# EH-07A — advanced graph designer and simulation foundation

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

Simulation runs deterministic round-robin branch scheduling, one explicit
choice per occurrence (e.g. fork:alpha/review), distinct loop occurrences,
fail-fast sibling cancellation and exactly one correlated join. Missing,
extra or invalid choices fail closed; no execution intents or provider
calls. Root and child cancellation are explicit via @cancel. All decisions
are simulated, not evidence of actual execution. Owner-admitted simulation
receipts bind revision, subject version, exact command and owner epoch;
same command cannot be reused for a different simulation. Replay reads
immutable committed results and verifies the result digest and pinned graph;
does not run the simulation again or require current subject values.
No raw record values are copied into receipts.

The /admin/workspace/designer/ index and per-definition editor provide graphical
node selection, add/replace/remove node, set start, JSON round-trip, safe
canonical JSON/YAML import, independently versioned coordinates, zoom and
scroll/pan, keyboard buttons, text alternative, semantic revision diff,
review/publication and offline simulation. All writes are CSRF-protected,
owner-only shared service operations. Layout CAS binds graph digest and
layout version, not the semantic draft version. Layout-only changes never
alter execution digest or review. Published revision history is retained.
The initial visual editor uses JSON node properties for advanced branches
and guards; it is not a free-form drag-and-drop BPMN editor.

Live v2 parents now use existing WorkflowInstance and Transition receipts, with immutable TokenGroup, ChildToken and GroupSettlement records. Open, settle, route and cancel are explicit owner preview/CAS commands. Each child is an existing pinned v1 workflow instance with its own occurrence and action intent; controlled remote and deployment dispatch are denied on managed children. Parent control nodes never dispatch; root wait nodes and managed child wait occurrences admit only local fixture actions. Root cancellation also drains its own unresolved effects. Atomic group settlement requires every token terminal; failure or cancellation drains siblings, cancelling only pre-delivery actions and waiting for reconciliation of possible delivery. No implicit effect or redispatch. Bounded loops create distinct child instances. Parent and child monitoring uses SQL projections over the existing Channels route; workspace excludes managed children from selection. No deployment, provider activation or production migration. Full manual/MCP parity #691 remains required; shared domain services are the future adapter contract.

Manual start and workflow command preview/confirmation use separate CSRF-protected POST routes; the existing read-only monitor socket remains unchanged. Portable workflow context includes redacted token metadata and a complete group fingerprint so child changes invalidate context even if the parent sequence is unchanged. No provider dispatch is exposed by the new browser controls.

Workspace prerequisite success requires valid advanced group evidence, and unresolved child delivery is visible as a procedural blocker. Channels reconnect tests cover child changes without a parent sequence increment. Explicit child cancellation outcomes propagate to the correlated join and drain remaining siblings.
