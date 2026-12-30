"""Exercise native development scripts with the bundled ABFs."""

import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts/native_analysis"


def test_folder_counts_and_failure(tmp_path: Path) -> None:
    folder = tmp_path / "nested"
    folder.mkdir()
    (folder / "trace.abf").symlink_to(SCRIPTS.parents[1] / "tests/data/abf/19114001.abf")
    (tmp_path / "invalid.nwb").write_bytes(b"invalid")
    result = subprocess.run([sys.executable, SCRIPTS / "analyze_folder.py", tmp_path],
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert "invalid.nwb" in result.stderr
    assert "nested/trace.abf" in result.stdout
    assert "sweep 0" in result.stdout and "group 0" not in result.stdout
    assert "1 files analyzed, 1 failed, 1 sweeps" in result.stdout


def test_inspection_example() -> None:
    pytest.importorskip("matplotlib")
    result = subprocess.run([sys.executable, SCRIPTS / "inspect_detection.py", "--slow", "--matplotlib"],
                            env={**os.environ, "MPLBACKEND": "Agg"}, capture_output=True,
                            text=True, check=True)
    assert "20191009_0005.abf sweep 0: 60 spikes" in result.stdout


def test_shared_axis_and_empty_sweep() -> None:
    plt = pytest.importorskip("matplotlib.pyplot")
    from sanpy2.native_analysis.plotting.matplotlib import plot_detection
    from sanpy2.native_analysis.parameters import DetectionParameters
    DEFAULT = DetectionParameters()
    from sanpy2.loading import load_recording

    trace = load_recording(SCRIPTS.parents[1] / "tests/data/abf/2021_07_20_0010.abf").sweeps[0].voltage
    fig = plot_detection(trace, (), DEFAULT)
    vm, derivative = fig.axes
    vm.set_xlim(.01, .05)
    assert derivative.get_xlim() == (.01, .05)
    assert derivative.lines[-1].get_ydata()[0] == DEFAULT.dvdt_threshold
    plt.close(fig)
