# INTERCAL browser pairing (initial workbench pilot)

This is an additive, default-unenrolled account path. Existing GWay provider
operations retain their current canonical owner authority. Enrollment does not
increase scopes, establish a new GWay credential, or make INTERCAL a Django
superuser. Governance events retain the canonical owner and separately record
the operator and channel. Historical rows are marked legacy rather than
retroactively claiming a browser or MCP origin. Anyone using the same enrolled GWay connection or
paired browser session is attributed to that identity; attribution is not proof
of who physically clicked a control.

## Enable after reviewed deployment

The independent local OS operator must verify the active owner epoch and exact
existing GWay external-account ID/version. Do not use a new subject, disclose an
OAuth credential, or run owner recovery to enable pairing.

    python manage.py operator_pairing enroll --account-id <id> --expected-epoch <epoch> --expected-version <version> --confirm

The command creates an active staff identity named INTERCAL with no usable
password, email, group membership, direct permissions, or superuser flag. It
refuses to take over a conflicting account. Repeating enrollment against the
same valid binding returns the existing binding.

In the Dot's shared browser, open /workbench/operator-login/ over the canonical
HTTPS site, while signed out. Select Start new pairing. Read the pairing ID from
that exact browser, and call arthexis_browser_authenticate on the existing
authenticated execute connection, with only challenge_id. Do not approve an
unrequested or externally forwarded challenge. Select Complete sign-in in the
same browser; a new browser or cookie jar cannot consume the request.

The approval expires after two minutes; session lifetime is thirty minutes
absolute. Start a fresh pairing whenever login is needed again. There is no
password to recover or token to paste into chat. The initial browser admission
is deliberately limited to Products and Drive inspection, with all existing
approved MCP operations available separately. Identity administration, generic
model administration, and browser mutations are denied pending separate review.

Revocation is local-only:

    python manage.py operator_pairing revoke --binding-id <id> --expected-epoch <epoch> --confirm

Revocation fences both the paired browser and that enrolled MCP association.
Re-enroll explicitly to resume. Revoked association, changed owner epoch,
changed account version, or changed user privilege also invalidate pairing.
No fallback to unattributed owner admission after a binding is revoked.

## Human account and retiring the legacy administrator

First verify email recovery to the existing uniquely registered address (using
the current human owner), a successful login after recovery and a working
independent local maintenance path. Reconcile any deployment/bootstrap username
configuration with arthexis; do not activate this change if an installer would
re-create admin or fail the next deployment. Then, locally:

    python manage.py operator_pairing rename-human --expected-epoch <epoch> --expected-username <current-name> --recovery-verified --confirm

The local command requires a healthy recovery delivery configuration and an
existing usable human password. It changes only the current owner username,
preserving the exact primary key, email, owner epoch, context namespace,
associations, and historical receipts. A disabled, passwordless, unprivileged
admin name is reserved. A conflicting active admin or arthexis identity is
rejected, not disabled automatically. Verify email recovery, arthexis login,
INTERCAL pairing and the next ordinary deployment; keep an independent local
recovery path throughout. The migration itself does not perform enrollment or
rename any account.
