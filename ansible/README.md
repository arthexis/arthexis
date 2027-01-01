# Arthexis · Ansibler consumer

First increment: the product-owned read-only HTTP readiness check used by
`deploy/ready.rx` is also represented as an Ansible playbook. It checks the
loopback endpoint, sends the configured Host header, retries and requires
HTTP 200 plus exactly `{"status": "ok"}`. The deployment controller provides
`arthexis_health_port` and `arthexis_health_host`; no inventory or secrets
are stored in this repository.

The existing required **python / Quality** job installs Ansibler 0.8.0 from
an exact reviewed source revision and its hash-locked runtime, runs
`ansibler check ansible/ --json`, verifies rejection of an invalid fixture,
and checks Ansible syntax. No playbook is applied by CI. The complete scan
report remains visible, including unverified dynamic expressions. For a
trusted controller with Python 3.12, run `bash .github/scripts/check_ansibler.sh`.

## Deployment migration boundary

This is an actual application readiness contract, not a replacement for the
ABB installer. GWay Remote still owns admission, release staging, actual
service supervision, Django migration/backups, provider registration,
activation and restoration. The historical `.rx` recipes and production
route remain unchanged. Ansibler's current deployment launcher supports
only accredited disposable rehearsals. A separate reviewed increment must
bind the real lifecycle and the complete service/DB writer inventory to
Ansibler's typed controller contract, including a Django migration adapter
(not replaying Django migrations as SQLite scripts). Validate installation,
upgrade and rollback on disposable data before switching the existing
manual GWay deployment entry point. Do not introduce another deployment
trigger or claim a static check proves the effective ABB state.
