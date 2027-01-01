# Arthexis · Ansibler consumer

`deploy.sh lab` uses the prepared offline deployment bundle and native
Ansible directly. It no longer uses the previous consumer-v1 lab-only
Ansibler CLI. The root launcher supports the disposable Django lifecycle
only; production activation is not yet implemented.
`release.yml` declares the application, mail worker and publications service as
logical resources. The actual socket-activated publications instances and writer
roster must be bound by the controller; a template service is not one process.
The existing product database path and active release pointer are observed by
pre/post-cut hooks. The checked-in hooks do not claim runtime identity or
perform a migration. `deployment-checks/readiness.yml` expresses the
application HTTP readiness contract with a bounded loopback probe; it is
checked separately until the typed lifecycle can establish the effect and
execution context. No secrets or inventory are committed.

The existing required **python / Quality** job installs Ansibler 0.8.0 from
an exact reviewed source revision (candidate a007e9e, maintained Core 2.21.7) and its hash-locked runtime, validates the
release declaration, all hook files and the readiness playbook, verifies
rejection of an invalid fixture and Ansible syntax. It exercises the root
launcher from an exported bundle. The
controller wheelhouse, application wheels and exact reviewed `ansibler.gway`
collection archive are packaged together before execution. No install-time
GitHub or Watchtower connection, preinstalled Ansible or Ansibler is needed.
The committed bootstrap helper prefers an already installed controller matching
the exact lock, otherwise warns once in the local journal and uses verified
offline wheels. CI exercises the real launcher in both modes. The production
transition entrypoint and data models are unchanged.
No production playbook is applied by CI. The Django consumer fixture executes
only candidate tasks against private disposable databases. All unverified
observations remain visible. Run `bash .github/scripts/check_ansibler.sh`
from a trusted controller with Python 3.12.

## Replacement of the dedicated installer

See the [ABB migration map](abb-migration.md) for the exact current installer responsibilities, destination contracts and cutover evidence.

