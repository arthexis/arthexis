#!/usr/bin/env bash
# Build the reviewed controller in isolation; inspect, never deploy the project.
set -Eeuo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/arthexis-ansibler.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
revision=$(cat "$root/.ansibler-revision")
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
git init -q "$work/controller"
git -C "$work/controller" fetch --quiet --depth=1 https://github.com/arthexis/ansibler.git "$revision"
git -C "$work/controller" checkout --quiet --detach FETCH_HEAD
[[ "$(git -C "$work/controller" rev-parse HEAD)" == "$revision" ]]
cmp "$root/bootstrap/controller.sh" "$work/controller/bootstrap/controller.sh"
cmp "$root/bootstrap/controller_probe.py" "$work/controller/bootstrap/controller_probe.py"
for helper in activation writer_observation sqlite_reservation candidate_migration; do
    cmp "$root/bootstrap/$helper.py" "$work/controller/bootstrap/$helper.py"
done
for module in django_migrate sqlite_snapshot; do
    cmp "$root/bootstrap/$module.py" "$work/controller/extensions/gway/plugins/modules/$module.py"
done
python3.12 -m venv "$work/venv"
python="$work/venv/bin/python"
"$python" -m pip install --disable-pip-version-check --require-hashes --only-binary=:all: -r "$work/controller/requirements-runtime.txt"
"$python" -m pip install --disable-pip-version-check --no-deps "$work/controller"
"$python" -m pip check
cli="$work/venv/bin/ansibler"
"$cli" --version
# The JSON includes unresolved conditions, which must remain visible. Nonzero
# exit (including incomplete scans) fails the existing required Quality job.
"$cli" check "$root/ansible" --json > "$work/release.json"
cat "$work/release.json"
"$python" -c 'import json,sys; assert any(d["rule"] == "DEP006" and d["level"] == "unverified" for d in json.load(open(sys.argv[1]))["diagnostics"])' "$work/release.json"
"$cli" check "$root/deployment-checks" --json
"$cli" check "$root/deployment-labs/stage" --json
"$cli" check "$root/deployment/production" --json
# The former consumer-v1 lab launcher required an installed Ansibler CLI.
# Exercise its replacement via the actual native-Ansible bundle below.
sh -n "$root/deploy.sh"
# Ensure the gate really rejects a malformed builtin instead of only starting.
mkdir "$work/negative"
printf '%s\n' '- hosts: localhost' '  tasks:' '    - ansible.builtin.copy:' '        src: input' '        content: conflicting' '        dest: output' > "$work/negative/bad.yml"
set +e
"$cli" check "$work/negative" --json > "$work/negative.json"
status=$?
set -e
[[ "$status" == 1 ]]
"$python" -c 'import json,sys; r=json.load(open(sys.argv[1])); assert any(d["rule"] == "ARG001" and d["level"] == "error" for d in r["diagnostics"])' "$work/negative.json"
# Syntax alone does not execute the playbook, connect to ABB or load inventory.
cd "$work"
printf '[defaults]\n' > ansible.cfg
ANSIBLE_CONFIG="$work/ansible.cfg" ANSIBLE_LOCAL_TEMP="$work/local-tmp" "$work/venv/bin/ansible-playbook" -i localhost, --syntax-check "$root/deployment-checks/readiness.yml"

ANSIBLE_CONFIG="$work/ansible.cfg" ANSIBLE_LOCAL_TEMP="$work/local-tmp" "$work/venv/bin/ansible-playbook" -i localhost, --syntax-check "$root/deployment/production/install.yml"

# This candidate hook is deliberately not an admitted production hook.
# Verify the static analyzer refuses its six typed/dynamic effects until
# the shared owner-binding controller admits them; do not waive real errors.
cp -r "$root/ansible" "$work/candidate"
cp "$root/deployment-labs/django/cut.yml" "$work/candidate/hooks/cut/tasks/main.yml"
cp "$root/deployment-labs/django/seed.yml" "$work/candidate/hooks/cut/tasks/product_seed.yml"
printf '\n- name: Seed product content\n  ansible.builtin.import_tasks: product_seed.yml\n' >> "$work/candidate/hooks/cut/tasks/main.yml"
cp "$root/deployment-labs/django/backup.yml" "$work/candidate/hooks/cut/tasks/sqlite_backup.yml"
cp "$root/deployment-labs/django/verify_backup.yml" "$work/candidate/hooks/post_cut/tasks/sqlite_verify.yml"
cp "$root/deployment-labs/django/verify.yml" "$work/candidate/hooks/post_cut/tasks/django_verify.yml"
# Add candidate backup between the plan and the store write, preserving
# source locations in the separate hook and testing the exact refusal.
sed -i '/^- name: Apply independently admitted/i - name: Retain snapshot\n  ansible.builtin.import_tasks: sqlite_backup.yml\n' "$work/candidate/hooks/cut/tasks/main.yml"
printf '\n- name: Verify retained backup\n  ansible.builtin.import_tasks: sqlite_verify.yml\n' >> "$work/candidate/hooks/post_cut/tasks/main.yml"
printf '\n- name: Verify migrated store\n  ansible.builtin.import_tasks: django_verify.yml\n' >> "$work/candidate/hooks/post_cut/tasks/main.yml"
set +e
"$cli" check "$work/candidate" --json > "$work/candidate.json"
status=$?
set -e
[[ "$status" == 1 ]]
"$python" - "$work/candidate.json" <<'PY'
import json, sys
data=json.load(open(sys.argv[1]))
errors=[(d["rule"], d["span"]["path"], d["span"]["line"]) for d in data["diagnostics"] if d["level"]=="error"]
assert sorted(errors) == sorted([
    ("PHASE002", "hooks/cut/tasks/main.yml", 5),
    ("PHASE002", "hooks/cut/tasks/main.yml", 19),
    ("PHASE002", "hooks/cut/tasks/sqlite_backup.yml", 4),
    ("PHASE002", "hooks/cut/tasks/product_seed.yml", 5),
    ("PHASE002", "hooks/post_cut/tasks/sqlite_verify.yml", 3),
    ("PHASE002", "hooks/post_cut/tasks/django_verify.yml", 3),
]), errors
PY

