#!/bin/bash
# Preparation/acquisition only. deploy.sh never runs this or uses the network.
set -euo pipefail
umask 022
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)
[[ $# == 2 && "$1" == /* && -x "$1" && "$2" == /* && ! -e "$2" && ! -L "$2" ]]
python=$1
source=$2
[[ -d "$root/bundle" && ! -L "$root/bundle" ]]
[[ -d "$root/bundle/application" && ! -L "$root/bundle/application" ]]
[[ ! -e "$root/bundle/controller" && ! -L "$root/bundle/controller" ]]
[[ -z "$(find "$root/bundle/application" -mindepth 1 -maxdepth 1 -print -quit)" ]]
"$python" -I -B -c 'import sys; assert sys.version_info[:2] == (3, 12)'
revision=$(cat "$root/.ansibler-revision")
[[ "$revision" =~ ^[a-f0-9]{40}$ ]]
git init -q "$source"
GIT_TERMINAL_PROMPT=0 git -C "$source" fetch --quiet --depth=1 https://github.com/arthexis/ansibler.git "$revision"
git -C "$source" checkout --quiet --detach FETCH_HEAD
[[ "$(git -C "$source" rev-parse HEAD)" == "$revision" ]]
cmp "$root/bootstrap/controller.sh" "$source/bootstrap/controller.sh"
cmp "$root/bootstrap/controller_probe.py" "$source/bootstrap/controller_probe.py"
for helper in activation writer_observation sqlite_reservation candidate_migration; do
    cmp "$root/bootstrap/$helper.py" "$source/bootstrap/$helper.py"
done
for module in django_migrate sqlite_snapshot; do
    cmp "$root/bootstrap/$module.py" "$source/extensions/gway/plugins/modules/$module.py"
done
"$python" -I -B "$source/bootstrap/sync_pins.py" --check
mkdir "$root/bundle/controller"
cp "$source/requirements-runtime.txt" "$root/bundle/controller/"
export PIP_CONFIG_FILE=/dev/null
"$python" -I -m pip download --isolated --disable-pip-version-check --only-binary=:all: \
    --require-hashes -r "$root/bundle/controller/requirements-runtime.txt" \
    --dest "$root/bundle/controller"
"$python" -I -m pip download --isolated --disable-pip-version-check --only-binary=:all: \
    --require-hashes -r "$root/deployment/production/application.lock" \
    --dest "$root/bundle/application"
