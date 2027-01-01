"""Exercise the recording adapter and native detection without the legacy pipeline."""

from pathlib import Path
import subprocess
import sys

import pytest

from sanpy2.loading import load_recording
from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.parameters import DetectionParameters


@pytest.mark.parametrize("name", ["19114000", "19114001", "20191009_0005", "2021_07_20_0010"])
def test_abf_sweeps(name: str) -> None:
    recording = load_recording(Path(__file__).parents[1] / "data/abf" / f"{name}.abf")
    assert recording.sweeps
    for sweep in recording.sweeps:
        trace = sweep.voltage
        events = detect_spikes(trace)
        for i, event in enumerate(events):
            assert event.spike_id == i
            assert event.threshold_sample < event.peak_sample
            assert event.threshold_s == trace.time_s[event.threshold_sample]
            assert event.peak_mv == trace.values[event.peak_sample]
            if i:
                assert event.threshold_s >= events[i - 1].threshold_s + .002


def test_independent_import() -> None:
    subprocess.run([sys.executable, "-c", """
import sys
sys.modules['ipfx'] = sys.modules['sanpy2.analysis'] = None
from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.recording import Trace
import numpy as np
assert len(detect_spikes(Trace(np.arange(4) / 1000, np.array([-60, -60, 20, -60])))) == 1
"""], check=True)


def test_recovery_crossing_before_second_spike() -> None:
    trace = load_recording(Path(__file__).parents[1] / "data/abf/2021_07_20_0010.abf").sweeps[17].voltage
    event = detect_spikes(trace, DetectionParameters(dvdt_threshold=20, peak_window_ms=3))[1]
    # Recovery crosses at 29.6 ms, then drops below threshold before the main rise.
    assert event.threshold_s == pytest.approx(.0312)
    assert event.peak_s == pytest.approx(.0317)
    assert event.threshold_mv == pytest.approx(-37.02, abs=.01)
