# RFC: Arthexis — Emoveo Heritage

Status: Proposed; architecture review required  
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

Provide native Django models, extensible native types and configuration-defined record types. Emoveo's FieldContainer inspired the approach, not its fixed storage slots. Prefer typed field metadata, versioned schemas, validated JSON values and relational/indexed projections for search and referential integrity; evaluate storage/query trade-offs before choosing a final implementation. Adding a configured field must not generate runtime Django models or migrations. Stable field IDs, types, cardinality, defaults, required/visible/editable rules, validation, relation constraints, classification, history and schema evolution must be explicit. Visibility is not authorization. Define migration or compatibility policy for schema revisions and old records.

Validation primitives: static choices, typed bounds, relation lookups, dependent fields, registered query/provider lookups and composable cross-field rules. Prefer declarative safe expressions and parameterized, restricted queries; no unrestricted SQL/Python/shell interpolation from untrusted field input. Apply equivalent validation on all write paths; UI convenience must not weaken server checks.

Sigils evolve existing apps.sigils/SigilRoot into typed, permission-aware contextual references, e.g. [REQUEST.ID], [REPOSITORY.DEFAULT_BRANCH], [TARGET.ID], [EXECUTION.RECEIPT]. Support nested references, bounded evaluation, cycle detection, explicit scopes, provenance, defaults and redaction; store exact resolved non-secret inputs or protected references in execution evidence. Unresolved, ambiguous or unauthorized execution inputs fail closed. Never log credentials or turn arbitrary expanded text into code. Existing GWay sigil/semantic resolution remains separate and authoritative for its own operations; define compatibility and naming boundaries.

Canonical, versioned, schema-validated configuration documents (JSON/YAML interchange; format decision reviewed in EH-01) represent types, validations, workflows, actions, permissions, sigils, skills, reports and layout metadata. UI and language models edit the same canonical definitions through service APIs. Stable identifiers, deterministic export/import, reference checks, semantic diff, dry-run, dependency validation, migration previews and review/publish stages. Import must not execute actions; activation is separately authorized. Published revisions immutable, draft edits optimistic, rollback by reviewed new publication or explicit safe revision selection; running instances remain pinned. No source code required for routine business configuration.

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

Phase identifiers are planning references under #665, not permission to execute. Review each phase separately; split into bounded issues with dependencies, tests and rollback criteria before implementation.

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

Future runtime PRs must include migrations for native model changes, mirrored tests under tests/apps/, focused direct execution, Django checks, migration checks, relevant OCPP conformance and latency/availability regression tests, authorization negatives, provider contract and restart tests. No provider write or real deployment in default tests. Explicit review of external integration scope and evidence precedes enabling it. Existing test topology and 400–800 line guidance apply. Preserve the static app registry and supported contracts. Reuse existing SQL/Celery/Channels; PostgreSQL and JSON/index strategy are candidates, not a mandated migration; first validate compatibility and concurrency. Suggested domain app boundaries (work, workflows, configuration/blueprints, actions, executions, infrastructure, integrations, Workbench) are provisional; prefer existing owners and split only where justified.

Open decisions for EH-00/01: exact domain naming (proposal/request/package), canonical serialization/schema and storage, database backend and transaction semantics, action/provider registration contract, external identity mapping and scopes, retention/redaction policy, workflow graph semantics and layout library, initial repository registration and pilot scope, safe bootstrap/recovery and transition from current CI dispatch. Keep private Emoveo material out of public artifacts. No provider activation, rollout, implementation or migration authorized by adoption of this RFC alone.
