#!/bin/sh
# Arthexis standalone Ansible bundle: disposable Django migration lifecycle.
set -eu
umask 077
unset CDPATH
if [ "$#" -eq 4 ] && [ "$1" = prepare-store ]; then
    root=$(cd -P "$(dirname -- "$0")" && pwd -P)
    exec python3.12 -I -B "$root/ansible/transition/prepare.py" "$2" "$3" "$4"
fi
if [ "$#" -ne 1 ] || [ "$1" != lab ]; then
    printf '%s\n' 'Usage: ./deploy.sh lab (production lifecycle not yet accredited)' >&2
    exit 2
fi
root=$(cd -P "$(dirname -- "$0")" && pwd -P)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# The bundle is prepared by CI, not downloaded or built at deployment time.
python3.12 -I -m venv "$work/controller"
controller="$work/controller/bin/python"
PIP_CONFIG_FILE=/dev/null "$controller" -I -m pip install --disable-pip-version-check \
    --isolated --no-index --require-hashes --only-binary=:all: \
    --find-links "$root/bundle/controller" -r "$root/bundle/controller/requirements-runtime.txt"
cd "$work"
printf '[defaults]\n' > ansible.cfg
export ANSIBLE_CONFIG="$work/ansible.cfg"
export ANSIBLE_LOCAL_TEMP="$work/controller-tmp"
export ANSIBLE_REMOTE_TEMP="$work/target-tmp"
"$work/controller/bin/ansible-galaxy" collection install \
    "$root/bundle/collections/ansibler-gway-0.3.0.tar.gz" \
    --offline -p "$work/collections"
# Prepare the release with native Ansible: source, venv and static assets.
vars=$("$controller" -I -c 'import json,sys; print(json.dumps({"bundle_root":sys.argv[1],"lab_stage_root":sys.argv[2]}))' "$root" "$work/release")
"$work/controller/bin/ansible-playbook" -i localhost, "$root/deployment-labs/stage/site.yml" -e "$vars"
application="$work/release/source/.venv/bin/python"
# Run the staged release with real native Ansible/Django tasks in two fresh private stores.
# No target path, service, remote inventory, or production database is accepted.
"$controller" "$root/.github/scripts/verify_arthexis_django_consumer.py" \
    --controller "$work/controller/bin/ansible-playbook" \
    --application "$application" --collections "$work/collections" --source "$work/release/source"
