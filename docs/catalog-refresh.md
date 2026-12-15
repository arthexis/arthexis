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
The existing timer polls for requested work refreshes every minute with up to ten seconds of jitter; full catalog scans remain hourly. The UI retains the
existing 24-hour stale threshold. Observation history grows with each capture;
review storage before increasing cadence.

## Repository retirement (explicit operator opt-in)

Install `retire-repository.py` and `github-work.py` alongside the two existing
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

## Current GitHub work projection

Install all four collector scripts from the same accepted revision. The existing
owner-local collector can refresh a single repository without deletion:

    python3 sync-repository-catalog.py --owner-id <id> --owner-epoch <epoch> --work-repository <github-numeric-id>

This uses the existing GitHub login and SSH boundary. It reads complete bounded
open issue and PR membership, checks repository identity and combined open count,
and explicitly reads tracked open issues and PRs missing from the open list and selected closed issues or PRs. It does
not infer closure from absence or retain bodies, comments, diffs or review text.
The existing issue projection changes only on explicit source observations;
unchanged rows do not append history. One current cache row holds the bounded membership, capture time, digest and current scoped refresh request. Each observed PR retains its compact current state, head/base, remote update time and observation time under its native identity, without creating check/review observations. Migration leaves old projections unknown until a fresh authenticated capture. Closed history is not scanned; selected closed work is fetched only when needed. Over-budget, changed or
incomplete scope fails closed. No fleet scan or unrelated GitHub reads occur
in scoped mode. Network calls occur outside database transactions.

The retirement preview requests a new scoped capture through the existing collector; the collector performs
another authenticated refresh after owner confirmation and immediately checks
live open work before DELETE. If the membership changed or an open issue/PR
appeared, stop and review. GitHub does not offer an atomic compare-and-delete;
concurrent changes after the last read remain a residual risk. Workbench queues the refresh rather than invoking GitHub from ABB, where credentials are deliberately absent. Check the requested refresh before confirming. The shared owner-approval boundary requests separate preview and dispatch captures for strategic work associations and feedback triage; reservation acquisition refreshes its linked current work. Unchanged work preserves the approval digest; changed work requires a new reviewed command. A pending request is not an approval, and an incomplete or stale request cannot execute. Other local operations on immutable historical receipts do not need a current GitHub read. Fixture-only issue/pull linking, package approvals and check evidence remain fixture-only until a live authenticated evidence adapter exists. The compact cache never grants that authority.

### Work-dependent admission coverage

| Boundary | Current authority |
| --- | --- |
| Repository retirement preview and dispatch | Complete scoped membership and final authenticated provider read. |
| Strategic links, acceptance and feedback triage | Shared scoped preview/dispatch guard, with digest in the owner approval. |
| Workspace reservation acquisition | Command-scoped capture, exact link scope rechecked under owner admission, digest recorded in the acquisition event. Exact receipt replay does not request new work evidence. |
| Demand issue linking, package pull linking/review/acceptance, controlled workflow dispatch | Fixture-only; compact inventory is not an authenticated check/merge or dispatch adapter. |
| Workspace release, historical release lineage, Drive checkpoints | Local state or historical evidence only; not live GitHub decisions. |

All owner-approved product writes are explicitly classified in the shared
work admission module; unclassified operations fail closed. Advisory snapshots
and immutable release evidence do not establish current GitHub authority.
Native issue/PR editing or closing and live package approval/dispatch require
an authenticated adapter before they can be enabled. A current projection
alone must not expand their authority. The pending work request is not a
reservation; a scope change during preparation rejects the acquisition.

### Strategic acceptance previews

For an acceptance preview with linked live GitHub work, pass a fresh
`command_id` (UUID) to `arthexis_strategy_acceptance_preview`. If the scoped
refresh is pending, retry the same call with the same UUID after the existing
collector runs. Use a new UUID for a new review. The resulting review digest
includes the scoped work snapshot, including prerequisite link sets; dispatch rejects it if a linked issue or PR
has changed. New acceptance receipts retain exact linked-work digests; historical live decisions without these digests cannot establish currentness. Fixture-only previews do not require a UUID. A fresh projection
does not replace exact authenticated PR check or merge evidence.

## Signed GitHub refresh hints (disabled by default)

The optional POST endpoint is /webhooks/github/work/. Configure a private
receiver key store using ARTHEXIS_GITHUB_WEBHOOK_KEY_DIR (absolute path, owned by
the Arthexis service identity, mode 0700; files mode 0600). Provision each
repository independently, bound to numeric identity, exact canonical name
and owner epoch. A configured store never falls back to the old shared key.
For a single legacy canary only, before enabling the new release explicitly
scope the existing ARTHEXIS_GITHUB_WEBHOOK_SECRET using
ARTHEXIS_GITHUB_WEBHOOK_LEGACY_SCOPE=<numeric-id>:<epoch>:<canonical-name>.
Without a scope the legacy key is disabled. Do not configure the scoped store
until the applicable keys are installed; no implicit migration of key material.
Separately enroll the exact repository using the existing owner-local command
with phase hint-enroll, --repository-id and the usual owner ID, epoch and
confirmation flags. Owner transfer invalidates old enrollment and key scope.
No GitHub subscription or production setting is changed by installing this revision.

