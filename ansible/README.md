# Arthexis · Ansibler consumer

`deploy.sh lab` uses the prepared offline deployment bundle and native
Ansible directly. It no longer uses the previous consumer-v1 lab-only
Ansibler CLI. The root launcher supports the disposable Django lifecycle
only; production activation is not yet implemented.
`release.yml` declares the application, mail worker and Drive service as
logical resources. The actual socket-activated Drive instances and writer
roster must be bound by the controller; a template service is not one process.
The existing product database path and active release pointer are observed by
pre/post-cut hooks. The checked-in hooks do not claim runtime identity or
perform a migration. `deployment-checks/readiness.yml` expresses the
application HTTP readiness contract with a bounded loopback probe; it is
checked separately until the typed lifecycle can establish the effect and
execution context. No secrets or inventory are committed.

The existing required **python / Quality** job installs Ansibler 0.8.0 from
an exact reviewed source revision and its hash-locked runtime, validates the
release declaration, all hook files and the readiness playbook, verifies
rejection of an invalid fixture and Ansible syntax. It exercises the root
launcher from an exported bundle. The
controller wheelhouse, application wheels and exact reviewed `ansibler.gway`
collection archive are packaged together before execution. No install-time
GitHub or Watchtower connection, preinstalled Ansible or Ansibler is needed.
No production playbook is applied by CI. The Django consumer fixture executes
only candidate tasks against private disposable databases. All unverified
observations remain visible. Run `bash .github/scripts/check_ansibler.sh`
from a trusted controller with Python 3.12.

## Replacement of the dedicated installer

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

The six files under `assets/systemd/` are the byte-identical product unit
baselines extracted from the reviewed GWay Remote revision linked above.
They are not installed by this PR. Preserve their resource limits, sandboxing,
mail timer behavior, private socket limits and activation guards in the
migration. The controller must resolve the effective relay group and all
other node-dependent values from authority data before applying a unit; the
historical baseline does not grant permission to use it on another host.

## Offline bundle and Django consumer (#983)

The Quality job prepares `arthexis-deploy-lab.tar.gz` from the exact checked
source, with controller and application wheelhouses and the custom Ansible
collection. Extract it on an Ubuntu 24.04 x86-64 host with Python 3.12 and
venv support, then run `./deploy.sh lab`. The launcher creates and disposes
its own temporary interpreters and never accepts a production target. It
performs the native fresh/upgrade migration and verification checks.
The bundle is an integration-test artifact, not a production release.

The candidate hooks and exact installed-module test are in [deployment-labs/django](../deployment-labs/django/README.md). The typed contract is pinned via effects/django_migrate.references.json. The real release remains fenced against unaccredited mutation. CI preserves the static refusal of the staged hooks and rehearses fresh/upgrade, verify, retained backup and idempotence using Arthexis's native graph. Shared lifecycle admission, actual service fencing and recovery remain necessary before the ABB installer can be replaced.
