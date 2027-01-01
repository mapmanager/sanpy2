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


def test_abf_browsing_defers_heavy_imports(tmp_path: Path) -> None:
    """Keep SciPy and PyNWB out of startup, which the browser Editor pays on every launch."""
    writeABF1(np.zeros((2, 1600)), str(tmp_path / "input.abf"), 10_000, units="mV")
    subprocess.run([sys.executable, "-c", """
import sys
from pathlib import Path
from sanpy2.collection import RecordingCollection
from sanpy2.collection_session import CollectionSession
from sanpy2.native_analysis.filtering import compute_dvdt

session = CollectionSession(RecordingCollection.from_paths([str(Path("input.abf").resolve())]))
analysis = session.open_recording(session.catalog().rows[0].item_id)
compute_dvdt(analysis.recording.sweeps[0].voltage)
loaded = {"scipy", "pynwb", "hdmf"} & sys.modules.keys()
assert not loaded, loaded
"""], cwd=tmp_path, check=True)
