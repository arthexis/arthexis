# Shared native deployment launcher helper, shipped as ordinary bundle source.
# shellcheck shell=sh
prepare_ansible_controller() {
    bundle_root=$1
    wheelhouse=$2
    controller_workspace=$3
    lock="$wheelhouse/requirements-runtime.txt"
    if controller=$(python3.12 -I -B "$bundle_root/bootstrap/controller_probe.py" "$lock"); then
        printf '%s\n' 'Ansible controller: compatible installed environment' >&2
    else
        printf '%s\n' 'Ansible controller: isolated offline environment' >&2
        detail=${controller:-'controller probe failed. Consult the bundle controller lock.'}
        warning="No compatible local Ansible controller; using bundled wheels temporarily. $detail Install a compatible local Ansible to avoid repeated controller setup."
        printf 'WARNING: %s\n' "$warning" >&2
        if command -v logger >/dev/null 2>&1; then
            logger -p user.warning -t ansibler -- "$warning" >/dev/null 2>&1 || :
        fi
        python3.12 -I -m venv "$controller_workspace/controller"
        controller="$controller_workspace/controller/bin/python"
        PIP_CONFIG_FILE=/dev/null "$controller" -I -m pip install --disable-pip-version-check \
            --isolated --no-index --only-binary=:all: --require-hashes \
            --find-links "$wheelhouse" -r "$lock"
    fi
}
