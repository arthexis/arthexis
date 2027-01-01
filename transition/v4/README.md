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
edges translated via app, model and codename. Unmapped grants abort for review.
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
