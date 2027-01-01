# Shared native deployment launcher helper, shipped as ordinary bundle source.
# shellcheck shell=sh
prepare_ansible_controller() {
    bundle_root=$1
    wheelhouse=$2
    controller_workspace=$3
    lock="$wheelhouse/requirements-runtime.txt"
    # The detector itself needs only the standard library and runs on Python 3.11+.
    # A private supported interpreter need not be in PATH.
    detector=${ANSIBLER_CONTROLLER_PYTHON:-}
    if [ -z "$detector" ] || [ ! -x "$detector" ]; then
        detector=$(command -v python3 || command -v python3.12 || command -v python3.13 || :)
    fi
    case "$detector" in
        /*) ;;
        *) printf '%s\n' 'No Python interpreter available to select the Ansible controller.' >&2; return 1 ;;
    esac
    if controller=$("$detector" -I -B "$bundle_root/bootstrap/controller_probe.py" "$lock"); then
        controller_source=installed
        printf '%s\n' 'Ansible controller: compatible installed environment' >&2
    else
        detail=${controller:-'controller probe failed. Consult the bundle controller lock.'}
        if ! bootstrap_python=$("$detector" -I -B "$bundle_root/bootstrap/controller_probe.py" --bootstrap "$wheelhouse"); then
            printf 'No qualified Python interpreter for the offline controller. %s\n' "$detail" >&2
            printf '%s\n' 'Provide a supported interpreter with venv via ANSIBLER_CONTROLLER_PYTHON; no host packages were changed.' >&2
            return 1
        fi
        controller_source=bundled
        printf '%s\n' 'Ansible controller: isolated offline environment' >&2
        warning="No compatible local Ansible controller; using bundled wheels temporarily. $detail Install a compatible local Ansible to avoid repeated controller setup."
        printf 'WARNING: %s\n' "$warning" >&2
        if command -v logger >/dev/null 2>&1; then
            logger -p user.warning -t ansibler -- "$warning" >/dev/null 2>&1 || :
        fi
        "$bootstrap_python" -I -m venv "$controller_workspace/controller"
        controller="$controller_workspace/controller/bin/python"
        PIP_CONFIG_FILE=/dev/null "$controller" -I -m pip install --disable-pip-version-check \
            --isolated --no-index --only-binary=:all: --require-hashes \
            --find-links "$wheelhouse" -r "$lock"
    fi
    controller_version=$("$controller" -I -B -c 'import ansible; print(ansible.__version__)')
}
