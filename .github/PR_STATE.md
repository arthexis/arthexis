# Pull request state

Pull request workflow state uses GitHub-native state rather than custom work-state labels.

- **Draft** means the change is still being worked on and is not eligible for merge.
- **Ready for review** means implementation is complete but merge has not been authorized.
- **Native auto-merge enabled** is the authorization signal. Enabling auto-merge means the PR may merge once repository protections, CI, freshness, and review requirements allow it.
- **`on-hold`** is the exceptional pause state. Adding it disables native auto-merge. Removing it does not silently restore authorization; auto-merge must be enabled again deliberately.
- **`in-progress`** remains available for Issues, where it represents active issue work. It is not a PR lifecycle state.
- **`approved`** is not used as a PR authorization state.

Branch updates do not claim PRs with a label. The branch-update workflow serializes updates at the repository level, rechecks the PR head, and uses GitHub's expected-head compare-and-swap when requesting an update.

Version advancement is explicit and manually requested. Watchtower deployment acceptance does not create or authorize follow-up version PRs.


## Branch Update event policy

GitHub's default public-repository event policy began blocking `pull_request_target` on December 2, 2026. Branch Update uses this trusted base-branch event to reconcile PR metadata, including hold release, without checking out or executing PR code. A repository Actions event policy scoped exactly to `.github/workflows/branch-update.yml` permits only `push`, `pull_request_target` and `workflow_dispatch` (see #716). Do not replace this with a repository-wide allowlist or use a privileged `pull_request` workflow that executes untrusted code.

Retain same-repository/default-base checks, hold-label checks, exact-head compare-and-swap, native required checks, and the dedicated branch-update credential. A successful Branch Update run records freshness; it does not authorize merge. Verify the policy's exact scope and enforcement through the repository Actions policies API before troubleshooting a pre-job startup failure. Adding an explicit event policy was observed to displace the implicit default block for other workflows. An active complementary policy therefore targets all workflow paths except Branch Update and allows the currently documented events except `pull_request_target`. New event types require explicit review before admission. Other workflows are not approved by this exception; review their trust boundaries and event requirements independently.

Native Auto-Merge Guard is independently admitted for its existing `pull_request_target` and `workflow_dispatch` triggers (policy 29592). It only reads PR metadata and disables native auto-merge; it never checks out PR code or enables auto-merge.

CI Label Dispatch requires a write-authorized human label actor, an open same-repository PR targeting the current default branch, reviewed identical CI workflow blobs at the exact base/head, and unchanged PR identity, labels and hold state before each dispatch. Forks use native PR CI. Dispatched checkout jobs reject a different resolved commit. The trust boundary is repository writers, who already control same-repository branch code; branch-ref dispatch is not an atomic SHA compare-and-swap. The separate exact-path policy 29610 permits only `pull_request_target` after the hardened workflow has merged with green CI; policy 29577 retains the restriction everywhere outside the three individually audited workflow paths. Live trigger acceptance is recorded in #721. Do not permit arbitrary workflow names or broaden credentials.
