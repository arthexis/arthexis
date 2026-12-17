# EH-02C: Owner-first governance

Issue #683. No change to Django authentication, existing OCPP accounts,
GWay scopes or provider deployment. Select a primary owner explicitly using
an independently authorized local operator:
`python manage.py governance_owner <existing-active-superuser-id> --confirm-local-operator`.
Recovery uses the same local command with `--recover-epoch <current-epoch>`;
it does not create a user, issue credentials or grant remote execution.
This command is a trusted OS-operator boundary, not a remote endpoint.
Bootstrap/recovery audit records mark local-operator origin and OS UID where
available; their actor field identifies the selected account, not a claim
that the new owner authenticated the recovery.
Do not grant node shell to constrained collaborators.

New governance capabilities and configuration writes require a selected primary
owner; uninitialized instances fail closed. Existing OCPP accounts and legacy
application administration are unaffected. Configuration writes require the
designated active superuser or an exact explicit task grant for the registered
record-update operation. Once initialized, the sigil resolver accepts only the
selected owner until trusted delegated context assembly is implemented. Owner review and
publication need no second identity. Existing Django Admin for legacy apps is
unchanged; no new governance or configuration model is registered in Admin.

Grant scope is exact operation/resource pairs (no wildcard or cross-product),
recipient, task, owner epoch and expiration (up to 30 days). Only the owner
can grant or revoke, and recipients must be active non-staff, non-superusers.
A trusted adapter binds the authenticated actor and task; callers must never
construct a privileged actor, pick another user's identity, or use a grant ID
as a bearer credential. Recovery increments the owner epoch and invalidates
all older grants and account associations. Grant revocation and local admitted
writes serialize through a short SQLite transaction; audit and domain state
commit together. Read-only admission evidence is not a reusable authorization;
recheck at each continuation and before effects. Already committed effects
are not undone by revocation. No network or provider invocation is allowed
inside this local transaction.

ExternalAccount records an owner-approved provider and stable subject with
an optional opaque UUID reference to an independently managed credential.
No tokens, secret values, automatic connection, validation of provider
entitlements or secret retrieval; local revocation is not external revocation.
Existing GWay/AgentOps and GitHub admission must independently authorize each
future action. No external dispatch service exists in this increment.

The first integrated grant is configuration.record.update (exact record ID);
configuration.record.read is exposed through a bounded read service returning
only configured scalar values and record revision/version, not relation targets.
Delegated edits cannot change relation links. Configuration fields are not a
secret store; do not put credentials into these values.
Do not use delegated identity with legacy generic ORM/admin paths or caller
constructed sigil scopes. Full integration of sigil context assembly,
workflows, provider verification, authenticated principal binding, manual
Workbench and MCP operation catalog/adapters remains under #669, #670, #673
and #691. This is not a claim of whole-platform containment against a
privileged host/database operator. No provider activation or deployment.

Recovery also invalidates unpublished configuration reviews and increments their draft versions; published history is preserved.


## Stable GWay operator identity (GWay Remote #725 / #1096)

The GWay relay supplies the same authenticated operator principal across new
operator bearer issuance, OAuth reconnect and refresh. Arthexis does not
authenticate or store bearers and does not change owner epoch or account
associations on ordinary credential renewal. A stable ID matching the existing
ExternalAccount requires no migration; use the existing owner-bound operations.

Watchtower's ordinary `sudo gway-remote bearer issue --days 30` initializes
the stable identity automatically on first issuance. If it reports ambiguous
historical execute roots, the owner can see the existing public subject on the
Workbench identity page and use `--adopt-existing-root` once. This preserves
the existing association without changing Arthexis. No passkey is required
for local console issuance.

If independent Watchtower/Arthexis evidence establishes a mismatch at initial
migration, the authenticated current owner can use the Workbench **GWay operator
identity** page to migrate one association exactly once. Verify the enrolled
stable public root out of band first. Never enter a bearer, token, digest or
private key in this form. This is not an alternative to Watchtower admission.
The service uses the existing owner lock, exact current epoch/account version,
and atomic governance link/revoke services plus an immutable migration event.
The historical association and opaque credential reference remain preserved;
no automatic receipt transfer, grant, owner reset or scope elevation. Peer
superusers, delegates, stale forms and repeated migration attempts are denied.
Once completed, the page displays association information without another form.

The replacement is a local owner association decision, not a claim that an
external credential is valid. Reconnect normally and verify an authenticated
observation plan before any refresh. If readback fails, stop for independent
owner review; do not replay, reset the owner epoch, reactivate old associations
automatically or repeat migration. Retiring a provider bearer is separate and
requires independent authorization. No routine association rotation mechanism
is introduced. The GWay source PR retains legacy single-scope enforcement,
and the Arthexis receiver remains unchanged. No production migration or
credential issuance is authorized by this source change.
