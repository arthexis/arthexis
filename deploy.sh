#!/bin/sh
# Arthexis standalone Ansible bundle: disposable Django migration lifecycle.
set -eu
umask 077
unset CDPATH
if [ "$#" -eq 3 ] && [ "$1" = install-local ]; then
    [ "$(id -u)" = 0 ] && [ "$(hostname -s)" = "$3" ] || exit 2
    case "$3" in ""|*[!a-zA-Z0-9-]*) exit 2 ;; esac
    case "$2" in *[!a-f0-9]*) exit 2 ;; esac
    [ "${#2}" = 40 ] || exit 2
    root=$(cd -P "$(dirname -- "$0")" && pwd -P)
    [ "$(cat "$root/bundle/revision")" = "$2" ] || exit 2
    # Only the admitted local checkout and its verified wheelhouse are used.
    # Keep controller state private and the application's Python independent.
    PATH=/usr/bin:/bin
    export PATH
    ANSIBLER_CONTROLLER_PYTHON=/usr/bin/python3
    export ANSIBLER_CONTROLLER_PYTHON
    work=$(mktemp -d)
    trap 'rm -rf -- "$work"' EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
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
    umask 022
    "$controller" -I -B -m ansible.cli.playbook -i localhost, -c local "$root/deployment/production/install.yml" \
        -e "arthexis_revision=$2" -e "deployment_host=$3" \
        -e "ansibler_controller_source=$controller_source" -e "ansibler_controller_core=$controller_version"
    exit 0
fi
if [ "$#" -eq 4 ] && [ "$1" = prepare-store ]; then
    root=$(cd -P "$(dirname -- "$0")" && pwd -P)
    exec python3.12 -I -B "$root/ansible/transition/prepare.py" "$2" "$3" "$4"
fi
if [ "$#" -ne 1 ] || [ "$1" != lab ]; then
    printf '%s\n' 'Usage: ./deploy.sh lab | install-local REVISION HOST' >&2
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
# The product wheel bundle has a distinct ABI; never derive its interpreter
# from the controller (which may use a supported but different Python minor).
application_python=${ARTHEXIS_APPLICATION_PYTHON:-$(command -v python3.12 || :)}
case "$application_python" in /*) ;; *) echo 'Python 3.12 application interpreter required' >&2; exit 2 ;; esac
"$application_python" -I -B -c 'import sys; assert sys.version_info[:2] == (3, 12)'
prepare_ansible_controller "$root" "$root/bundle/controller" "$work"
"$controller" -I -B -m ansible.cli.galaxy collection install \
    "$root/bundle/collections/ansibler-gway-0.3.1.tar.gz" \
    --offline -p "$work/collections"
# Prepare the release with native Ansible: source, venv and static assets.
vars=$("$controller" -I -c 'import json,sys; print(json.dumps({"bundle_root":sys.argv[1],"lab_stage_root":sys.argv[2],"application_python":sys.argv[3]}))' "$root" "$work/release" "$application_python")
"$controller" -I -B -m ansible.cli.playbook -i localhost, "$root/deployment-labs/stage/site.yml" -e "$vars"
application="$work/release/source/.venv/bin/python"
"$application" -I -B -c 'import sys; assert sys.version_info[:2] == (3, 12); print("Application Python: 3.12")'
# Run the staged release with real native Ansible/Django tasks in two fresh private stores.
# No target path, service, remote inventory, or production database is accepted.
"$controller" -I -B "$root/.github/scripts/verify_arthexis_django_consumer.py" \
    --controller "$controller" \
    --application "$application" --collections "$work/collections" --source "$work/release/source"
