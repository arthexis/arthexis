# Consumer audit for #839

Baseline after #841 through #844 was 1a324a4c. The audit followed Python
imports and call sites, operation registries, views, templates, management
commands, collector scripts, scheduled jobs, recovery and test fixtures.
Removed commands had no remaining application entry points. Tests now
seed recorded state directly or use test-only legacy Drive fixtures.

| Area | Removed | Consumers retained |
| --- | --- | --- |
| Issue Drives | New source lookup and enqueue | Repository collector pending and finish commands, existing binding validation, Drive history and ReleaseTrain |
| Planning | Attention projection, workspace selection, dependency and capacity writes, reservation acquisition and release | Dashboard, inbox, deployment adapter and dispatch prerequisite checks, recorded selections and events |
| Designer | Draft and layout writes through the designer, diff, simulator and replay | Archived layout reads, graph and pin verification, live groups, recovery, strategic evidence from stored receipts |
| Backlog | Candidate generation, ranking, capacity advice, estimate writes and selection, feedback submission and triage | Sealed snapshot inspection, trajectory, scope comparison, estimate history and watermark, feedback history and text erasure |

The deployed baseline had no pending issue-source reads or reservations.
The catalog collector and mail timer are independent of these writers.
No tables, migrations, owner checks, public MCP registrations or provider
adapters change. Existing reservations in other databases remain recorded.
Review any occupied slots before upgrading a separate installation.

For rollout, compare the catalog and owner-scoped dependency list, ReleaseTrain
description and Drive history before and after. Check the active revision,
record counts, public health, readiness, login and recovery. Exercise archived
layouts, expired feedback, prerequisite invalidation and simulation-only
evidence in isolated tests because production may have no such rows.
