#!/usr/bin/env bash
# Build the reviewed controller in isolation; inspect, never deploy the project.
set -Eeuo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/arthexis-ansibler.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
revision=9bb5e62d9c958398693915fd1e167f6430ad9ee7
git init -q "$work/controller"
git -C "$work/controller" fetch --quiet --depth=1 https://github.com/arthexis/ansibler.git "$revision"
git -C "$work/controller" checkout --quiet --detach FETCH_HEAD
[[ "$(git -C "$work/controller" rev-parse HEAD)" == "$revision" ]]
python3.12 -m venv "$work/venv"
python="$work/venv/bin/python"
"$python" -m pip install --disable-pip-version-check --require-hashes --only-binary=:all: -r "$work/controller/requirements-runtime.txt"
"$python" -m pip install --disable-pip-version-check --no-deps "$work/controller"
"$python" -m pip check
cli="$work/venv/bin/ansibler"
"$cli" --version
# The JSON includes unresolved conditions, which must remain visible. Nonzero
# exit (including incomplete scans) fails the existing required Quality job.
"$cli" check "$root/ansible" --json
"$cli" check "$root/deployment-checks" --json
# Compare the shared launcher to the actual engine-generated reference; do not
# duplicate its behavior with product-specific shell assertions.
mkdir "$work/generated"
"$cli" init "$work/generated" --template consumer-v1 --provider arthexis --write
cmp "$work/generated/deploy.sh" "$root/deploy.sh"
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

# This candidate hook is deliberately not an admitted production hook.
# Verify the static analyzer refuses its three typed/dynamic effects until
# the shared owner-binding controller admits them; do not waive real errors.
cp -r "$root/ansible" "$work/candidate"
cp "$root/deployment-labs/django/cut.yml" "$work/candidate/hooks/cut/tasks/main.yml"
cp "$root/deployment-labs/django/verify.yml" "$work/candidate/hooks/post_cut/tasks/django_verify.yml"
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
    ("PHASE002", "hooks/cut/tasks/main.yml", 16),
    ("PHASE002", "hooks/post_cut/tasks/django_verify.yml", 3),
]), errors
PY

# Build the exact reviewed collection, verify its static descriptor against the
# pinned consumer references, and exercise the actual product in private stores.
mkdir "$work/collections"
"$python" - "$work/controller/extensions/gway/effects/django_migrate.v1.json" "$root/ansible/effects/django_migrate.references.json" <<'PY'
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
export ANSIBLE_CONFIG="$work/ansible.cfg" ANSIBLE_LOCAL_TEMP="$work/local-tmp"
"$work/venv/bin/ansible-galaxy" collection build "$work/controller/extensions/gway" --output-path "$work"
"$work/venv/bin/ansible-galaxy" collection install "$work/ansibler-gway-0.2.0.tar.gz" --offline -p "$work/collections"
python3.12 -m venv "$work/application"
"$work/application/bin/python" -m pip install --disable-pip-version-check -r "$root/requirements.txt"
"$work/application/bin/python" -m pip check
"$python" "$root/.github/scripts/verify_arthexis_django_consumer.py" \
  --controller "$work/venv/bin/ansible-playbook" \
  --application "$work/application/bin/python" \
  --collections "$work/collections"
