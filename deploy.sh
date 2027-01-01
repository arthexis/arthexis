#!/bin/sh
# Ansibler consumer-v1. The operator supplies a trusted installation.
set -eu
PATH=/usr/bin:/bin
export PATH
unset CDPATH
fail() { printf '%s\n' "$1" >&2; exit 2; }
case ${1-} in
    apply|plan|status|recover|rollback|remove) ;;
    *) fail 'Unsupported deployment operation' ;;
esac
case $0 in
    /*) script=$0 ;;
    */*) script=$PWD/$0 ;;
    *) fail 'Invoke deploy.sh by path' ;;
esac
[ ! -L "$script" ] || fail 'Linked launcher refused'
root=$(cd -P "${script%/*}" && pwd -P) || fail 'Cannot locate project'
declaration=$root/ansible/release.yml
[ ! -L "$root/ansible" ] && [ ! -L "$declaration" ] && [ -f "$declaration" ] ||
    fail 'Missing or linked declaration'
case ${ANSIBLER_BIN-} in
    /*) ;;
    *) fail 'Set ANSIBLER_BIN to the absolute trusted Ansibler executable' ;;
esac
[ -f "$ANSIBLER_BIN" ] && [ -x "$ANSIBLER_BIN" ] && [ ! -L "$ANSIBLER_BIN" ] ||
    fail 'Ansibler unavailable'
[ "$(/usr/bin/realpath -e -- "$ANSIBLER_BIN")" = "$ANSIBLER_BIN" ] ||
    fail 'Noncanonical Ansibler path'
version=$(/usr/bin/env -i PATH="$PATH" "$ANSIBLER_BIN" --version) ||
    fail 'Cannot verify Ansibler version'
[ "$version" = 'ansibler 0.8.0' ] || fail 'Incompatible Ansibler version'
exec /usr/bin/env -i PATH="$PATH" "$ANSIBLER_BIN" deploy --declaration "$declaration" -- "$@"
