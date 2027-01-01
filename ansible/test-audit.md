# Deployment test audit at the first Ansibler increment

Arthexis main at `eb1358f8` contains no `deploy.sh` and no Ansible playbook
before this increment; the YAML files in the tree are GitHub Actions and
its configuration, not playbooks. `install.sh` remains the application
installer. The disabled legacy workflows explicitly direct deployment to
GWay Remote, which owns the current ABB controller.

| Existing test group | Decision |
| --- | --- |
| `test_watchtower_readiness.py` | Remove two assertions duplicated verbatim in `test_watchtower_recipe.py` (readiness child and Arthexis child). Keep bounded retry assertions against the still-present `.rx` recipe until that entry point is retired. |
| `test_watchtower_recipe.py`, `test_remote_safety.py` | Retain `.rx` composition, public health, DNS separation, credential absence and reconciliation behavior; Ansibler does not parse Gway recipes. Retire these tests with their corresponding recipe only after the consumer migration. |
| `test_install_python.py` | Retain: runs the real installer with an unsupported interpreter in an isolated fixture and verifies no changes; static YAML analysis does not cover shell runtime. |
| `test_recovery_arthexis.py`, `test_watchtower_service_migration.py`, `test_watchtower_outcome.py` | Retain: recovery evidence, service migration, and acceptance behavior not established by a static check. |
| `test_native_pr_state.py`, `tests/workflow/test_legacy_deployment_disabled.py` | Retain: GitHub workflow/PR guards not covered by Ansibler. CI Base independently checks triggers. |
| `tests/apps/deployments/test_plans.py` | Retain: product-domain fixture plan/catalog behavior, not an actual playbook test. |

The removed assertions are covered by existing tests, which continue to
run. Do not add Arthexis-specific assertions that merely duplicate
Ansibler's generic parsing, argument contracts, release declaration or
phase rules. As [#983](https://github.com/arthexis/arthexis/issues/983)
replaces the real lifecycle, repeat the audit against each new hook and
shared launcher, including the controller-owned checks in GWay Remote;
remove only checks with demonstrated replacement evidence. Keep tests
that apply product-specific arguments, exercise application migrations,
prove recovery, or verify independently observed runtime state.
