# One-time transition kit

Package only import_once.py and contract.json together. Use Python 3.12 and
Django 5.2.12. The kit has no project imports. It accepts the exact schema and
migration ledger built by c4331a80ca0bbc2229beb9a54f763d542f311873.
Rehearse from this checkout with that commit available locally using
`python transition/v4/rehearse.py`. This uses synthetic data only.

After independent approval and fencing, supply a verified offline snapshot,
a trusted empty 4.0 database created by migrate alone, and a new directory
under a private encrypted parent. Keep the same directory for the attempt.

    python import_once.py snapshot.sqlite baseline.sqlite private-attempt

Never use a live database. Never use a candidate after nonzero exit. The
exclusive directory reserves the attempt even after interruption. The tool
cannot prevent an operator choosing another directory. Bind snapshot digest
and attempt in the external cutover record. Retain that record across rollback.
No automatic activation or retry.

The private report covers transformed rows in PK order and both file digests.
All retained PKs and FKs are identity mappings except user/group permission
edges translated via app, model and codename. Grants belonging to models absent
from the verified 4.0 content-type catalog remain in the complete private
archive and are counted separately in the private report. Unmapped grants on
retained models abort for review rather than silently change permissions.
Django metadata is rebuilt. Sessions and one-use pairings expire. The complete
0400 archive includes old audit logs, delegated grants, commercial, energy,
feedback, erasure and retired coordination records. No public archive route.
Escrow separately with verified restore, restricted custodians, retention
and erasure review including backups. A file mode alone is not immutable storage.

Keep old socket, instances, workers, timers and web fenced. Reconcile pending
mail and external requests before the snapshot. Compare private reports,
review visibility, real permissions, 365 dates, historical links, old receipts
and recovery independently before atomic release/store activation. Failures
before opening writers require reverting both pointers under the fence.
After opening, fence again and retain newer writes for forward recovery.
Never restore over newer content. Ordinary releases never run the kit.

## P1 on the local ABB backup (#992)

The approved transition runs the inventory automatically after restore
verification, before copying retained rows. Use a fresh private attempt
directory outside the release, static roots and web service's readable
paths, for example under /var/lib/arthexis/archive/pre-4.0/ with an
independent custodian. No fixed host path or production target is built in.
Never download the database to inspect it. Keep an independently protected
recovery copy under the approved retention and erasure policy.

For a separate review of an already verified, closed, standalone backup,
use a new directory. This mode performs no import and creates no candidate.

    python import_once.py --inventory private-attempt/archive.sqlite private-review

Use only a standalone snapshot without WAL, SHM or journal sidecars. If
sidecars exist, obtain a consistent backup again. Never delete sidecars.
The input opens read-only. The tool verifies the pinned schema, migration
ledger, integrity and foreign keys. The private manifest.json records the
snapshot digest, counts per application and framework table (including
junctions), bounded counts by state, unprocessed hints and unresolved
handoffs. Unknown statuses are grouped as `other`. Review these and any
pending or uncertain work before activation. Historical checkpoint and
effect counts are not evidence of live tasks. Neither mode polls services.

In the completed import directory verify `sha256sum -c SHA256SUMS` and
compare the archive digest with independently retained evidence. The sums
include the archive, manifest, private report and unactivated candidate.
Keep the manifest and all files local and private. Report only the reviewed
aggregate outcome. An interrupted attempt or a manifest alone never approves
activation. A subsequent import always inventories its own restored backup.

#983 owns independent checks of running instances, writers, queues, sockets,
timers, scheduled consumers, external registrations and recovery. Confirm
those gates before taking the final snapshot and again before reopening
writes. Ordinary installs and future releases do not execute the kit.
