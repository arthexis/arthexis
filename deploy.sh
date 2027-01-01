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
# Reuse an exact compatible local controller or the isolated offline fallback.
mkdir -m 0700 "$work/home"
export HOME="$work/home"
cd "$work"
printf '[defaults]\n' > ansible.cfg
export ANSIBLE_CONFIG="$work/ansible.cfg"
export ANSIBLE_LOCAL_TEMP="$work/controller-tmp"
export ANSIBLE_REMOTE_TEMP="$work/target-tmp"
export ANSIBLE_COLLECTIONS_PATH="$work/collections"
export ANSIBLE_COLLECTIONS_SCAN_SYS_PATH=false
. "$root/bootstrap/controller.sh"
prepare_ansible_controller "$root" "$root/bundle/controller" "$work"
"$controller" -I -B -m ansible.cli.galaxy collection install \
    "$root/bundle/collections/ansibler-gway-0.3.0.tar.gz" \
    --offline -p "$work/collections"
# Prepare the release with native Ansible: source, venv and static assets.
vars=$("$controller" -I -c 'import json,sys; print(json.dumps({"bundle_root":sys.argv[1],"lab_stage_root":sys.argv[2]}))' "$root" "$work/release")
"$controller" -I -B -m ansible.cli.playbook -i localhost, "$root/deployment-labs/stage/site.yml" -e "$vars"
application="$work/release/source/.venv/bin/python"
# Run the staged release with real native Ansible/Django tasks in two fresh private stores.
# No target path, service, remote inventory, or production database is accepted.
"$controller" -I -B "$root/.github/scripts/verify_arthexis_django_consumer.py" \
    --controller "$controller" \
    --application "$application" --collections "$work/collections" --source "$work/release/source"
