# EH-06A — fixture-only Ansible deployment planning

Issue #677. A new static apps.deployments domain holds immutable observation
receipts, plans and approvals. Source-owned fictional catalog/inventory only;
no Ansible check-mode run, apply, executable command, remote call, credentials,
installation, enrollment, GWay authorization or production migration.

Fixed catalog v1 references fictional repository IDs, playbook identifiers,
capabilities and a canonical digest. Exact target identity, ownership and
component evidence come from a complete fixture inventory. This is a local
projection, not enrollment, an authoritative device claim or permission to
deploy. The prohibited target cannot be enabled by fixture input. Unknown or
foreign ownership blocks planning. Singleton fixture Remote and AgentOps
install requires verified absence; managed instances must use the update
operation and existing identity. Foreign/unknown components block either.
Real exclusivity and delegated responsibility remain #688/#689/#690 and
must be enforced at the existing approved GWay/controller admission seam
before #678 live acceptance. No second installation is attempted.

Fixture documents accept only strict bounded structural data, exact commit
SHA, UTC observation time and sanitized evidence codes. Immutable delivery
UUID deduplicates exact receipt; altered content conflicts. Latest source
time governs each inventory/probe stream; older arrivals cannot overwrite,
same-time conflicting digests block current state, replay does not refresh
source time. Freshness window fifteen minutes. Current stale/conflicting
claims become unknown; historical claims remain explicitly labeled.
Independent source/staging/activation/runtime/absence evidence follows the
semantics of GWay deployment-evidence v1. Source revision and staged release
never imply activation; activated desired revision never implies healthy
runtime; independent healthy probe does not prove active revision.

Preview binds current accepted package evidence and exact linked merged PR
commit from the catalog repository, fixed playbook/catalog digest, exact
target list, inventory and probe receipts, safe typed vars digest, actor and
owner epoch. Canary requires the single designated fixture canary. Rollout
preview is explicitly blocked until later canary acceptance contract.
Unsupported check mode is a blocker. Even a supported check mode is only a
static planning capability, never a claim that a real check run or diff
occurred. Only the harmless fixture profile variable is allowed; raw
credentials, arbitrary host selectors, shell, paths and extra vars are
not accepted. Raw vars are not returned in preview or inspect.

Freeze requires exact eligible preview digest and command UUID. Immutable
plan stores the safe normalized variables privately for revalidation.
Explicit owner approval requires the same plan digest and current evidence.
Changed package, owner epoch, catalog, observations or expiration invalidate
eligibility; history is preserved. Plan approval is local procedural intent,
not dispatch or provider admission. No apply API exists. Shared services
are intended for manual and MCP parity #691. No OCPP modifications.

Each observation pins the exact catalog digest at ingestion. A changed catalog makes earlier evidence historical only; stale or conflicting inventory does not assert current ownership. Stored plan digest and owner attribution are verified before returning inspection data.