Only JSON issues and pull_request events, at most 128 KiB, are accepted.
Set the reverse proxy request body limit accordingly before enabling the
endpoint (the ASGI server may buffer the request before Django reads it).
The raw body is signature-checked and discarded; only compact delivery
identity and work hints are retained. Delivery IDs deduplicate retries;
GitHub signs the body, not the delivery header. A replay under another ID
can at most request a fresh read. Processed delivery IDs are retained for
deduplication; monitor receipt storage before broad enrollment.

The existing minute collector processes up to four enrolled repositories
and 50 receipts each pass, coalescing identical item identities. Issue-only
hints use exact authenticated reads; changed issue projections invalidate
inconsistent membership evidence and queue scoped complete repair. PR hints
use complete bounded reconciliation because the existing PR cache represents
open membership. A successful batch acknowledges only its captured receipts;
failures retain them. Once per 24 hours per enrolled repository, the same
collector repairs missed deliveries using complete bounded reads. Explicit
review requests retain priority; background captures never satisfy a pending
review or extend an unchanged reviewed capture. Changed membership invalidates
the old reviewed request. Exact source checks at mutation admission remain
mandatory; neither hints nor cached metadata authorize a write.

## Repository-only webhook lifecycle candidate (#797)

The owner-bound MCP operations arthexis_webhook_enable, arthexis_webhook_status,
and arthexis_webhook_disable accept exactly {"repository":"arthexis/example"}.
The installed 001 collector CLI accepts
sync-repository-catalog.py webhook enable arthexis/example (or status/disable);
the trusted application-local CLI is arthexis webhook enable arthexis/example.
The 001 CLI derives the owner ID and epoch from its existing private configuration.
The MCP relay derives identity from the existing owner account association and
requires execute scope for enable/disable. No caller-supplied identity, endpoint,
token, secret, or shell command is accepted.

Enable/disable submit a persistent bounded intent, with repeat pending calls
returning the same command ID and conflicting concurrent requests rejected.
Status returns the latest local receipt, not a live GitHub query.
The existing collector consumes at most four requests per cycle after explicit
work and hint refreshes. It verifies the provider owner, exact numeric/name
identity and admin capability and reads a bounded inventory of hooks. No hook
configuration or credentials are retained. A matching hook without ownership
evidence is unmanaged, not adopted. Conflicting hooks are left untouched.

The existing collector has an opt-in native writer (disabled by default).
After separately reviewed installation and explicit operator activation, the
collector claims a single durable request, verifies GitHub owner and numeric
repository identity, checks TLS and both body limits, provisions a fresh scoped
key through the fixed trusted receiver command, and checks signed ping
readiness before registering the fixed endpoint. The key is confined to
runtime memory and the private receiver key store; it never enters MCP,
command arguments, output or the durable local journal. No preexisting secret
is retrieved or transported. The receiver's internal collector command is
restricted to a claimed current-epoch intent, not an arbitrary repository
or path. The normal trusted SSH/OS boundary remains required.

A matching hook without a known managed receipt is never adopted or deleted.
An ambiguous creation remains uncertain; the worker does not repeat POST.
A confirmed creation with a lost callback can be reconciled from the private
nonsecret hook-ID journal. Disable only deletes the exact managed hook and
revokes enrollment and the private key after verified absence. Real delivery
verification uses authenticated GitHub delivery metadata and a matching hint
that was actually reconciled; a ping or skipped hint never qualifies.

The native writer is not active merely by installing code. Production requires
review of the private receiver configuration, owner-local activation and
actual provider delivery evidence. No credentials are copied to ABB.
Do not use this integration as a workaround for denied credential actions.

Threat model: a caller may be unauthenticated, associated with an earlier owner
epoch, read-only, maliciously supply other arguments, target a renamed/retired
repository, or repeat/interrupt a call. The fixed relay and owner-local collector
remain trusted boundaries; no claim is made to isolate arbitrary authorized
OS operators. Requests are fenced by owner epoch and repository identity.
A future approved provider must handle secrets entirely within its authorized
boundary, independently verify current authorization before any mutation,
reconcile ambiguous writes without duplication, and attest delivery against
the existing compact receipt and projection. No raw secrets, hook payloads,
or credential material belong in command inputs, output, or receipt storage.


### Scoped HMAC provisioning boundary

The receiver selects exactly one repository key record using the untrusted
identity from the bounded payload, then authenticates the original body before
accepting a hint. Owner epoch and enrollment are checked again at commit.
Key records use an independently generated 256-bit value, a generation UUID,
and at most one previous key with an explicit expiry (maximum 24 hours).
Missing, unsafe, corrupt or mismatched records fail closed. Rotation does not
restart the application. The prior key is rejected after expiry even if its
record still exists. The authorized installer should remove expired material
from its own retention storage. The store is not a general collector directory
or database backup; protect its parent directories, backups and logs.

The local Python installation contract (webhook_key_install.install) uses
private files, compare-and-swap generation, atomic replace and fsync. Retrying
the same generation and key does not extend the expiry; stale generations and
overlapping rotations are rejected. Its return value contains only nonsecret
receipt metadata. It is not registered as an MCP tool, management command,
network endpoint or shell relay. The internal receiver collector command invokes the installer only for a claimed
request with an exact current owner binding. The 001 native writer generates
new keys and uses the existing authenticated GitHub provider. Production
activation remains separate and requires reviewed private configuration and
actual provider delivery acceptance.
