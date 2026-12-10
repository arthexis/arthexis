# RFC amendment: Strategic Program Management (EH-12)

Owner direction 2026-12-10. Extends the Emoveo Heritage RFC (#665) and the unified Admin control plane amendment (#708/#709). Inspired by the interaction strategy of PPM Program Management, without copying proprietary software, assets, schemas or customer data. Planning only; no runtime change or live authority.

## Purpose

Select the next most valuable work across the entire known repository portfolio. Strategic investment management is distinct from procedural admission, provider execution and ordinary project tracking. Reuse existing demand, workspace, package, workflow, product and observation records. The designated owner controls strategic policy and final decisions. No automatic approval, capacity reservation, merge, dispatch or deployment.

## EH-12A: investment and story traceability (#711)

Stable initiative/program, investment, product/component, feature/capability and story identities independent of repository count. A story expresses an intended user or owner outcome; a feature expresses a capability; a request expresses governed work. Many-to-many typed links relate these to projects/workstreams, requests, issues, PRs, packages, versions/releases and acceptance evidence. Preserve history, revisions, partial delivery, unlinked maintenance and gaps. Do not infer feature acceptance from a merged PR. Shared work is counted once at portfolio level; any attributed allocation is explicit and reconciles to total effort. Configurable metadata/workflow on stable relational invariants.

## EH-12B: architectural dependency graph (#712)

Separate architectural relationships from actual blocking procedural prerequisites. Directed consumer-to-supplier edges identify repository/component and feature dependencies, type, version/ref scope, observed time, provenance, confidence and review status. Sources include declared manifests/lockfiles, pinned submodules, static imports, API/schema and service contracts, CI/build/install/deployment relationships and owner assertions. Inspect bounded source data without executing repository code. Unknown extraction is not absence of dependency. Retain isolated nodes, stale observations and inaccessible/archived/disabled repositories. Distinguish observed, inferred and owner-confirmed edges; cycles in architecture may be legitimate and must support SCC condensation and bounded cycle-safe impact traversal. Never manufacture a blocking edge from an inference. Upstream/downstream traversal links affected features, products and releases, identifying shared leverage and risk.

## EH-12C: strategic map and selection policy (#713)

Present the portfolio in Arthexis Admin as a configurable spatial investment map, with bubble size and axes backed by explicit units, legends, scoring policy and data. Example axes: strategic value and remaining effort; owner may select alternative priorities, risk, urgency or readiness. Historical coordinates carry timestamp, exact policy revision and evidence digest; policy changes remain distinguishable from actual progress. Display unknown/unscored items separately, never invent missing values. Drill down from initiative to projects, features, requests, issues, PRs, dependencies and verification.

A versioned explainable policy may combine strategic contribution, urgency, risk reduction, dependency leverage, readiness, effort and context switching. Keep mandatory obligations visible; distinguish blocking work, reviews, merge candidates, investigation and implementation. Compare alternative policies and candidate bundles within existing configurable workspace capacity (#672), not provider admission. Report sensitivity, uncertainty and counterarguments, not a single unexplained score. No autonomous work selection that reserves or executes.

## Complete portfolio evidence for MCP

Define repository universe from reconciled owner-approved provider census and local registry, with stable IDs and explicit scope policy. Account for every repository including no-open-work, archived, disabled, inaccessible, unregistered and stale entries. Separate census completeness from freshness, issue/PR enumeration and dependency extraction completeness. Do not silently omit excluded records; expose eligibility and reason. A repository with failed enumeration is unknown, not empty.

Freeze immutable snapshot manifests over local accepted observations (not a claim of globally atomic remote observation), with source/time windows, counts, completeness states, scope and policy revision, per-repository/partition digests and errors. Deterministic paginated partition access, resumable cursors and exact coverage reconciliation allow models to analyze hundreds of repositories without a single oversized response. Provide compact rollups for every repository, complete candidate enumeration, bounded graph queries and drilldown to exact records/evidence. Reconcile provider pages, deduplicate by stable identities, distinguish issues from PRs, expose missing partitions and concurrent-source uncertainty. Never represent samples or top-N rankings as exhaustive. An analysis receipt records snapshot, partitions consumed, missing evidence and policy; a model's recommendation may not claim full coverage unless verified. Explicitly distinguish snapshot completeness from whether an individual agent actually read all required partitions. No provider credentials or unrestricted data exported.

## Acceptance and sequencing

#711 follows product catalog #684 and existing demand/package services. #712 follows story traceability and adds graph evidence. #713 builds portfolio trajectories and complete snapshot/analysis interfaces. #691 applies shared typed Admin/CLI/MCP service parity; #708 requires all human operations inside modified Django Admin; #681 integrated acceptance includes a strategic selection trace into the existing governed lifecycle. Additive reviewed migrations only when necessary; immutable history, SQLite, owner-first governance, GWay authority, OCPP behavior and fleet exclusivity preserved.

Use disposable fixtures with 500+ repositories, hundreds of issues, dozens of PRs, isolated/archived/inaccessible repositories, shared features, cycles, incomplete/stale observations, concurrent changes, deterministic ranking, resume/dedup and policy revisions. No real provider activation, deployment or production migration. Each implementation phase separately authorized.
