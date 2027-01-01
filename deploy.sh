#!/bin/sh
# Arthexis standalone Ansible bundle: disposable Django migration lifecycle.
set -eu
umask 077
unset CDPATH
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
python3.12 -I -m venv "$work/application"
controller="$work/controller/bin/python"
application="$work/application/bin/python"
PIP_CONFIG_FILE=/dev/null "$controller" -I -m pip install --disable-pip-version-check \
    --isolated --no-index --require-hashes --only-binary=:all: \
    --find-links "$root/bundle/controller" -r "$root/bundle/controller/requirements-runtime.txt"
PIP_CONFIG_FILE=/dev/null "$application" -I -m pip install --disable-pip-version-check \
    --isolated --no-index --only-binary=:all: \
    --find-links "$root/bundle/application" -r "$root/requirements.txt"
cd "$work"
printf '[defaults]\n' > ansible.cfg
export ANSIBLE_CONFIG="$work/ansible.cfg"
export ANSIBLE_LOCAL_TEMP="$work/controller-tmp"
export ANSIBLE_REMOTE_TEMP="$work/target-tmp"
"$work/controller/bin/ansible-galaxy" collection install \
    "$root/bundle/collections/ansibler-gway-0.2.0.tar.gz" \
    --offline -p "$work/collections"
# Run the real native Ansible/Django tasks in two fresh private stores.
# No target path, service, remote inventory, or production database is accepted.
"$controller" "$root/.github/scripts/verify_arthexis_django_consumer.py" \
    --controller "$work/controller/bin/ansible-playbook" \
    --application "$application" --collections "$work/collections"
