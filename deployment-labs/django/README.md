# Arthexis native Django consumer rehearsal (#983)

These are candidate product-owned lifecycle hooks, exercised by the
root `deploy.sh lab` standalone bundle. They are not a production entrypoint. They call the installed
`ansibler.gway.django_migrate` module through the application's pinned
Django interpreter, and the native `ansibler.gway.sqlite_snapshot` module
for the independently pinned before-image. The production hook remains empty until Ansibler's
trusted lifecycle binds the independently observed owner paths, revision,
attempt, service/timer/socket quiescence and backup/plan digests.

The real application graph is checked in two disposable standalone SQLite
images: a prepared empty store and a partially migrated 4.0 annual
schema with synthetic data. CI runs the exact candidate tasks in check
mode, captures the backup using the actual native snapshot module (including
check mode and repeat no-op), applies the native graph with independent
pre-image/plan pins, verifies the retained before-image independently,
verifies with Django's backend (including connection-registered SQLite
functions), repeats the operation as a no-op, and checks retained backup,
integrity and the synthetic data. There is no network service, ABB
inventory, actual credential or production data. The fixed product seed runs only with a disposable
public-web environment, no configured admin or email transport, and the same
verified before-image. Repeat seed must preserve a synthetic editorial change
and leave database bytes unchanged. The seed hook remains unadmitted by the
static policy until its effects are bound to the actual controller.
The fixture's empty SQLite preparation is not a production store creator.

CI also overlays these hooks into a temporary copy of the actual release
tree and **must refuse** phase approval at exactly the six unresolved
module effects. The real checked-in production tree must continue passing
its normal checks. The reviewed descriptors and references do not substitute
for actual phase admission or service fencing. A later increment must
connect the shared controller and recovery adapter before promoting these
tasks into the release. No duplicated deploy script or direct activation.

The lab crashes an uncommitted SQLite transaction on a private copy and
verifies rollback plus integrity of a separate restored before-image. No
live store is overwritten. A crash during real systemd activation, dynamic
socket quiescence and recovery after reopening writers remain unverified.
