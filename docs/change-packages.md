# EH-05A — change packages and revision-specific evidence

Issue #675. Extend apps.demand with packages for local requests, typed record-backed
package lines, and explicit many-to-many links from lines to stable fixture PR
identities across registered repositories. No live GitHub client, credential,
merge, dispatch, scheduler, branch protection changes or deployment.

The source-owned read-only FixturePull contains a bounded canonical JSON
snapshot and UUID delivery identity. It is not a production webhook or proof
of real GitHub policy. Observations are immutable; same delivery and digest
returns its original receipt, changed intent conflicts. Older observations
do not replace current evidence; equal-time conflicting content blocks
review until newer evidence arrives. Future timestamps are rejected. PR
identity is stable ID plus repository and number, not a URL. Repository scope
disable blocks current eligibility while preserving historical observations.

Exact head/base SHA, observed merge commit, completeness, native protection
verdict, required checks and reviewer identities are recorded together.
Every required check must be successful at the exact head/base. This
conservative fixture gate also blocks other observed nonsuccessful checks,
stale review evidence and changes requested. The native policy verdict
must be satisfied; unknown or partial evidence never grants permission.
The 15-minute freshness window is based on source observation time, not
receipt time. Real native check/review/protection semantics must be verified
separately before integration. No local policy overrides native protection.

Package and line metadata use configurable records. The initial package
belongs to one request; multiple packages per request and multiple PRs per
line/lines per PR are supported. Lines and links are append-only in this
increment. Package edits use CAS under the governance SQLite transaction.
Preview computes a digest of the exact linked immutable observations, record
versions, owner epoch and package version. Explicit review records an
immutable decision; acceptance is separate and requires all linked PRs
observed merged, fresh exact evidence and a current review by the owner.
A changed head/base, policy, linked evidence, record version or owner epoch
invalidates eligibility. Even a new equivalent observation conservatively
requires re-review. Historical acceptance is retained, never silently
rewritten. Accepting a package does not accept or advance the request,
attest deployment or authorize provider execution.

Shared domain services are intended for manual/MCP adapters under #691;
no new live interface in this milestone. Existing OCPP, GWay and AgentOps
contracts remain intact. Additive SQLite migration; no production migration.

Bounds: 32 lines, 16 links per line, 100 links per package; exact evidence stays within the canonical codec budget. No automatic link removal or reassignment is provided in v1.

Record classification is mutually exclusive in both directions through supported services. Review and acceptance verify the persisted observation's exact identity, source timestamp and canonical digest; a mismatched projection fails closed.
