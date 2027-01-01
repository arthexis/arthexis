# Local installation and recovery

The transport acquires an approved root-owned checkout and a private staging directory,
writes the exact source revision to bundle/revision. During acquisition,
`bootstrap/prepare-production-bundle.sh` builds the wheelhouses from the product
application lock and the controller lock at `.ansibler-revision`, checking the
reviewed helpers. This is the only network-dependent preparation. The host
provides Python 3.12 with venv support, systemd, service account configuration
and private backup storage. It reuses a qualified installed controller or the
private hash-verified offline wheel fallback; the application interpreter
remains the independent system Python 3.12. Run deploy.sh install-local REVISION HOST under the
serialized arthexis-deployment unit. The launcher makes no network requests.
Only the transport should invoke the production path on ABB.

Check the active release, manifest, web process, timer, service account, free
space, private SQLite owner and standalone journal before admission. Keep the
configuration, customer data, before image, private-report.json, retained archive,
SHA256SUMS and preparation receipt local. Preserve the backup independently under
the owner's retention policy. Never put private evidence into CI or a PR.

Before the first web start, a failed selection restores the verified snapshot,
previous pointer and socket and checks prior health. The previous provider
manifest stays in place until the new private socket answers discovery.
A failed restoration or interrupted activation requires explicit reconciliation
of .activation-pending and its referenced evidence. Do not clear the marker or
reuse transition-v4. Verify the pointer, process cwd, database generation,
backup digest, enabled units and provider binding independently.

For a manually requested corrected revision after a verified pre-writer
rollback, the activation checks the root-owned failed-revision diagnostic and
matching exact rollback receipt, verifies the original before-image against its
backup, and requires the original legacy release to remain active. It preserves
the first reservation and creates separate custody for one new revision using
a **fresh**, fenced before-image. Every retained reservation must match its
own exact pre-writer rollback evidence. A same-revision replay, ambiguous
receipt, missing evidence, or pending activation is refused. A completed
rollback is not permission to re-run the previous deployment automatically.

After a possible new write, keep both stores. Stop and inspect the current
release and resolve pending operations against their original UUIDs. Recover
forward, never overwrite the store with an earlier snapshot. If only provider
publication failed, verify the active revision and socket before using the
owner's provider reconciliation workflow. A repeated normal deployment must
observe the initial receipt without replaying the import.

### Failed cutover evidence

After stopping the expected writers, wait briefly for ordinary process and cgroup
teardown. Do not treat a disappearing cgroup as proof of quiescence: re-observe
the complete fence. Both provider-only and full fences independently inspect
the provider cgroups; the full fence additionally requires the service account
and web/mail cgroups to be empty. A sidecar, unqualified store, persistent
writer or unavailable observation still prevents the backup and transition.

On an activation failure the root-owned local
`/opt/arthexis/.activation-diagnostic.json` records only the attempted revision
and a fixed reason code (mode 0600); it is not a retry authorization. Successful
activation removes stale diagnostic evidence. No raw command output, process
arguments, database contents or configuration values are recorded there. The
existing authorized read-only deployment observation must be used to retrieve
the reason; do not work around an unavailable receipt or weaken the fence.

The private preparation service uses the systemd wait/exit status contract,
without a stdout pipe or eager collection. A zero exit is necessary but not
sufficient: the prepared receipt, archive inventory, before-image and candidate
integrity/generation must all verify independently before any live database
replacement. The latest diagnostic differentiates process failure, unavailable
process, invalid evidence, candidate validation, drift and installation failures.

The cutover holds the exact vendored Ansibler SQLite reservation from the
byte-exact source snapshot through atomic candidate promotion. A separate
durable web-start gate is sealed before stopping writers and retained during
the reservation, so a health monitor cannot reopen the web unit during
preparation. Ordinary SQLite writers are blocked by BEGIN EXCLUSIVE; raw
source drift, an unexpected open handle, or an invalid candidate fails
before replacement. A refusal before promotion must never restore an old
backup over a changed live store. The controller verifies the promoted
image with the web-start gate still closed, then selects the release and
explicitly reopens the web unit. Mail and provider admission remain
separately guarded by the pending activation. If reopening is uncertain,
retain the pending marker and fence instead of assuming safe rollback.

### Normal 4.x activation through Ansibler

The production bundle now vendors the pinned Ansibler controller probe,
activation journal/gate/pointer orchestration, writer observation and SQLite
reservation under `bootstrap/`. An installed compatible Ubuntu controller
is preferred; the bundled wheels remain an offline fallback. The product
venv remains independent.

A generation-4 upgrade uses the shared lifecycle. The native Django migration
plan, migration, seed and pending-migration check run against a private
candidate under the existing service account; the live standalone store stays
continuously reserved from the verified before-image through promotion.
The product verifies integrity, foreign keys, generation and the exact
release web listener before enabling it. Provider publication and timer state
remain the existing product hooks. The one-time generation-2 conversion
retains its separate reviewed custody edge; subsequent upgrades never
repeat it. Failures before reopening may restore only a changed store, while
failures after reopening retain custody and stop/fence without restoring.

The existing native CI fixture now executes the actual local installer twice:
legacy conversion with retained rollback evidence, then a normal 4.x revision
using the installed Ubuntu Ansible controller and shared lifecycle. The
fixture verifies custody, persisted publication receipt, provider service,
generation, pointer, and no remaining activation fence or candidate work.

The follow-up typed candidate entrypoint uses the exact pinned
`django_migrate.py` and `sqlite_snapshot.py` module cores under the
application interpreter. Plan, apply and verify each operate on the
candidate in separate local processes; seed remains a product hook. Only
a pending migration requires an additional private candidate backup.
The root-owned live-store reservation never leaves the activation process.
The before-image/plan/applied/verified data is independently checked and
the typed receipts are retained in the existing private activation evidence
directory. The final verified candidate digest is checked at promotion.
The selected controller source and actual core version are included in
the existing durable activation record; successful runs do not add journal
warnings.
