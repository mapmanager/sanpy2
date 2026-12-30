"""Exercise the backend in a fresh interpreter without a display."""

import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from pyabf.abfWriter import writeABF1


def test_headless_workflow(tmp_path: Path) -> None:
    """Load, analyze, tabulate and reopen results without importing UI modules."""
    writeABF1(np.zeros((2, 1600)), str(tmp_path / "input.abf"), 10_000, units="mV")
    env = dict(os.environ, MPLBACKEND="Agg")
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    subprocess.run([sys.executable, "-c", """
import sys
from pathlib import Path
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.tables import analysis_tables
from sanpy2.loading import load_recording
from sanpy2.native import NativeStore

recording = load_recording("input.abf")
run = analyze(recording)
assert len(analysis_tables(run).sweeps) == 2
store = NativeStore(Path("output.zarr"))
store.create(recording, waveform_backend="zarr")
store.append_run(run)
assert store.read_run(run.run_id) == run
assert not {"ipfx", "sanpy2.gui", "sanpy2.plotting", "ipywidgets", "plotly"} & sys.modules.keys()
"""], cwd=tmp_path, env=env, check=True)
