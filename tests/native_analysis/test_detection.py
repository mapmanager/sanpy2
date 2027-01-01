"""Exercise onset, bounded peak search and chronological event selection."""

import numpy as np
import pytest

from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.recording import Trace


def _trace(values: list[float]) -> Trace:
    return Trace(np.arange(len(values)) / 1000, np.array(values))


def test_sample_alignment_and_earliest_crossing() -> None:
    # At 1 ms intervals the derivative crosses 20 twice before the same peak.
    trace = _trace([-70, -70, -20, -20, -20, 30, 30, -70])
    event, = detect_spikes(trace, DetectionParameters(peak_window_ms=5, refractory_ms=0))
    assert (event.threshold_sample, event.peak_sample) == (1, 5)
    assert (event.threshold_s, event.peak_s) == (0.001, 0.005)
    assert (event.threshold_mv, event.peak_mv, event.height_mv) == (-70, 30, 100)


def test_units_and_irregular_time() -> None:
    trace = Trace(np.array([0, .001, .002, .003, .005]), np.array([-60, -60, -20, -15, -60]))
    event, = detect_spikes(trace, DetectionParameters(dvdt_threshold=19.9))
    assert event.threshold_sample == 1
    assert not detect_spikes(trace, DetectionParameters(dvdt_threshold=25))


def test_refractory_prefers_larger_and_keeps_ids_contiguous() -> None:
    trace = _trace([-60, -60, 0, -60, -60, 30, -60, -60, 0, -60, -60])
    events = detect_spikes(trace, DetectionParameters(peak_window_ms=1, refractory_ms=4))
    assert [(e.spike_id, e.threshold_sample) for e in events] == [(0, 4)]
    events = detect_spikes(trace, DetectionParameters(peak_window_ms=1, refractory_ms=3))
    assert [(e.spike_id, e.threshold_sample) for e in events] == [(0, 1), (1, 4), (2, 7)]


@pytest.mark.parametrize("values", [
    [-60, -60, -60], [-60, -60, 0], [-60, -60, 0, 20, -60],
    [-80, -80, -30, -80], [-60, -60, -55, -60],
])
def test_flat_incomplete_rising_or_below_limits(values: list[float]) -> None:
    assert not detect_spikes(_trace(values), DetectionParameters(peak_window_ms=1, dvdt_threshold=1))


def test_height_criterion() -> None:
    trace = _trace([-15, -15, -8, -15])
    assert not detect_spikes(trace, DetectionParameters(dvdt_threshold=1))
    assert len(detect_spikes(trace, DetectionParameters(dvdt_threshold=1, min_height_mv=7))) == 1


def test_refined_height_controls_acceptance() -> None:
    trace = _trace([-70, -70, -28, -28, -28, 30, 30, -70])
    event, = detect_spikes(trace, DetectionParameters(peak_window_ms=5))
    assert event.threshold_sample == 4
    assert event.height_mv == 58
    assert not detect_spikes(trace, DetectionParameters(peak_window_ms=5, min_height_mv=60))


def test_peak_window_merges_closer_spikes() -> None:
    """Document that a window longer than the interval keeps only the larger peak."""
    values = np.full(12, -50.)
    values[3], values[7] = 10, 30
    trace = _trace(values)
    assert len(detect_spikes(trace, DetectionParameters(peak_window_ms=3))) == 2
    assert len(detect_spikes(trace, DetectionParameters(peak_window_ms=5))) == 1
