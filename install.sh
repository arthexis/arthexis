#!/usr/bin/env bash
set -euo pipefail

root_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
import_source=""

if [[ "$#" -gt 0 ]]; then
    if [[ "$#" -ne 2 || "$1" != "--import" ]]; then
        echo "Usage: $0 [--import /path/to/legacy.sqlite3]" >&2
        exit 64
    fi
    import_source="$2"
fi
data_dir="${ARTHEXIS_DATA_DIR:-$root_dir/var}"
database_path="${ARTHEXIS_DATABASE_PATH:-$data_dir/db.sqlite3}"
venv_dir="$root_dir/.venv"

venv_python="$venv_dir/bin/python"
if [[ -x "$venv_python" || -e "$venv_dir/pyvenv.cfg" || -L "$venv_python" ]]; then
    selected_python="$venv_python"
    remedy="Provision a Python 3.12+ environment at $venv_dir; the installer will not replace it."
else
    selected_python=python3
    remedy="Install Python 3.12+ with venv support and put its python3 on PATH."
fi

if ! python_version="$("$selected_python" -c 'import sys; print(".".join(map(str, sys.version_info[:3]))); sys.exit(sys.version_info < (3, 12))' 2>/dev/null)"; then
    echo "Arthexis requires Python 3.12 or newer. $selected_python: ${python_version:-unavailable}. $remedy" >&2
    exit 1
fi

mkdir -p "$data_dir"
venv_created=false
if [[ "$selected_python" == python3 ]]; then
    python3 -m venv "$venv_dir"
    venv_created=true
fi

if "$venv_dir/bin/python" -m pip --version >/dev/null 2>&1; then
    "$venv_dir/bin/python" -m pip install --requirement "$root_dir/requirements.txt"
elif [[ "$venv_created" == true ]]; then
    echo "New Arthexis virtual environment does not provide pip." >&2
    exit 1
else
    echo "Using externally managed Arthexis virtual environment; dependency installation already converged."
fi
"$venv_dir/bin/python" -c "from pathlib import Path; from arthexis.reconciliation.source import classify_database; import sys; status = classify_database(Path(sys.argv[1])); print(f'Database classification: {status}'); raise SystemExit(0 if status in {'fresh', 'v2'} else 2)" "$database_path"
ARTHEXIS_DATA_DIR="$data_dir" ARTHEXIS_DATABASE_PATH="$database_path" \
    "$venv_dir/bin/python" "$root_dir/manage.py" migrate --noinput
ARTHEXIS_DATA_DIR="$data_dir" ARTHEXIS_DATABASE_PATH="$database_path" \
    "$venv_dir/bin/python" "$root_dir/manage.py" seed

if [[ -n "$import_source" ]]; then
    ARTHEXIS_DATA_DIR="$data_dir" ARTHEXIS_DATABASE_PATH="$database_path" \
        "$venv_dir/bin/python" "$root_dir/scripts/reconcile.py" import \
        --database "$import_source"
fi