The active ABB path is currently owned by GWay Remote at
[de4850e3](https://github.com/arthexis/gway-remote/tree/de4850e37f0a647cb2a2d0eaa21bfdd278a9ef94/deploy/abb).
It maintains `arthexis.yml`, the guarded activation script and the Drive
provider recipe. These must ultimately be replaced by shared Ansibler
lifecycle operations and Arthexis-owned hooks, not by a second bespoke
installer. Existing `install.sh` and GWay Remote deployment remain active
until [#983](https://github.com/arthexis/arthexis/issues/983) proves parity.
The shared production lifecycle remains incomplete; the standalone bundle
exercises real native Ansible/Django operations only on disposable stores.
This real provider declaration cannot yet be used to apply a live deployment.
Do not bypass this limitation or execute individual hooks to work around it.

| Current ABB responsibility | Replacement |
| --- | --- |
| Revision admission, trusted source/staging and complete marker | Generic Ansibler release contract and existing GWay admission/receipt boundary |
| Service/group, slice, unit/timer templates and startup | Generic verified systemd lifecycle and declarative application assets, including actual Drive template/socket |
| Private configuration and active state | Independent read-only authority and revision evidence, no secret transport |
| Stop/drain writers, backup, migrate, seed, activation and restore | Shared Ansibler fencing, backup/publication/recovery; typed Django adapter for its own migration graph and seed, with independent verification |
| Drive registration and loopback health | Existing GWay provider registration contract plus Arthexis readiness hook with verified effective identity |

Do not replay Django migrations as SQL scripts. Do not delete the previous
installer before a disposable fresh install, upgrade, interruption and rollback
prove parity, including preserved database and private configuration and unchanged
unrelated services. The eventual cutover retains the existing owner-only manual
entry point, with no push-to-main or parallel release mechanism. See
[test audit](test-audit.md) for redundant tests and remaining evidence.

The six files under `assets/systemd/` retain the product unit baselines
from the reviewed GWay Remote revision linked above, with the three
`ExecStart` directives now bound to the product entrypoints. They are not
installed by this PR. Preserve their resource limits, sandboxing,
mail timer behavior, private socket limits and activation guards in the
migration. The controller must resolve the effective relay group and all
other node-dependent values from authority data before applying a unit; the
historical baseline does not grant permission to use it on another host.

## Stable service entrypoints

| Unit | Executable in the active release | Runtime behavior |
| --- | --- | --- |
| `arthexis.service` | `current/bin/arthexis-web 8888` | Loopback Daphne ASGI server |
| `arthexis-mail.service` | `current/bin/arthexis-mail` | Bounded Django oneshot, scheduled by `arthexis-mail.timer` |
| `arthexis-publications@.service` | `current/bin/arthexis-publications` | Private socket-activated Django session, launched by `arthexis-publications.socket` |

`release.yml` declares stable current/previous paths. The wrappers resolve
their own release and use its Python environment; they do not invoke
Ansibler, Git or the network to find their installation. Each `exec`
preserves process identity, exit status and standard streams. The unit
identity, sandbox, activation conditions, socket peer checks and deadlines
are unchanged. A release predating these entrypoints must restore its
matching old unit assets if rolled back; no first-cut rollback parity is
claimed yet. The generic lifecycle must still account for every live
`arthexis-publications@…` instance and inhibit the socket as well as the mail
timer before stopping writers. Declaring the logical publications service does
not make its dynamic instances an ordinary single unit.

The disposable Django fixture exercises a real loopback web start,
readiness response and graceful stop, runs the actual mail worker on an
empty private store, and verifies that publications rejects an uninstalled
context. This is not an accreditation of the host systemd or private
publications relay; those remain guarded until the real lifecycle integration.

## Offline bundle and Django consumer (#983)

The Quality job prepares `arthexis-deploy-lab.tar.gz` from the exact checked
source, with controller and application wheelhouses and the custom Ansible
collection. Extract it on an Ubuntu 24.04 x86-64 host with Python 3.12 and
venv support, then run `./deploy.sh lab`. The launcher creates and disposes
its own temporary interpreters and never accepts a production target. It
first prepares a release through native Ansible staging (local source, offline
venv, static assets), then performs the native fresh/upgrade migration and
verification checks from that release.
The bundle is an integration-test artifact, not a production release.

The candidate hooks and exact installed-module test are in [deployment-labs/django](../deployment-labs/django/README.md). The native migration and snapshot contracts are pinned via effects/django_migrate.references.json and effects/sqlite_snapshot.references.json. The bundle includes collection 0.3.0; only standalone DELETE-mode SQLite fixtures are accredited. Actual production journal mode, writer quiescence and custody are separate cutover requirements. The real release remains fenced against unaccredited mutation. CI preserves the static refusal of the staged hooks and rehearses fresh/upgrade, verify, retained backup and idempotence using Arthexis's native graph. Shared lifecycle admission, actual service fencing and recovery remain necessary before the ABB installer can be replaced.

## 4.0 manual review and transition

Use the existing manual **python / Quality** workflow on the reviewed
revision to build and run the offline lab. Extract its lab artifact privately
and run `./deploy.sh lab`. The upgrade case starts from a partially applied
4.0 graph. It cannot convert 2.x. The separate transition artifact and
[offline procedure](../transition/v4/README.md) are for that boundary only.

Do not register this bundle in ABB. Before cutover Remote must attest
the new publications bridge and independently review the execute-only
`approve_browser` command. The latter accepts a single browser challenge,
never a principal or scope from the browser. Its process environment must
come only from an authenticated trusted relay. It is absent from MCP discovery.
The six legacy annual wire names remain stable. No other Drive calls survive.

Before a first transition, independently inventory and fence the old Drive
socket and every instance, all web and mail writers, timers and any queue
consumers. Retain old units and release for rollback. Verify new socket and
writer membership separately. Repo/GitHub owns repository state and workflows,
CI Base owns checks, Remote owns dispatch and receipts and Ansibler owns
local lifecycle validation. Only a separately authorized manual operation
may switch pointers or reopen writers. No activation is available here.

The schema 3 declaration binds the Accept=yes publications socket to its
dynamic service family. The controller pin is the merged Ansibler #35
revision. Quality requires DEP006 to stay visible until independent evidence
proves the socket and all its sessions quiescent.

### P1 and service evidence

The separate [4.0 transition kit](../transition/v4/README.md) inventories
the local verified backup on ABB. Routine deployment must neither invoke
the importer nor transfer its private reports. Keep the archive outside
the staged tree and deny the web and publications identities access.

For #983 independently observe the effective writer roster, pending queues,
timers, scheduled consumers, socket instances, cgroups and external relay
registrations. Record evidence of quiescence before the final snapshot,
then verify the surviving services and registrations before reopening writes.
A zero count in the #992 manifest cannot satisfy a service check.

### Conditional store preparation (#983, #992)

Run the native snapshot and independent verification under the installation
writer fence **before** any Django migration plan on an unknown store.
Use deployment-labs/django/prepare.yml with the existing snapshot bindings
and a fixed private custody directory per installation. The application
interpreter must be in the release venv. The controller passes the verified
before-image and its independently observed digest, never the live database.
The task invokes `deploy.sh prepare-store BACKUP SHA256 CUSTODY` and logs
no database values. There is no operator-selected migration flag.

* `fresh` requires a prepared empty SQLite file. Continue the normal graph.
* `current` requires a generation 4 store with its baseline migrations.
  Continue the normal graph without loading or requiring the kit.
* `prepared` means the verified generation 2 backup went through P1 and
  import. The externally packaged kit must be staged at transition/v4 in
  the private preparation checkout only. Both files are digest pinned.
  Verify pre-4.0/prepared.json against the retained backup and candidate.
  Use a **copy** of verified/candidate.sqlite in the activation plan and
  leave the original backup and evidence private and unchanged. Never
  apply the new migration graph to the old database. Do not reseed the
  imported copy before validating its historical publication evidence.

Treat all other outcomes as failed preparation. Keep the previous database
and release selected, preserve the reserved pre-4.0 directory and reconcile
under the fence. A second legacy attempt in the same custody root fails even
after interruption. A current backup skips conversion. The prepared receipt
does not authorize activation, service changes or reopening writers.

The reviewed Ansibler checkout is selected by `.ansibler-revision`. The lab application wheelhouse is built for Python 3.12; the application venv uses that interpreter independently of the controller (which may use Python 3.13).
