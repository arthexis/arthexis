"""Run the installer's interpreter preflight without touching a host or database."""

import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import pytest

INSTALL = Path(__file__).resolve().parents[2] / "install.sh"


def fake_python(path, version):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        '#!/bin/sh\n'
        'if [ "$1" = "-c" ]; then\n'
        f'  exec {shlex.quote(sys.executable)} -c '
        f'{shlex.quote(f"import sys; sys.version_info = {version!r}; exec(sys.argv[1])")} "$2"\n'
        'fi\n'
        'echo "Unexpected installer action" >&2\nexit 99\n'
    )
    path.chmod(0o755)


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("version", [(3, 10, 18), (3, 11, 12)])
def test_unsupported_interpreter_stops_before_changes(tmp_path, existing, version):
    installer = tmp_path / "install.sh"
    shutil.copy2(INSTALL, installer)
    data_dir = tmp_path / "data"
    bin_path = tmp_path / "bin"
    venv = tmp_path / ".venv"
    if existing:
        fake_python(venv / "bin" / "python", version)
        (venv / "pyvenv.cfg").write_text("keep existing environment\n")
        bin_path.mkdir()
    else:
        fake_python(bin_path / "python3", version)

    result = subprocess.run(
        ["bash", str(installer)],
        env={**os.environ, "PATH": f"{bin_path}:{os.environ['PATH']}",
             "ARTHEXIS_DATA_DIR": str(data_dir)},
        capture_output=True, text=True, check=False,
    )

    assert result.returncode == 1
    assert "requires Python 3.12 or newer" in result.stderr
    assert ".".join(map(str, version)) in result.stderr
    assert not data_dir.exists()
    if existing:
        assert str(venv / "bin" / "python") in result.stderr
        assert (venv / "pyvenv.cfg").read_text() == "keep existing environment\n"
    else:
        assert "put its python3 on PATH" in result.stderr
        assert not venv.exists()
