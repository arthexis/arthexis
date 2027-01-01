#!/usr/bin/env bash
# Build the reviewed controller in isolation; inspect, never deploy the project.
set -Eeuo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/arthexis-ansibler.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
revision=672b80557feddabd19d5f118f248da27064094a4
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
