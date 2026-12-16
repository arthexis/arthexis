# Reconcile CI evidence instead of repeating it on main

Ordinary pull requests run the full Python 3.12/3.13 integration matrix,
including migration and reconciliation E2E on 3.12, alongside quality and
package checks. Existing explicit version-only and label-driven dispatch
contracts are retained. A reduced-scope run does not qualify as full evidence.

After successful native PR jobs, the reusable-evidence marker binds PR number,
base and head. It is only emitted when the actual checked-out synthetic merge
commit has the expected parents, its tree equals the PR head tree and the
reviewed head contains the base. A non-equivalent checkout does not fail
otherwise successful CI, but cannot authorize reuse.

On main, the existing workflows check native GitHub Actions and Git objects
for the exact push: unique merged PR, exact before revision, same repository,
equivalent tree, latest successful pre-merge run and its complete current
attempt, including all required job identities and successful full-CI markers.
Evidence older than seven days is not reused. Missing, stale, incomplete,
reduced-scope or mismatched evidence runs the relevant native workflow checks.
The native job summary records the repository, PR, base, tested SHA, merge SHA,
tree, run, attempt and job IDs. No commit statuses are manufactured.

Quality and package checks skip redundant validation steps on equivalent
evidence. Compatibility skips the expensive matrix; its existing aggregate
job still requires the successful reconciliation or a successful matrix.
Secret Scan remains a main-push check because the pushed commit history
(including new merge/squash commits) is not necessarily identical to the PR
history. Branch Update, explicit dispatch and all PR check names are unchanged.

GWay Remote's existing arthexis-main-admission.py still requires all four
native exact-main workflow runs to succeed, rechecks main before deployment,
and retains its normal deployment receipts and runtime checks. ReleaseTrain
still consumes the existing pre-merge check identities and independent
activation evidence. Neither authority is weakened; no new deployment route
or synthetic statuses are needed.

Live acceptance must verify a real merged PR reuses the three workflows'
evidence, its normal deployment succeeds, and missing/non-equivalent
evidence runs the relevant checks. Do not force-push main to demonstrate
fallback; use a reviewed narrow-scope PR or an isolated fixture.
