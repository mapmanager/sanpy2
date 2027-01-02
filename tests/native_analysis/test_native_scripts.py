"""Exercise native development scripts with the bundled ABFs."""

import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts/native_analysis"
INSPECT = ROOT / "scripts/inspect"


def test_folder_counts_and_failure(tmp_path: Path) -> None:
    folder = tmp_path / "nested"
    folder.mkdir()
    (folder / "trace.abf").symlink_to(ROOT / "tests/data/abf/19114001.abf")
    (tmp_path / "invalid.nwb").write_bytes(b"invalid")
    result = subprocess.run([sys.executable, INSPECT / "analyze_folder.py", tmp_path],
                            capture_output=True, text=True)
    assert result.returncode == 1
    assert "invalid.nwb" in result.stderr
    assert "nested/trace.abf" in result.stdout
    assert "sweep 0" in result.stdout and "group 0" not in result.stdout
    assert "1 files analyzed, 1 failed, 1 sweeps" in result.stdout


def test_inspection_example() -> None:
    pytest.importorskip("matplotlib")
    result = subprocess.run([sys.executable, INSPECT / "inspect_detection.py", "--slow", "--matplotlib"],
                            env={**os.environ, "MPLBACKEND": "Agg"}, capture_output=True,
                            text=True, check=True)
    assert "20191009_0005.abf sweep 0: 60 spikes" in result.stdout


def test_shared_axis_and_empty_sweep() -> None:
    plt = pytest.importorskip("matplotlib.pyplot")
    from sanpy2.native_analysis.plotting.matplotlib import plot_detection
    from sanpy2.native_analysis.parameters import DetectionParameters
    DEFAULT = DetectionParameters()
    from sanpy2.loading import load_recording

    trace = load_recording(ROOT / "tests/data/abf/2021_07_20_0010.abf").sweeps[0].voltage
    fig = plot_detection(trace, (), DEFAULT)
    vm, derivative = fig.axes
    vm.set_xlim(.01, .05)
    assert derivative.get_xlim() == (.01, .05)
    assert derivative.lines[-1].get_ydata()[0] == DEFAULT.dvdt_threshold
    plt.close(fig)


def test_sample_keeps_only_its_recordings(monkeypatch) -> None:
    """Select the fixed sample from a full listing and reject a listing without it."""
    from uuid import UUID

    from sanpy2.loaders.dandi import DandiAsset, RemoteDandiset

    monkeypatch.syspath_prepend(SCRIPTS)
    import generate_sample

    paths = [*sorted(generate_sample.RECORDINGS), "sub-other/other.nwb"]
    listing = RemoteDandiset("001261", "0.250917.2023", tuple(
        DandiAsset(UUID(int=i), type(paths[0])(path), 1) for i, path in enumerate(paths)))
    chosen = generate_sample.select_recordings(listing)
    assert {asset.path for asset in chosen.assets} == generate_sample.RECORDINGS
    with pytest.raises(ValueError, match="found 0"):
        generate_sample.select_recordings(RemoteDandiset("001261", "0.250917.2023", ()))


@pytest.mark.parametrize(("spikes", "seal", "expected"), [(3, object(), True), (0, object(), False), (3, None, False)])
def test_sample_requires_spikes_and_a_seal_test(monkeypatch, spikes, seal, expected) -> None:
    """Keep the sample useful for both the spike and seal-test panels."""
    from types import SimpleNamespace

    monkeypatch.syspath_prepend(SCRIPTS)
    import generate_sample

    run = SimpleNamespace(sweeps=(SimpleNamespace(spike_count=spikes, seal_test=seal),))
    assert generate_sample.covers_sample(run) is expected
