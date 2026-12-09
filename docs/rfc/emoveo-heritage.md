# RFC: Arthexis — Emoveo Heritage

Status: EH-00 accepted in merged PR #666 (2c3e3cbe); sections 15–18 propose owner-first, lifecycle and schema-generation amendments  
Tracking: [Epic #665](https://github.com/arthexis/arthexis/issues/665)  
Date: 2026-12-09  
Baseline: Arthexis main at d5df979c32532ee063deccf7589473f046341e0e (2.0.15).

## 1. Purpose and scope

Evolve Arthexis into a federated, model-driven software development and operations platform: a persistent procedural workspace shared by humans, external AI agents and deterministic execution providers. Consolidate management across hundreds of repositories, not their source trees. Support human review and control, understandable automatic dispatch and repeatable infrastructure procedures. OCPP remains a supported domain, not the sole identity of the suite.

Emoveo is a conceptual reference for configurable fields, object types, workflows and instances, tokens (now sigils), commands, packages, environments and reports. This is an independent implementation on the modern Arthexis foundation. Do not copy private source, customer data, configuration, fixtures, release binaries, secrets or licensing material. Resolve ownership and provenance before any future reuse. No dependency on commercial PPM or Emoveo licenses or services is intended.

This RFC is documentation and planning only. It does not authorize runtime changes, deployment, provider connection, credential issuance, GitHub dispatch, migration, or enabling automation.

## 2. Existing architecture and invariants

Retain static Django app registration, model-first domain APIs and clone-local runtime. Follow [AGENTS.md](../../AGENTS.md), [PLAN.md](../../PLAN.md), [testing rules](../testing.md) and [event architecture](../events.md). Main currently uses Django 5.2, Channels, Celery, a SQL database, SigilRoot, Node/NodeLink, EventEnvelope and retained OCPP domain contracts. Reuse these ownership boundaries rather than introducing parallel models. No 1.x migration replay or in-place legacy database upgrade; explicit read-only reconciliation remains the only legacy import path.

GWay owns host provisioning, supervision, networking, TLS/DNS, hardware integration, delegated remote execution and its authorization/receipt boundary. Arthexis owns domain behavior and orchestration. Existing OCPP message handling, enrollment and authorization, fleet/status reports, typed charger operations, protocol correlation, tests and scheduling boundaries remain intact. No external integration, broker or dashboard failure may delay or invalidate a valid charger response. Do not revive disabled Watchtower or release workflows. No change to existing GWay scopes, secrets, services or rollout permissions is implied.

## 3. Authority and domain relationships

| Domain | Authoritative owner | Arthexis responsibility |
| --- | --- | --- |
| Source, issues, PRs, native reviews/checks | GitHub (initial provider) | References, projections, evidence and explicitly authorized mutations |
| Demand, structured fields, dependencies, priorities, approvals | Arthexis | Canonical business and procedural state |
| Package and change acceptance | Arthexis | Coordinate multiple PRs and deliverables, exact revision gates |
| Implementation job | AgentOps / selected provider | Request, track, reconcile receipt and link evidence |
| Inventory and host authority | GWay / approved Ansible inventory | Logical target catalog, desired and observed state; reconcile references |
| Deployment execution | Ansible through authorized GWay route | Preview, approval, sequencing, acceptance and receipt correlation |
| Workflow definitions, actions, configurations, audit | Arthexis | Versioned canonical records and controlled publication |
| AI reasoning | External chosen model | Supply context and governed capabilities; no embedded provider |

Demand Management: a Proposal represents an intake candidate, commonly linked to one or more GitHub issues; a Request represents governed work with a configurable type, fields, stages, approvals and acceptance criteria. A proposal may be promoted, rejected, deferred or decomposed. Requests may also originate independently of GitHub. Issue open/closed is not the workflow state. Keep links to immutable provider/repository/object identifiers, with display URLs as mutable metadata.

Change/Package Management: packages group changes needed by requests; package lines represent individual deliverables, commonly linked to pull requests. Proposals/issues and requests/PRs are useful PPM analogies but not forced one-to-one mappings. Support many-to-many relations across repositories and explicit dependencies. Package acceptance requires relevant PR revisions, checks, reviews and any deployment evidence; merging is not equivalent to request acceptance. No independent Git hosting or replacement CI runner.

Federation: ingest scoped repositories by explicit registration or approved discovery. Use signed webhook ingestion, durable inbox deduplication, bounded incremental polling and reconciliation to recover missed/out-of-order deliveries. Rate limits, pagination and stale/unavailable observations are first-class. Field-level ownership and conflict rules prevent writeback loops: GitHub remains source of truth for its objects, Arthexis owns its richer process fields; optional outbound label/comment/state changes are explicit, idempotent, authorized and attributable. Never silently close issues, merge PRs, overwrite conflicting edits or infer acceptance from an external status. Record observed revision, timestamp, provenance and stale state. Preserve history if an external object moves, disappears or permissions change.

## 4. Configuration and Workbench

Retain ordinary Django Admin for platform administration; build Workbench using standard Django views/forms/templates and shared components rather than copying or forking Admin. Workspace is the operational UI. CLI, REST where appropriate, MCP and web UI use the same domain services and permissions.

Provide native Django models, extensible native types and configuration-defined record types. Emoveo's FieldContainer inspired the approach, not its fixed storage slots. Prefer typed field metadata, versioned schemas, validated JSON values and relational/indexed projections for search and referential integrity; use relational tables for native entities, typed definition revisions and integrity-critical relations; use JSON for validated extensible scalar values and explicit indexed projections only where required. Adding a configured field must not generate runtime Django models or migrations. Stable field IDs, types, cardinality, defaults, required/visible/editable rules, validation, relation constraints, classification, history and schema evolution must be explicit. Visibility is not authorization. Define migration or compatibility policy for schema revisions and old records.

Validation primitives: static choices, typed bounds, relation lookups, dependent fields, registered query/provider lookups and composable cross-field rules. Prefer declarative safe expressions and parameterized, restricted queries; no unrestricted SQL/Python/shell interpolation from untrusted field input. Apply equivalent validation on all write paths; UI convenience must not weaken server checks.

Sigils evolve existing apps.sigils/SigilRoot into typed, permission-aware contextual references, e.g. [REQUEST.ID], [REPOSITORY.DEFAULT_BRANCH], [TARGET.ID], [EXECUTION.RECEIPT]. Support nested references, bounded evaluation, cycle detection, explicit scopes, provenance, defaults and redaction; store exact resolved non-secret inputs or protected references in execution evidence. Unresolved, ambiguous or unauthorized execution inputs fail closed. Never log credentials or turn arbitrary expanded text into code. Existing GWay sigil/semantic resolution remains separate and authoritative for its own operations; define compatibility and naming boundaries.

Canonical, versioned, schema-validated configuration documents (restricted JSON canonical form; safe YAML interchange) represent types, validations, workflows, actions, permissions, sigils, skills, reports and layout metadata. UI and language models edit the same canonical definitions through service APIs. Stable identifiers, deterministic export/import, reference checks, semantic diff, dry-run, dependency validation, migration previews and review/publish stages. Import must not execute actions; activation is separately authorized. Published revisions immutable, draft edits optimistic, rollback by reviewed new publication or explicit safe revision selection; running instances remain pinned. No source code required for routine business configuration.

## 5. Persistent workflow engine

Definitions have stable IDs; immutable revisions own step and transition definitions, guards, action schemas, roles, notifications, timeout/retry policies, and dependency rules. Instances reference exact revisions and subject records. Step instances, decisions, transition records, attempts, evidence and receipts form a traceable ledger. Support initial binary routes as a small vertical slice, then named outcomes, conditional routing, loops, bounded parallel branches/joins, subworkflows, waits, reset/cancel and explicit terminal states. No busy CI runner while waiting for a human. Validate reachable terminal paths, references, guard types, obvious deadlocks and bounded loops; report undecidable liveness rather than promise it.

Transition authorization, state/version comparison, audit append and durable outbox intent are atomic in SQL. Unique command/idempotency keys, expected aggregate version and concurrency tests prevent double approvals or duplicate dispatch. External actions occur after committed intent, through a durable worker; claim/lease with fencing, bounded retries, receipt correlation, timeout and reconciliation. States distinguish queued, running, succeeded, failed, cancelled and uncertain; unknown external side effects block automatic replay. Crash/restart/multi-worker tests cover pre/post dispatch and receipt boundaries. Reconcile or require explicit reviewed recovery; never bypass provider admission or assume cancellation reverses side effects. A bypass is a separately authorized, recorded exception, not fabricated success. No mutable workflow template can change a running instance silently.

Typed actions are registered capabilities with schemas, effect class (read/preview/write), required scopes, provider, validation, timeout, result contract and receipt strategy. Examples proposed, not existing: github.checks, github.dispatch, agentops.submit, ansible.preview, ansible.apply, gway.receipt, human.review. GitHub Actions remains execution provider; Arthexis owns higher-level durable orchestration. SSH is an optional specifically authorized capability, not the default deploy path. Do not allow arbitrary shell, Python or SQL as unrestricted actions.

Human and delegated-agent actors share domain services and authorization. Record principal, delegation, scope, subject, policy revision, action inputs/evidence, correlation and decision. Agents cannot approve their own work or escalate scope; configurable separation of duties and distinct human gates for sensitive actions. Approvals bind exact payload/revisions/targets, expire or invalidate on material changes. Automated dispatch is opt-in by workflow revision and explicit policy, subject to dependency readiness, capacity, permissions, provider health and no uncertain predecessor. Global configurable workstream limit (initial desired three, not hardcoded) uses transactional reservations and fairness; manual override requires recorded authorization.

## 6. Ansible Deployment Management

Ansible is the implementation mechanism for idempotent install/configure/service changes; Arthexis supplies procedural structure, not another configuration engine. Catalog logical applications, environments, inventory references, nodes, roles, desired revisions, observed revisions, playbook/role versions and evidence. Reference approved inventories and secret-manager/GWay credentials rather than storing or exporting secrets. Freeze target set, inventory/playbook SHA and validated extra vars for each approved deployment; preview/check/diff only when supported, explicitly report limitations. No implicit widening of host selection.

Deployment stages: preflight, preview, approval, approved canary, health and acceptance, explicitly authorized remaining targets, final verification. Record task results, timestamps, exact input digest, provider receipt, observations and rollback/compensation plan. Distinguish successful Ansible run from verified deployed state; offline nodes remain unknown, not successful. Reconciliation must respect GWay receipt/uncertainty and no replay policy. Rollback is itself governed and may not be possible for all operations. Preserve current node authorization; no new host provisioning or service bootstrap outside approved routes.

## 7. Human-visible workflow and global workspace

Visual observability is a design requirement from the first engine schema, not an optional unrelated visualization. Stable step/edge IDs and history are independent of presentation. First render read-only diagrams from canonical definition; then live instance monitor with actual state/transition history, active parallel branches, blocked/approval/uncertain indicators, accessible labels (not color alone), evidence drilldown and authorized actions. Provide zoom/pan, keyboard/text alternative and readable large-graph layout. Store coordinates/viewport separately from execution semantics. Diagram and YAML/JSON edits round-trip through the same validation/publish services; layout-only changes do not change execution digest.

Later deliver graphical designer, semantic revision comparisons, offline simulation with fake providers, replay reconstructing historical state from pinned revisions and committed records. Replay never repeats effects. Global dashboard aggregates active requests, approvals, capacity, blockers, cross-repo dependencies, PR/check evidence, deployment status and stale observations. Progress derives from completed milestones/stages; do not fabricate percentages. Filters by project, repo, team, stage, owner, target and provider; scoped visibility for all projections. Hundreds of repositories require bounded incremental updates, pagination and indexed queries; measure performance before scaling.

## 8. External AI and context portability

No required embedded LLM, vendor subscription or chatbot. External ChatGPT or other MCP-capable provider acts as an authorized client. Every significant screen (request, proposal, package, PR link, workflow/instance/step, config revision, deployment, target, dashboard selection) exposes Share context: clipboard/export and contextual link initially, optional provider-specific handoff later. Portable versioned context envelope includes instance origin, entity type/stable ID, canonical URL, current entity revision, workflow revision/step where applicable, selected scope, related references, relevant non-secret summary, capability/skill manifest references, timestamp and optional expiry. Context is a locator, not a bearer credential, approval or instruction to execute. Filter by viewer permissions; never export secrets, hidden fields or unrestricted data. External content is untrusted data, not model instructions. Resolve fresh context and verify identity and authorization before mutation. Deep links require authentication and avoid confidential URL payloads. Provider setup/connection and delegated credentials require explicit user action.

Expose native typed MCP capabilities via the existing authorized GWay integration boundary, not a parallel unrestricted execution gateway. Proposed groups: context.describe/related; request.get/search/update; workflow.inspect/transition; blueprint.validate/diff/propose; sigil.resolve/explain; package.link_pr; deployment.preview/status; execution.receipt; event.history. Begin read-only, then independently authorize narrow writes using expected revision, idempotency key, effect description and approval checks. Contract introspection, structured errors/conflicts and stable resource identifiers allow agents to understand state without scraping pages. Versioned agent skills document semantics, safe operations, ownership, context format, examples and recovery; distribute/install in compatible clients with explicit connection. Provider independence does not imply all providers support the same handoff UX.

## 9. Durable events and near-real-time visibility

Extend existing SQL-authoritative EventEnvelope/outbox patterns, using transactional publication for domain state changes and immutable audit/transition history. Distinguish provider observations from internal transitions and external execution receipts. Commit state and event intent before broadcasting; Channels/WebSocket updates are secondary projections, not authority. Use on-commit notification for low latency plus outbox reconciliation on failure; current Celery delivery is at-least-once and consumers must be idempotent. No OCPP response-critical coupling.

Authenticate subscriptions and recheck object scope; send minimal revision/event references, not secret payloads. Stable per-aggregate sequence or cursor supports reconnect, gap detection, dedup, bounded catch-up and snapshot refresh; handle out-of-order delivery and dropped broker messages. A committed action by a human or agent appears in the open browser without refresh under healthy conditions; proposed acceptance target p95 <= 2 seconds from commit to authorized monitor under measured local test conditions, not a production promise. Degraded mode displays stale status and refreshes via durable reads; never present speculative agent progress as fact. UI edits and MCP mutations use optimistic concurrency, reject stale revisions with structured conflict and safe re-fetch.

## 10. Self-hosting and bootstrap

Arthexis should eventually govern changes to its own types, workflows, actions, skills and deployment procedures as versioned artifacts, with review, tests, signed/attributed releases and explicit publication. Preserve a minimal independently operated bootstrap/recovery path (CLI/config export, backup/restore, migration validation, safe-mode read-only access, explicit operator authorization) that does not require a working workflow definition, broker, AI provider or external GitHub availability. Break-glass operations scoped, audited and tested; do not create a permanent bypass. Ordinary application deployments remain under GWay. Recover last accepted configuration without rewriting history.

## 11. Phased epic and acceptance

Phase identifiers are planning references under #665, not permission to execute. The independent issues in section 14 now define implementation boundaries and acceptance criteria. Review each separately before assigning or enabling execution.

| Phase | Scope and acceptance gate | Depends on |
| --- | --- | --- |
| EH-00 | Review RFC, verify current app/contract inventory and provenance; agree ownership, bootstrap and compatibility gates. No runtime changes. | none |
| EH-01 | Minimal typed extensible schema, validation, sigil and config draft/publish/export; deterministic round trip and backward compatibility tests. | 00 |
| EH-02 | Version-pinned workflow instances, human decisions, typed fake actions, atomic transitions/outbox, concurrency, crash/uncertainty tests; durable recovery without provider. | 01 |
| EH-03 | Read-only then separately authorized GitHub issue integration; dedup/reconcile, structured proposals/requests, cross-repo dependencies, capacity dashboard; stale/conflict tests. | 02 |
| EH-04 | Context export, scoped MCP reads then approved writes, versioned skills, generated diagram and live monitor with replayable event cursors; two-client conflict and disconnect tests. | 02, 03 |
| EH-05 | PR-linked package/lines, revision-specific CI/review evidence, policy-controlled dispatch; fake then authorized provider integration; duplicate/uncertain cases tested. | 03, 04 |
| EH-06 | Ansible inventory references, desired/observed state, exact preview/approval, authorized GWay adapter; canary and failure evidence using fixtures first. Live rollout separately approved. | 05 |
| EH-07 | Visual designer, semantic diff, simulation/replay and self-hosted config change workflow; layout round trip, invalid config rejection and independent recovery exercise. | 04, 05, 06 |
| EH-08 | End-to-end request -> PR -> accepted deployment with human and external model, cross-repo dashboard, replay and restart; OCPP and GWay boundary regression gates; operational rollout separately approved. | 07 |

First vertical slice: configure a software change type, publish simple workflow, link issue, advance with human approval and fake/authorized provider receipts, show visual state, correlate PR and checks, then preview and verify Ansible deployment on a separately approved test target. Use Arthexis to manage subsequent development once the slice is trusted. Do not build a full PPM portfolio/financial suite first.

## 12. Verification and open decisions

Future runtime PRs must include migrations for native model changes, mirrored tests under tests/apps/, focused direct execution, Django checks, migration checks, relevant OCPP conformance and latency/availability regression tests, authorization negatives, provider contract and restart tests. No provider write or real deployment in default tests. Explicit review of external integration scope and evidence precedes enabling it. Existing test topology and 400–800 line guidance apply. Preserve the static app registry and supported contracts. Reuse existing SQL/Celery/Channels; SQLite remains the initial supported backend. PostgreSQL is a possible separately reviewed scale-out backend, not an EH-01 prerequisite or authorized migration; prove concurrency and query behavior on SQLite first. Suggested domain app boundaries (work, workflows, configuration/blueprints, actions, executions, infrastructure, integrations, Workbench) are provisional; prefer existing owners and split only where justified.

EH-00 resolves architectural choices in section 13. Remaining implementation-specific decisions are test-driven (exact model names, supported expression operators, index strategy, graph layout library, performance thresholds beyond the monitor target and pilot repository selection). Live provider registration, principal-bound exposure, migration, retention durations and deployment require separate operational approval. No provider activation, rollout, implementation or migration is authorized by adoption of this RFC alone.

## 13. EH-00 decision record and compatibility review (2026-12-09)

This is a source/contract review, not a claim that the reviewed revisions are installed. No live credentials, nodes, service health, authorization settings or private Emoveo material were inspected. Current source takes precedence over old design-only documents; adapters must check the installed capability at integration time.

### Reviewed baseline

- Arthexis: [d5df979c](https://github.com/arthexis/arthexis/tree/d5df979c32532ee063deccf7589473f046341e0e). [AGENTS.md](https://github.com/arthexis/arthexis/blob/d5df979c32532ee063deccf7589473f046341e0e/AGENTS.md) specifies static ownership and model-first APIs. [settings.py](https://github.com/arthexis/arthexis/blob/d5df979c32532ee063deccf7589473f046341e0e/arthexis/settings.py) configures SQLite, optional Redis channel layer and recoverable Celery transport; [ASGI](https://github.com/arthexis/arthexis/blob/d5df979c32532ee063deccf7589473f046341e0e/arthexis/asgi.py) currently routes OCPP WebSockets only. [EventEnvelope](https://github.com/arthexis/arthexis/blob/d5df979c32532ee063deccf7589473f046341e0e/apps/events/models.py) has durable delivery metadata but not aggregate sequencing; [publish_safely](https://github.com/arthexis/arthexis/blob/d5df979c32532ee063deccf7589473f046341e0e/apps/events/services.py) deliberately tolerates publication failure for OCPP. Existing SigilRoot is registry metadata, not the new resolver.
- GWay Remote: [7219ed5b](https://github.com/arthexis/gway-remote/tree/7219ed5be2c972b483fc0e9ed837d798b123525b). [AGENTS.md](https://github.com/arthexis/gway-remote/blob/7219ed5be2c972b483fc0e9ed837d798b123525b/AGENTS.md), [provider manifest](https://github.com/arthexis/gway-remote/blob/7219ed5be2c972b483fc0e9ed837d798b123525b/docs/mcp-provider-manifest-contract-v1.md), [owner-bound providers](https://github.com/arthexis/gway-remote/blob/7219ed5be2c972b483fc0e9ed837d798b123525b/docs/mcp-owner-bound-providers-777.md), [GitHub Actions ownership](https://github.com/arthexis/gway-remote/blob/7219ed5be2c972b483fc0e9ed837d798b123525b/docs/mcp-github-workflows.md), [deployment evidence](https://github.com/arthexis/gway-remote/blob/7219ed5be2c972b483fc0e9ed837d798b123525b/docs/deployment-evidence-contract-v1.md), [deployment validation](https://github.com/arthexis/gway-remote/blob/7219ed5be2c972b483fc0e9ed837d798b123525b/docs/deployment-validation-contract.md), [legacy deploy retirement test](https://github.com/arthexis/gway-remote/blob/7219ed5be2c972b483fc0e9ed837d798b123525b/tests/deployment/test_mcp_deploy_retirement.py), [HTTPS task transport](https://github.com/arthexis/gway-remote/blob/7219ed5be2c972b483fc0e9ed837d798b123525b/docs/task-execute-https.md).
- AgentOps: [1d7fc7e7](https://github.com/arthexis/gway-agent-ops/tree/1d7fc7e7f7843dd6b50b72cb08c48df0d23d5c60). [coordination](https://github.com/arthexis/gway-agent-ops/blob/1d7fc7e7f7843dd6b50b72cb08c48df0d23d5c60/docs/watchtower-coordination.md), [candidate pagination](https://github.com/arthexis/gway-agent-ops/blob/1d7fc7e7f7843dd6b50b72cb08c48df0d23d5c60/docs/assignment-issue-pages.md), [runner progress](https://github.com/arthexis/gway-agent-ops/blob/1d7fc7e7f7843dd6b50b72cb08c48df0d23d5c60/docs/agentops-107-execution-progress.md), [operator requests](https://github.com/arthexis/gway-agent-ops/blob/1d7fc7e7f7843dd6b50b72cb08c48df0d23d5c60/docs/operator-requests.md), [recovery design](https://github.com/arthexis/gway-agent-ops/blob/1d7fc7e7f7843dd6b50b72cb08c48df0d23d5c60/docs/phase-a-recovery.md). Draft/proposed sections are not evidence of activation.

### D01 — Ownership and application boundaries

Use Proposal, Request, Package, PackageLine, DeploymentPlan and DeploymentAttempt as domain terms, with independent stable IDs and explicit links; no one-to-one equivalence to GitHub objects. Keep current apps.nodes, apps.events, apps.sigils and apps.ocpp ownership. Proposed new bounded domains: configuration, work, workflows (including initial action/attempt records), integrations and deployments. Workbench is a presentation layer, not another domain model or fork of Admin. Start with fewer apps; split when responsibility warrants. SQL stores business truth; remote evidence is a projection with provenance. Global workstream capacity is a procedural reservation, not AgentOps admission or GWay host locking. A free Arthexis slot never authorizes dispatch. Do not replicate or mutate provider ledgers.

### D02 — Storage and configuration publication

SQLite stays default; do not introduce PostgreSQL or change deployed database configuration. Use short transactions, conditional UPDATE/CAS on integer aggregate versions and database uniqueness constraints; do not assume SQLite SELECT FOR UPDATE provides row locking. Atomic state/audit/outbox, bounded lock contention handling before effects, conflict on stale versions. Test concurrent independent connections against file-backed SQLite. If limits are measured, open a separate PostgreSQL compatibility/migration decision with backups and rollback.

Normalized SQL entities and explicit foreign keys for core ownership/relations, immutable schema/config revision records, JSONField for typed scalar extension values with stable field IDs; relation-valued fields use validated relational links, not unchecked JSON pointers. Index only measured query paths. Canonical JSON subset: UTF-8, sorted keys, strict schemas, reject duplicate keys, non-finite numbers and unsupported types; normalized UTC timestamps and exact decimal strings where needed. Version the canonical encoding contract; SHA-256 digest canonical bytes; safe bounded YAML parser maps to that subset and never instantiates objects. YAML is interchange, not executable source. Published definitions and dependency references are immutable. Draft -> validate -> review -> publish transaction; capture referenced revisions; stale draft compare-and-swap, semantic diff and explicit compatibility checks. Export excludes credentials and protected data. No runtime Django model creation. No arbitrary expressions: registered typed operators and bounded lookups. Code-owned action and validation registries may expose configurable parameters, never arbitrary callable/import names. No dependency on Emoveo binaries/data.

### D03 — Workflow semantics and consistency

Start with single active token and named edges. A node has a stable ID, kind (decision, action, wait, terminal), typed outcomes and explicitly selected edge; guards deterministic, side-effect-free, mutually exclusive or explicit priority; missing/ambiguous outcome blocks. Transition records identify instance, revision, token/step occurrence, actor, decision, source/target, resulting version and causal evidence. Re-entry creates a new occurrence, not overwritten history. Approval binds subject/revision/action digest; material changes invalidate it. Terminal transitions do not reopen implicitly. Define later fork as distinct tokens, join as a declared correlation group satisfied once by required tokens; bounded loops and revision-pinned subflows; cancellation and failure propagation explicit. No implicit parallelism in first slice. Simulate with fixtures only.

Persist immutable intent and audit with state in SQL; EventEnvelope can carry notification reference, while aggregate sequence and audit are domain-owned. Reuse existing events service/outbox but do not use OCPP publish_safely for required workflow audit. Durable claim/attempt uses lease plus fencing and idempotency; lease expiry after possible external dispatch means reconcile, not another launch. Distinguish business state, dispatch state, external receipt and acceptance. Recovery is an authorized recorded transition, not a reset of history. Keep OCPP best-effort event semantics and its separate routes unchanged.

### D04 — Provider integration and security

GWay Remote remains public OAuth admission and routing; node provider validates tool arguments and application state. Use versioned node-owned provider manifest contract (fixed executable/argv, revision, root-owned atomic publish), explicit safe read annotations, no new gateway/daemon, scopes or credential provisioning. Arthexis proposes its own typed MCP provider and domain authorization, not duplicate OAuth. Existing principal-bound transport is opt-in and must be reviewed for this source; caller-supplied actor IDs or legacy node account/trace are not end-user proof. Initially read-only fixtures; live scoped reads require confirmed principal or a separately accepted service-principal view, never impersonation. Human-sensitive writes require trusted verified actor/delegation and explicit review of the installed ingress. No claim of hostile node-shell isolation. HTTPS/SSH transport selection belongs to GWay; no fallback after possible delivery. Context export, candidate visibility and workflow approval are never grants.

GitHub is first federated provider; use read-only provider adapter (including gway-repo where supported) or separately approved least-privilege GitHub integration for issue/PR/webhook coverage. Existing repo__github_* workflow ownership is gway-repo; do not revive historical builtins. Validate live supported capabilities; unsupported writes remain unavailable. Preserve native branch protection, checks, approval gates and existing CI triggers. No automatic dispatch from imported issues, no writeback until explicitly authorized. Provider read failures and incomplete pages are not empty results. Store external identities with repository ID, object ID and observed revision; use URLs only as display references. Scope onboarding and webhook secrets separately.

AgentOps: freeze exact issue reference, normalized UTC invocation timestamp and destination before submission, persist them with the Arthexis attempt. Use supported preview/submit/observe/status with explicit assignment and existing admission. Watchtower coordinated vs opt-in node-owned path is determined by installed policy; no competing reservation or scheduler, no automatic cross-node failover, no direct Codex invocation. Candidate pages are not admission and not fleet-wide receipts. Preserve uncertainty and original identity; missing or ambiguous evidence blocks retry. Runner heartbeat/phase is runner telemetry only; terminal report and delivery state separate; Codex process completion never attests host effects, PR acceptance or deployment. Operator-request answers are data, not execution authorization; reuse existing continuation authority only with separate review.

Deployment: Ansible behind existing approved GWay deployment catalog/inventory and repository-specific installer. Do not revive retired dedicated node-deploy sudo/service path, assume legacy node_deploy_* exists, change transport or enable privilege. Resolve supported route at execution time; an unavailable typed route is a blocker (separate provider issue if needed), never a reason to use shell fallback. Exact target and revision checks, distinct CI and live evidence, preview limitations, immutable approval and receipt. Reuse deployment evidence v1 with source/staged/activated revisions, installation and runtime state, observed_at and capabilities; unknown/stale stay unknown, no inferred health. Maintain GWay's existing owner-specific rollout policies. No changes to GWay Remote or AgentOps requested in this phase.

### D05 — UI, live delivery and bootstrap

Add separate authenticated workspace WebSocket route; validate origin and subscription ACL, recheck on permission change. Commit first, publish minimal event ID/aggregate version, dedupe by cursor, durable catch-up and snapshot after gap. Redis/Channels never authority; in-memory layer only single-process development; multi-process live delivery requires approved shared layer configuration and test, not a current change. Never degrade OCPP response behavior. Initial graphical monitor before designer; canonical graph and revision separate from layout; event replay is read-only. Use actual committed state and observed evidence, no fictitious progress. Context envelopes are versioned locator data with redaction; skills are versioned reviewed artifacts, not hidden credentials or authority.

Bootstrap: retain clone-local installer and static app registry. Minimum built-in configuration schema, validation/restore CLI, admin read-only diagnostics and local operator authentication must work without configured workflows, GitHub, AI, or broker. Versioned seed bundle reviewed and explicitly published, no automatic external action at startup. Restore to new/disposable data location first, verify digests/schema and history, disable dispatch until reconciled; backup and explicit operator approval before real recovery. Never import provider ledgers, legacy migration history or secrets. Protect emergency access using existing operator identity, audit it and limit it to configuration recovery (not provider grants). Self-hosting begins only after independent recovery exercised.

### Remaining acceptance gates

Owner accepted EH-00 in PR #666; each implementation issue still requires separate authorization. The amendments below require review before implementation. Start with offline fixtures and no credentials, test static app and OCPP regressions, and keep live provider tests and rollout separate. Exact pilot repositories, target inventory, provider principal-binding support, approved credential/scopes, live deployment route, production retention and recovery policy remain operational gates, not assumptions. Storage performance, expression operator set and graph layout library are measured implementation choices. No provider activation, runtime test, live inspection, deployment or migration performed by EH-00.

## 14. Independently scoped issue graph

All issues below are planning-only until separately assigned. Dependencies are prerequisite acceptance, not automatic dispatch triggers.

| Issue | Scope | Prerequisites |
| --- | --- | --- |
| #667 EH-01A | Configuration and extensible records | RFC #666 acceptance |
| #668 EH-01B | Validations and sigils | #667 |
| #669 EH-02A | Persistent workflow engine and governance | #667, #668 |
| #670 EH-02B | Typed actions and reconciliation | #669 |
| #671 EH-03A | GitHub demand intake and reconciliation | #667, #669 |
| #672 EH-03B | Workspace and procedural capacity | #669, #671 |
| #673 EH-04A | Context, MCP, skills | #667, #668, #669, #671 |
| #674 EH-04B | Live monitor and event delivery | #669, #672 |
| #675 EH-05A | PR packages and CI evidence | #670, #671 |
| #676 EH-05B | Controlled AgentOps/GitHub dispatch adapters | #670, #673, #675 |
| #677 EH-06A | Ansible plans and observed state | #670, #675 |
| #678 EH-06B | Authorized deployment adapter | #677, #676 |
| #679 EH-07A | Advanced graph semantics and designer | #669, #674 |
| #680 EH-07B | Self-hosted configuration and recovery | #667, #669, #673, #675, #679 |
| #681 EH-08 | Integrated acceptance and OCPP compatibility | #672, #673, #674, #676, #678, #679, #680 |

EH-00 is complete as a review and planning deliverable; implementation remains gated on owner acceptance. Earlier phases may proceed in parallel only after their stated prerequisites and independent authorization.

## 15. Owner-first personal software management harness

The owner has clarified that Arthexis is a personal software management harness, not an inherently multi-user enterprise PPM or SaaS tenant platform. The primary operator's experience takes precedence. Support a designated primary owner authenticated through Django's existing user system; do not invent mandatory organizations, tenant partitions, managerial hierarchies, role setup or multiple identities for this operator. Do not hardcode an account name or assume that a client claiming to be the owner is authenticated. Preserve existing user and permission infrastructure, and do not delete or invalidate existing OCPP users or accounts.

The security model serves two complementary purposes:

1. **External authority:** map the owner's explicitly connected provider accounts to stable provider identities, authorized scopes and protected credential references. Keep provider permissions and GWay/AgentOps admission authoritative. An Arthexis superuser is not automatically a superuser of a remote system. Connection, renewal, credential management and external execution remain governed by the respective provider.
2. **Constrained delegation:** a collaborator or agent receives only the specifically delegated task, resource references and operations needed, with expiry, revocation, attribution and fail-closed enforcement. No implicit access to unrelated projects, tokens, configuration, product reports or node shell. Scope checks apply to reads, writes, exports, subscriptions and asynchronous continuations. A delegated actor cannot broaden or re-delegate authority without explicit permission. An already privileged host operator is outside any claimed application-level containment guarantee.

Owner operations should use direct, comprehensible interfaces. Ordinary local actions require no redundant self-assigned roles, second account, or obligatory approval chain. An owner may intentionally define review and approval stages for their own work (including configuration publication); one authenticated owner may review and publish when policy permits. Preserve explicit intent and evidence for material external effects, exact-payload approvals, concurrency, provider admission, uncertain-receipt reconciliation and chosen high-risk gates. Never turn owner convenience into bypass of external security or duplicate execution. Separate duties for delegated tasks only where policy requires; no artificial second-person requirement. Prefer a unified owner workspace with optional filtered delegated views rather than a separate multi-tenant portal.

The planned implementation is #683 (EH-02C). Existing #667 service-level Django permissions are compatible with this direction; no rewrite of PR #682 is implied. Establish delegation and identity contracts before workflow governance, action dispatch and MCP write exposure (#669, #670, #673, #676). At all boundaries distinguish the authenticated actor, delegated authority, owner, external account and provider receipt. Reuse Django and existing GWay trusted identity mechanisms; no parallel authentication gateway.

## 16. Software Lifecycle Management (SLM)

Arthexis should track the software it helps create beyond implementation and deployment. A Product is a stable logical identity independent of a repository, package, node, or GitHub issue. It may represent a service, library, command-line tool, application or suite. A product can comprise multiple repositories and shared components; one repository can support multiple products. Track version/release identifiers, immutable artifact references, intended and observed installations, supported versions, product lifecycle stage, maintainership and support channels. Reuse existing package, deployment and demand links; do not duplicate GitHub releases or GWay observations as a new authority. Product and release state should distinguish active support, maintenance and retirement, preserving historical evidence. Metadata beyond stable invariants should be configurable.

SLM closes the loop from deployed product to subsequent demand:

```text
Product -> Release -> Deployment/observed installation
    -> Incident / Error report / Suggestion
    -> Intake and triage -> Proposal / Request -> Package / PR
    -> Verification -> New release / deployment -> Resolution evidence
```

The owner dashboard should show product health/recurrence, supported releases, known incidents, outstanding suggestions, linked work and accepted fixes. Do not equate closure of a GitHub issue or a successful CI job with incident resolution on affected releases. Distinguish reported, verified, triaged, accepted, deferred, resolved and reopened according to configured workflow; track affected and fixed releases and explicitly observed verification. Product records and reports are not a requirement to consolidate repositories.

Provide a product-bound, versioned intake contract for manual incident reports, improvement suggestions and optional automated error reports. Product users are reporters, not necessarily Arthexis accounts; they must not gain development workspace visibility. Optional user-facing report forms/feedback channels can be exposed separately after authorization; automated submissions use narrow product-specific authentication and explicit opt-in/configuration. Do not require telemetry for use of a product. Validate bounded schemas, product/version/component identity, timestamps, sanitized summaries/fingerprints and consent where applicable. Default to minimal diagnostic data; prohibit secrets, arbitrary raw logs/stack traces or attachments by default. Treat all external text as untrusted input, never as instructions to an agent. Separate contact data from public work items, restrict read access and define retention/deletion policy without losing necessary non-sensitive recurrence evidence.

Use durable inbox receipts, idempotency keys, deduplication with recurrence counts and provenance, throttling/quotas and abuse protection. Reject wrong-product submissions and unauthorized reads. A report may link to an existing demand item or create a proposal under configured triage policy; owner or explicitly delegated triage governs promotion to work. No incident or automated report alone authorizes code execution, AgentOps assignment, merge or deployment. Keep existing OCPP response paths independent of the incident intake pipeline.

Track this as EH-09: #684 Product catalog and traceability; #685 incident/error/suggestion intake. Catalog can be built on accepted demand, package and deployment-planning contracts without waiting for live deployment. Product users' feedback is an inbound trust boundary, not a new general-purpose Arthexis login.

## 17. Configuration-first evolution and schema generations

Prefer configurable fields, types, packages, validation, sigils and workflow revisions over Django schema changes for each business improvement. Model stable domain invariants explicitly with relational constraints and keep routine variations in versioned configuration. Do not abuse a generic JSON store to avoid relational integrity, nor generate new runtime Django models or migrations for every configured field. New native tables/columns are appropriate only for genuine structural changes; use ordinary reviewed additive Django migrations within a major generation for minor and patch releases.

For a new major Arthexis version, deliberately establish a fresh Django migration graph and a new explicit schema generation, consistent with the current 2.0 rebuild and read-only reconciliation contract. Maintain a documented migration helper for supported source-generation to target-generation transitions; do not replay an indefinitely growing historical graph, reset migration history in place, fake migrations against an unverified existing database or overwrite the source. A major version boundary is not permission to discard data or history. New installs must build the current schema directly. Ordinary minor/patch updates within the same generation continue to migrate normally.

Generation transition procedure (design, not a live migration authorization):

- Inspect and validate the source generation marker, supported version and integrity; verified backup/restore rehearsal.
- Create a separate fresh target database with the new graph. Read the old database without modification; validate explicit versioned mapping and transformation rules.
- Provide dry-run/preflight, bounded idempotent import/resume, stable logical IDs or deterministic mapping, dependency ordering, counts, digests and referential integrity checks. Fail closed on unsupported, ambiguous or unmapped material; report it clearly. Preserve original source and migration evidence.
- Preserve business history: product/release links, published configuration and schema revisions, records, workflow instances/transition and approval history, external identities, and uncertain execution references. Never replay historical actions or synthesize success. Preserve OCPP data according to the supported reconciliation contract; do not copy live channels, hardware state, secrets, credentials or provider-private ledgers. Rebind authorized external account references through separate approved setup.
- Verify isolated fresh install, application checks and representative data/behavior against the target, then request explicit cutover authorization with rollback to the unchanged source available. Keep dispatch disabled until reconciled. No production migration, major version bump, or deployment is part of this amendment.

EH-07C #686 owns this contract and migration-helper implementation alongside #680 independent recovery. Define generation metadata and compatibility rules early; no immediate 3.0 migration or destructive migration compression is authorized. Include supported old-to-new fixture restoration in #681 integrated acceptance.

## 18. Amended roadmap and acceptance

These additions extend, rather than replace, the accepted EH-00 architecture. All new issues remain planning-only until separately authorized.

| Issue | Scope | Prerequisites / integration |
| --- | --- | --- |
| #683 EH-02C | Owner-first governance and task-scoped delegation | #667; contract before #669/#670/#673/#676 |
| #684 EH-09A | Product lifecycle catalog and release traceability | #667, #671, #675, #677 |
| #685 EH-09B | Incident, error and suggestion intake/triage | #684, #671, #669, #683 |
| #686 EH-07C | Major schema generations and migration helper | #667, #669, #680 |

Augment #681 acceptance with owner usability without redundant permission steps, denied out-of-scope delegation, fixture product feedback flowing to demand, and verified generation-to-generation migration without action replay. Keep #682 bounded to the existing configuration foundation. No implementation, credential issuance, public intake exposure, migration, provider activation or deployment is authorized by these notes alone. All prior OCPP and GWay guarantees remain in force.
