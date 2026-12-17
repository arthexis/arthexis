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


## GWay owner association rotation (GWay Remote #725)

The current owner's authenticated Workbench contains **GWay owner associations**.
This is a local association replacement, not issuance or proof of external
authority. Use the existing independently authenticated Watchtower administrator
and passkey-controlled combined issuer to verify the replacement public root ID
and its read/execute scopes out of band. Never enter a bearer, OAuth token,
credential digest or private key in this form. Reconnecting with an existing
valid associated root is preferable and requires no replacement.

The owner explicitly selects an active GWay association and confirms the
independently verified replacement root. The command uses the current owner
epoch and account version, validates the exact 24-hex public root ID and replaces
one association atomically through existing governance link/revoke services.
A peer superuser, delegate, stale form, duplicate or previously revoked subject
cannot replace it. The previous row and its credential reference remain
historical; the new row does not inherit that reference. Existing owner,
epoch, execution bindings, observations, grants and historical receipts are
not modified. There is no parallel active overlap for the selected association.

Arthexis records the owner's association decision, not an assertion that
Watchtower issued or authorized the replacement. Each real provider request
must still pass the fixed authenticated relay and independently verified scope.
After replacement, reconnect through the normal OAuth flow and verify the
owner-bound observation plan with the new root before any refresh. If readback
fails, stop and use independently authorized owner administration; never
automatically reactivate an old root, replay an execution or reset the owner
epoch. Retirement of an old bearer at Watchtower is a separate operator action
after successful readback. This source change does not issue credentials,
extend scopes or rotate any production account.
