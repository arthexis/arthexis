# Catalog refresh

The owner-local hourly collector runs on gway-001 as the existing local operator.
It reads the current product component manifest from ABB1 and uses the existing
authenticated GitHub CLI to collect counts and merge dates. It reads terminal
deployment receipts from the two nodes' existing local broker directories.
No token is copied to Arthexis; no provider execution, new credential, dispatch,
repository mutation or deployment is involved. Unsupported applications and
nonterminal receipts are not interpreted as deployment success.

The manifest and imports require the configured owner ID and exact epoch.
Changing ownership stops the refresh until the local operator deliberately
updates the configuration. Each bounded import is transactional and receipt
replays are idempotent; a multi-batch sync can partially succeed. Previously
stored evidence is retained and capture times remain visible on the dashboard.

Install only from an accepted main revision, after deploying the corresponding
Arthexis source on ABB1. Copy the collector scripts into a versioned
directory under ~/.local/lib/arthexis-catalog and set its current symlink.
Install the service and timer from deploy/catalog into ~/.config/systemd/user.
Create ~/.config/arthexis/catalog-sync.env (mode 0600) with ARTHEXIS_OWNER_ID and
ARTHEXIS_OWNER_EPOCH explicitly confirmed by the local operator. No secrets
belong in this file. Use systemctl --user daemon-reload, start the service
manually and verify CATALOG_SYNC_OK in the journal before enabling the timer.
Disable with systemctl --user disable --now arthexis-catalog-sync.timer.

Scope: catalog-linked repositories (maximum 200), terminal receipts on
gway-001 and ocpp-abb-1 (maximum 2000 files per node), known application mappings.
Other targets and providers remain unknown until an evidence adapter is added.
The timer runs hourly with up to two minutes of jitter. The UI retains the
existing 24-hour stale threshold. Observation history grows with each capture;
review storage before increasing cadence.

## Repository retirement (explicit operator opt-in)

Install the third script, `retire-repository.py`, alongside the two existing
collector scripts from the same accepted revision. The ordinary catalog timer
remains read-only with respect to GitHub unless the local operator explicitly
sets `ARTHEXIS_RETIREMENT_ENABLED=1` in the existing private environment file.
No credential is installed or copied to ABB. The collector uses the existing
GitHub CLI login on gway-001; the authenticated account must be arthexis and
have repository administration and deletion permission. Do not elevate an
existing credential automatically.

The owner confirms an exact repository name and current catalog plan in
Workbench. Only repositories without recorded deployment assignments can
be queued. The collector refreshes known deployment receipts before claiming
a request, claims once, checks the GitHub numeric ID and name, and sends one
DELETE using GitHub's documented owner/name endpoint with redirects disabled.
Do not rename or replace the repository concurrently with retirement: GitHub
does not provide an atomic compare-and-delete on numeric ID at this endpoint.
An HTTP 204 and subsequent absence by ID and name are required before catalog
reconciliation. The private collector journal preserves the successful
response for callback recovery. An ambiguous delete is never automatically
reissued. Assigned systems remain blocked until a trusted evidence provider
can establish absence and exclusion for those systems.

The existing hourly collector processes at most one retirement per refresh.
Remove the opt-in to suspend deletion dispatch. An already-claimed uncertain
request requires review; removing the opt-in is not cancellation. Do not
enable the opt-in until the accepted Arthexis revision and matching collector
scripts are installed and the owner authorizes live retirement. No live
repository deletion is necessary for fixture acceptance.
