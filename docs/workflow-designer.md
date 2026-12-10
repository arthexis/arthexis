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

The /workspace/designer/ index and per-definition editor provide graphical
node selection, add/replace/remove node, set start, JSON round-trip, safe
canonical JSON/YAML import, independently versioned coordinates, zoom and
scroll/pan, keyboard buttons, text alternative, semantic revision diff,
review/publication and offline simulation. All writes are CSRF-protected,
owner-only shared service operations. Layout CAS binds graph digest and
layout version, not the semantic draft version. Layout-only changes never
alter execution digest or review. Published revision history is retained.
The initial visual editor uses JSON node properties for advanced branches
and guards; it is not a free-form drag-and-drop BPMN editor.

Important remaining scope: advanced v2 is simulation-only and explicitly
rejected by the existing v1 execution start service. Durable live parallel
token transitions, live instance projection, per-token effect admission,
concurrent join/cancellation and recovery integration remain to be completed
before full #679 acceptance. Existing v1 engine and OCPP/GWay behavior
unchanged. No deployment, provider activation or production migration.
Full manual/MCP parity #691 remains required; shared domain services are
the future adapter contract.
