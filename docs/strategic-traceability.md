# Strategic traceability

EH-12A establishes native strategic identities, not an alternative GitHub work tracker.

- Initiatives contain investments; investments contain features; features contain stories. Stable identity and parent are immutable. Revisions preserve outcome, acceptance criteria, constraints, lifecycle, and exact product revision references.
- Strategic metadata uses a published scalar configuration schema and exact schema revision; defaults are normalized and digested. Arbitrary untyped metadata is rejected.
- A reviewed link set replaces the links for one strategic revision. Older sets remain readable and restoring a set creates a new revision. Links reference native repository, component, demand (including project/workstream), issue, pull request, package, package line (implementation slice), package decision, release, artifact, workflow instance, workflow revision, transition, simulation, pull observation, and prerequisite revision identities. No native record is duplicated.
- Criteria explicitly map to linked evidence. Passing checks on a current exact merged PR, successful side-effect-free simulations, and terminal successful local workflow receipts are separate scopes. Simulation is not execution evidence. A release declaration is not proof of publication. Owner acceptance is independent of implementation status and does not trigger execution.
- Acceptance pins the strategic revision, reviewed link digest, evidence digests, and prerequisite acceptance IDs. History persists when a revision is replaced, evidence becomes stale, or an item is archived. Historical decisions are not automatically current; use exact acceptance detail and history.
- Reverse trace and scoped aggregation distinguish reference count from unique native identities. Aggregation is per resource kind over an explicit bounded selection of up to 100 strategic identities, with archived and unreviewed items explicitly reported. It is not a globally complete portfolio snapshot or a cross-kind effort total; those belong to EH-12C.
- The owner-only Django Admin strategic operations view and explicitly constructed StrategicFixtureProvider share typed input/output contracts and the existing exact owner approval registry. Product and strategic discovery groups remain separately bounded, with cross-group dispatch rejected. No live provider registration, credential change, network endpoint, GitHub Projects integration, deployment, or production migration is introduced.

## Validation

Use disposable SQLite only. Test the strategic identity, link, evidence, product operation and strategic fixture suites. The repository CI includes source-owned migration and regression checks. Keep Branch Update pre-job failure tracked separately in #716; do not override protections.
