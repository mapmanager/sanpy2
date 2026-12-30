"""Check historical native stores and analysis-time software identity."""

from pathlib import Path
import shutil
import subprocess

import pytest

from sanpy2 import _provenance


def test_git_checkout_and_missing_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve the package checkout even when the caller works elsewhere."""
    root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(tmp_path)
    read_commit = _provenance.git_commit.__wrapped__
    if (root / ".git").exists() and shutil.which("git"):
        expected = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        assert read_commit() == expected
    monkeypatch.setenv("PATH", "")
    assert read_commit() is None
