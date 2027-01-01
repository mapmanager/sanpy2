"""Exercise the validation workflow without requiring the local Dandiset."""

from pathlib import Path
from runpy import run_path

import pytest

from sanpy2.collection import SavedCollection

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/native_analysis/validate_001261.py"


@pytest.fixture(autouse=True)
def script_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve sibling imports as when running the standalone script."""
    monkeypatch.syspath_prepend(str(SCRIPT.parent))


def test_validation_round_trip(write_test_nwb, tmp_path: Path) -> None:
    """Count assets separately from groups and preserve an earlier export."""
    validate = run_path(str(SCRIPT))["validate"]
    source = tmp_path / "input"
    nested = source / "sub-test"
    nested.mkdir(parents=True)
    write_test_nwb(nested / "steps.nwb", (0, 100), pulse=True)
    write_test_nwb(nested / "groups.nwb", multi=True)
    target = tmp_path / "batch"
    with pytest.raises(ValueError, match="Expected 3 NWB files"):
        validate(source, target, 3)
    validate(source, target, 2)
    saved = SavedCollection.open(target)
    for row in saved.to_table().rows:
        assert (saved.store(row.recording_id).path / "recording.nwb").is_file()
    pool = saved.get_pooled_tables()
    assert len(pool.file) == 3 and len(pool.sweeps) == 4
    assert pool.fi_steps.delta_current_pa.eq(0).sum() == 1
    with pytest.raises(FileExistsError):
        validate(source, target, 2)


def test_validation_reports_bad_asset(write_test_nwb, tmp_path: Path) -> None:
    """Fail verification after retaining successful groups and the batch diagnostics."""
    validate = run_path(str(SCRIPT))["validate"]
    write_test_nwb(tmp_path / "valid.nwb", pulse=True)
    (tmp_path / "broken.nwb").write_bytes(b"invalid")
    target = tmp_path / "batch"
    with pytest.raises(RuntimeError, match="failures"):
        validate(tmp_path, target, 2)
    report = SavedCollection.open(target).get_batch_report_df()
    assert report.batch_status.tolist() == ["failed", "saved"]
