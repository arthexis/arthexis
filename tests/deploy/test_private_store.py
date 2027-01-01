"""Production file checks on synthetic data under the calling account."""
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

SPEC = importlib.util.spec_from_file_location(
    "local_activation", Path(__file__).parents[2] / "deployment/production/activate.py"
)
activation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(activation)


@pytest.mark.parametrize("mode", [0o600, 0o640, 0o644])
def test_private_store_tightens_same_inode(tmp_path, monkeypatch, mode):
    import pwd
    path = tmp_path / "store"
    path.write_bytes(b"fixture")
    path.chmod(mode)
    before = path.stat()
    monkeypatch.setattr(activation, "DB", path)
    monkeypatch.setattr(activation, "DATA", tmp_path)
    monkeypatch.setattr(pwd, "getpwnam", lambda _: SimpleNamespace(pw_uid=os.getuid()))
    activation.restrict_legacy_store()
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.read_bytes() == b"fixture" and os.path.samestat(before, path.stat())
    path.chmod(0o666)
    with pytest.raises(RuntimeError):
        activation.restrict_legacy_store()
    path.chmod(0o644)
    os.link(path, tmp_path / "alias")
    with pytest.raises(RuntimeError):
        activation.restrict_legacy_store()
    assert path.stat().st_mode & 0o777 == 0o644
