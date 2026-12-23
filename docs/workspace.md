# Workbench coordination and historical records

Under #839 the owner overview shows current GitHub observations, delivery
evidence, active Drives and historical closures. Use GitHub for PR review
and merge decisions. Existing in-scope PR links show recorded checks and
the native GitHub URL. An old action parameter cannot generate a prompt.

The owner-only /workbench/workspace/ route retains GET pagination, catalog
filters, recorded milestones, workflow links and context exports. The page
has no capacity or planning controls. Authenticated submissions with valid
CSRF protection return HTTP 410. The read-only inbox still supplies evidence
links for Packages. ReleaseTrain, checkpoint history, and owner authorization
continue to use their existing contracts.

## Recorded workspace state

The dashboard reads existing selections, reservations, policies and dependency
edges. It defaults to three slots when no policy exists. Reading it creates
no rows. Planning commands and the attention projection were removed in #839.

Dispatch and deployment still check prerequisites. Completion requires a
successful terminal transition for the current subject version and valid
evidence for child groups. Changing the subject invalidates that evidence.
The dashboard reports incomplete prerequisites, stale issues, occupancy
and workflow status in pages of up to 50 demands and repositories.

The inbox keeps recorded requests and execution follow-up. Legacy approval
bookmarks open the deployment archive at the same cursor. The archive lists
all recorded plans, including previously approved plans. Use the package
detail page for its frozen plan references. No approval queue remains.
