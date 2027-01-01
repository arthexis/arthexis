# ABB installer migration map (#983)

Baseline: the successful `c4331a8` Arthexis activation on ABB used Remote
[`de4850e`](https://github.com/arthexis/gway-remote/tree/de4850e37f0a647cb2a2d0eaa21bfdd278a9ef94/deploy/abb),
workflow run [53127611196](https://github.com/arthexis/gway-remote/actions/runs/53127611196).
This map is about the application installer. It does not replace the Remote
transport, its admission or the host-owned OCPP/ingress provisioning.

| Existing responsibility and source | New owner / acceptance |
| --- | --- |
| `arthexis-main-admission.py`, `reconcile-arthexis-main.sh`, application declaration and receiver | Remote obtains the approved source and records the resolved revision, dispatches the product's committed launcher once, and correlates its receipt. Preserve existing manual workflow and error handling. |
| `arthexis.yml`: explicit host/operator admission and private `runtime.env`, optional site/mail config, ownership | Transport and local Linux execution authority; product configuration contract. Verify effective local ownership and safe config without exposing secrets. No duplicate source revision/branch gate in local launcher. |
| `arthexis.yml`: group/user, service data/root/backup directories | Generic native Ansible account and directory tasks with authority-provided values. Fresh install and upgrade must preserve existing data and configuration. |
| `arthexis.yml`: source acquisition, release marker, venv and wheels | Remote acquires source; local Ansible stages already available source and installs the offline bundle into that release's own venv. A failed stage must not become the active release. |
| `arthexis-activate.py`: isolated `collectstatic`, completion marker and managed static tree | Product native stage hook, with actual application interpreter and isolated empty database; retain production sandbox and root publication/ownership checks. |
| `arthexis.yml`, `arthexis-drive.yml`: web/mail/Drive unit and socket/timer assets, resource slice | Product-owned unit assets and stable `current/bin` entrypoints (#986); generic systemd install/observe/fence/restore, not a shell installer. Resolve relay identity from verified host configuration. |
| `arthexis-activate.py`: activation lock, durable pending marker, stop mail scheduler/worker and web, check writer quiescence | Generic lifecycle adapter needs exclusive durable attempt, actual effective service policy, inhibit Drive socket and all template instances, timer, mail and web; independently prove empty writer cgroups. Do not claim static declaration proves stopped writers. |
| `arthexis-activate.py`: SQLite backup, generation classification, Django migrate/seed, integrity | Generic verified backup + native `ansibler.gway.django_migrate`; product generation/seed and integrity checks using the real Django backend; never run arbitrary SQL or import an unmanaged database. |
| `arthexis-activate.py`: release pointer, HTTP readiness, active PID/cwd and loopback listener identity, timer recovery | Generic publication/recovery and product readiness; verify matching release and unit assets, current/previous, prior service/timer/socket state and fresh/upgrade/rollback compatibility. |
| `arthexis-drive.yml`: reconcile socket, private authenticated discovery and provider manifest | Preserve existing owner-bound local socket admission and schema validation; verified registration only after healthy release, not part of generic transport authorization. |
| `arthexis-activate.py`: failure path, retained failed data/sidecars, backup restore, old release readiness and durable marker | Generic pre-activation recovery only with independently verified backup and stopped writers; retain old assets and state, no replay of uncertain mutation. |
| `install.sh`: standalone development venv, generation classification, migrate/seed, optional reconciliation import | Retire only when native package and lifecycle parity covers this local workflow, keeping the explicit legacy reconciliation import separate from default installation. |
| `arthexis-ingress.py`, `arthexis-intercaller.py` | Preserve separate host-owned ingress/TLS and optional Intercaller installation; they are not implicit product installer tasks. The normal deployment must not modify these or OCPP. |
| `arthexis_activation.py`, `arthexis_content.py`, `arthexis_supervisor.py` and receiver evidence | Keep current proven transport/receipt and review existing isolation tests; do not adopt a dormant integration or treat synthetic evidence as host accreditation. |

## Native staging increment

`deployment-labs/stage/site.yml` uses native Ansible operations to prepare a
local source capsule, extract it into a private release, install offline
application wheels into its own venv, verify dependencies and collect
Django static assets with an in-memory database. `deploy.sh lab` now uses
this staged release for the native migration and actual loopback service
entrypoint checks; there is no second fixture-created application venv.
Source acquisition is not part of the installer, and no `.git`, host service
or database is needed. The staged `bin/` and unit assets remain versioned.

This playbook is explicitly a disposable staging candidate, not the full
production installer: it does not create the real account/directories,
install/replace live units, validate installation ownership, enforce the
production static sandbox, publish `current`, or open real writers. The
existing product release declaration stays unchanged, and the development
static checker records unresolved native staging effects rather than bypassing
phase admission. All unresolved steps remain in #983 until independently
accredited.
