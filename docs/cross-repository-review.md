# Reviewing a change across repositories

Use this checklist in the owning issue or PR. Link to the other repository's
change when a contract crosses that boundary. Keep implementation stories
and test details beside the code. Record only shared decisions here.

1. **Ownership.** Name the behavior, its owner, the callers and the source of
   truth. Check installed jobs and queued work alongside source references.
2. **Replacement.** Identify the old entry point, the replacement and the
   links or evidence that must keep working. For Ansible, name the script,
   task or role being replaced, the temporary fallback and the observation
   required before retiring it.
3. **Failure.** Describe what could break. Run the smallest reliable test
   that exposes it. For a duplicate fixture, identify the surviving assertion
   and prove it covers the same behavior before removing the duplicate.
4. **Delivery.** Record the tested revision, CI and rollout order. Compare a
   real read or receipt before and after. State what was left untested and
   when to revert. Keep private identifiers, credentials and payloads out of
   public evidence.

Use normal GitHub review and CI. This checklist adds no required job.

## Two-repository trial for #839

### Arthexis

Workbench owns historical plan links. GWay Remote owns deployment. Remove
the simulated approval queue and stale reservation prompts. Keep the
owner-only archive, package links and uncertain execution follow-up.
Run the Django inbox, package and infrastructure tests. Check that old links
preserve the cursor, the former owner loses access and a frozen plan remains
reachable. Revert the UI change if those links or access checks regress.
Production has no frozen plans, so exercise those records in disposable SQLite.

### GWay Remote

Recheck [Remote #1194](https://github.com/arthexis/gway-remote/pull/1194)
with [Arthexis #846](https://github.com/arthexis/arthexis/pull/846).
The gateway owns the interactive read. The scheduled collector uses its own
authorization. Neither uses the retired event adapter. Supplying a task or
tail must fail before a provider read. A terminal plan must skip the read.
Re-running the eight observation relay tests at `c40ebb1c` in an isolated
checkout passed. The tests mock provider calls. The
[deployment verification](https://github.com/arthexis/gway-remote/actions/runs/51201157721)
covered 001 and Watchtower. The production terminal refresh returned
`not_due`. A new live task was outside this trial. If admission or the
scheduled collector regresses, revert the affected adapter change and
recheck both paths before sending any new request.
