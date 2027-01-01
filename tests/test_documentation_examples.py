"""Exercise runnable API examples and generated schema documentation."""

from pathlib import Path
import runpy
import subprocess
import sys

import numpy as np
from pyabf.abfWriter import writeABF1

_ROOT = Path(__file__).resolve().parents[1]


def test_inspect_recordings_example(tmp_path: Path, capsys) -> None:
    """Open generated data through the documented folder API and honor depth."""
    writeABF1(np.zeros((2, 1600)), str(tmp_path / "root.abf"), 10_000, units="mV")
    child = tmp_path / "nested"
    child.mkdir()
    writeABF1(np.zeros((2, 1600)), str(child / "child.abf"), 10_000, units="mV")
    example = runpy.run_path(str(_ROOT / "examples/inspect_recordings.py"))
    inspect = example["inspect_folder"]

    inspect(tmp_path, 0)
    top = capsys.readouterr().out
    assert "1 recording file(s)" in top and "child.abf" not in top
    assert "Format: abf | Sweeps: 2" in top and "1600 voltage samples" in top

    inspect(tmp_path, 1)
    nested = capsys.readouterr().out
    assert "2 recording file(s)" in nested and "nested/child.abf" in nested


def test_generate_schema_docs() -> None:
    """Emit required, nullable, and generated defaults with schema metadata."""
    result = subprocess.run(
        [sys.executable, str(_ROOT / "scripts/generate_schema_docs.py")],
        check=True, capture_output=True, text=True,
    )
    assert "## DetectionParameters" in result.stdout
    assert "## AnalysisSettings" in result.stdout
    for name in ("AnalysisRun", "AnalysisIssue", "StepProvenance", "SpikeRow", "FiRow", "QcRow"):
        assert f"## {name}\n" in result.stdout
    assert "| Description | Type |" in result.stdout
    assert "## SagSettings" not in result.stdout
    assert "| Default | Units | Axis label | Category | Visible by default | Description |" in result.stdout
    assert "Generated from the Pydantic models on " in result.stdout
    assert " UTC." in result.stdout
    assert "SanPy2 package version `" in result.stdout
    assert "| dvdt_threshold | 10 | mV/ms | — | Detection |" in result.stdout
    assert "| sag_mv | null | mV | Sag | Passive |" in result.stdout
    assert "| run_id | Generated at runtime |" in result.stdout


def test_inspect_recordings_reports_file_error_and_continues(tmp_path: Path, capsys) -> None:
    """Show an unreadable recording and still inspect the next valid file."""
    (tmp_path / "a-broken.nwb").write_bytes(b"invalid NWB file")
    writeABF1(np.zeros((2, 1600)), str(tmp_path / "b-valid.abf"), 10_000, units="mV")
    example = runpy.run_path(str(_ROOT / "examples/inspect_recordings.py"))
    example["inspect_folder"](tmp_path, 0)
    output = capsys.readouterr().out
    assert "a-broken.nwb" in output and "Could not open:" in output
    assert "b-valid.abf" in output and "Format: abf | Sweeps: 2" in output
