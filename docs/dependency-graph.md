# Dependency and impact graph

EH-12B snapshots seal all locally registered repositories, retained component revisions and strategic revisions. Local coverage is not a globally complete provider census. Unknown, disabled, archived, missing, inaccessible and unsupported extraction are not evidence of no dependencies. Limits fail closed; no truncation is silently accepted.

Edges point from consumer to supplier. Native component and reviewed strategic links are regenerated at capture. Submit all explicit edges and coverage together using capture. For a new
snapshot include every applicable external declaration with its original
observation timestamp. Omitted external declarations are absent from the
new snapshot. Prior snapshots remain independently readable and sealed.

## Consumer audit (#839)

| Operation | Disposition and consumer |
| --- | --- |
| list | Keep for snapshot discovery and selection. |
| inspect | Keep for paged nodes, edges, repository coverage and native work. |
| impact | Keep the confidence-ranked implementation used by MCP and Admin. Remove the test-only shortest-hop service. |
| cycles | Keep for cyclic members and components. |
| affected | Keep for work, strategic links and release declarations at capture. |
| capture | Keep as the sole write operation with owner, command and sequence checks. |
| extract | Retire the fixture file parser. No scheduled producer or recorded invocation was found. |
| incremental | Retire partition replacement. There were no recorded invocations or outstanding approvals. |

The audit covered the source tree, collector, timers, approval records and
retained governance events at 879feabe. Architecture and portfolio readers
still verify historical digests. ReleaseTrain validates its own manifest
ordering and repository evidence independently of graph ingestion.
The existing graph format still accepts declared, inferred and owner
evidence. Missing coverage never establishes that a dependency is absent.

Impact traversal maximizes the weakest edge confidence, then minimizes hop distance at that threshold. Each result names its selected predecessor and edge digest; predecessor results may independently have stronger paths. The freshness threshold is explicitly selected at capture (1–365 days), defaults to seven days in the domain service, and is sealed with the snapshot. Evidence older than the threshold at capture, or associated with unavailable consumer extraction, is classified as stale/unavailable. Impact responses report root and reached-node coverage plus the number of repositories with incomplete coverage. Cycles are reported through strongly connected components and never grant or block execution authority. Affected references derive from the sealed strategic link-set identity and retained release/artifact declarations existing at capture; version-two snapshots also seal local native issue and PR membership and observed state, including unlinked work. Legacy version-one snapshots explicitly lack sealed work membership. These associations are not proof of deployment or a globally complete provider inventory.

The owner-only dependency snapshot Admin explorer provides paginated node navigation and upstream/downstream drilldown without executing mutations. The dependency snapshot Admin operations and explicit in-process DependencyFixtureProvider share the existing exact approval registry. The Admin and fixture capture paths require exact digest/command/actor/epoch/namespace/expiry approval; discovery and dispatch are capability-scoped. Canonical JSON transport limits may be stricter than domain snapshot limits; use bounded fixture inputs and pagination. No provider registration, credential change, deployment, production migration or GitHub Projects integration.

Fixture acceptance covers 350 repositories, explicit coverage gaps, cycles, native work and release history, configurable freshness, exact owner approval, mixed-node Admin drilldown and complete MCP census pagination. The local registry cannot certify external tree completeness.