# Build the exact reviewed collection, verify its static descriptor against the
# pinned consumer references, and exercise the actual product in private stores.
for module in django_migrate sqlite_snapshot; do
"$python" - "$work/controller/extensions/gway/effects/$module.v1.json" "$root/ansible/effects/$module.references.json" <<'PY'
import hashlib,json,sys
from pathlib import Path
raw=Path(sys.argv[1]).read_bytes()
doc=json.loads(raw)
refs=json.loads(Path(sys.argv[2]).read_bytes())
from ansibler.effects import Pin, reviewed
pin=Pin(doc["fqcn"], doc["version"], hashlib.sha256(raw).hexdigest())
contracts=reviewed(pin,raw)
assert refs == {"schema":1,"references":[{"fqcn":pin.fqcn,"version":pin.version,"sha256":pin.sha256,"operation":c.operation} for c in contracts]}
PY
done
export ANSIBLE_CONFIG="$work/ansible.cfg" ANSIBLE_LOCAL_TEMP="$work/local-tmp"
# Package reviewed local inputs. Git is a CI source-selection operation only;
# the resulting exported bundle lacks Git metadata and the Ansibler CLI.
bundle="$work/exported"
mkdir -p "$bundle/bundle/controller" "$bundle/bundle/application" "$bundle/bundle/collections"
git -C "$root" ls-files -z -- apps arthexis bin scripts/publications-provider-bridge.py docs ansible deployment-labs bootstrap .github/scripts/verify_arthexis_django_consumer.py deploy.sh manage.py requirements.txt pyproject.toml VERSION README.md PLAN.md FROZEN_1X_SOURCE.md AGENTS.md | tar -C "$root" --null -T - -cf - | tar -C "$bundle" -xf -
"$work/venv/bin/ansible-galaxy" collection build "$work/controller/extensions/gway" --output-path "$bundle/bundle/collections"
cp "$work/controller/requirements-runtime.txt" "$bundle/bundle/controller/"
"$python" -m pip download --disable-pip-version-check --require-hashes --only-binary=:all: \
  -r "$bundle/bundle/controller/requirements-runtime.txt" -d "$bundle/bundle/controller"
"$python" -m pip download --disable-pip-version-check --only-binary=:all: \
  -r "$bundle/requirements.txt" -d "$bundle/bundle/application"
# Expose only the base Python and ordinary system tools, not the CI CLI.
mkdir "$work/tools"
ln -s "$("$python" -c 'import pathlib,sys; print(pathlib.Path(sys.executable).resolve())')" "$work/tools/python3.12"
export PATH="$work/tools:/usr/bin:/bin"
if command -v ansibler || command -v ansible-playbook; then
  echo "CI bundle fixture unexpectedly exposes installed controller tools" >&2
  exit 1
fi
[[ ! -e "$bundle/.git" ]]
# The bundle cannot accidentally apply to a real deployment target.
if "$bundle/deploy.sh" apply; then exit 1; fi
"$bundle/deploy.sh" lab 2>&1 | tee "$work/fallback.log"
grep -F 'using bundled wheels temporarily' "$work/fallback.log"
# Exercise a different supported controller minor from the application ABI.
# The runtime remains 3.12 even when the controller is 3.13.
reuse_python="${ANSIBLER_REUSE_PYTHON:-$python}"
"$reuse_python" -m venv "$work/reuse-controller"
reuse_python="$work/reuse-controller/bin/python"
"$reuse_python" -m pip install --disable-pip-version-check --require-hashes --only-binary=:all: -r "$work/controller/requirements-runtime.txt"
ANSIBLER_CONTROLLER_PYTHON="$reuse_python" ARTHEXIS_APPLICATION_PYTHON="$work/tools/python3.12" "$bundle/deploy.sh" lab 2>&1 | tee "$work/reuse.log"
grep -F 'Ansible controller: compatible installed environment' "$work/reuse.log"
! grep -F 'using bundled wheels temporarily' "$work/reuse.log"
if [[ -n "${ARTHEXIS_BUNDLE_OUTPUT:-}" ]]; then
  tar -C "$bundle" -czf "$ARTHEXIS_BUNDLE_OUTPUT" .
fi
