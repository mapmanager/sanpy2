"""Verify independent post-peak minima, command warnings and slope ratios."""

import numpy as np
import pytest

from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.features import _measure
from sanpy2.native_analysis.issues import IssueCode
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.plotting.data import iter_overlays
from sanpy2.recording import Trace


def test_independent_minima_and_ratio() -> None:
    """Retain the early AHP when a deeper plateau occurs later."""
    trace = Trace(np.arange(11) / 1000, np.array([-50., -50, 30, -50, -70, -55, -50, -51, -80, -80, -65]))
    spike, = detect_spikes(trace, DetectionParameters(fast_ahp_window_ms=5))
    assert spike.fast_ahp_sample == 4 and spike.trough_sample == 8
    assert spike.trough_mv == -80 and spike.trough_amplitude_mv == 30
    assert spike.trough_latency_s == pytest.approx(.006)
    assert spike.upstroke_downstroke_ratio == pytest.approx(40 / 50)
    point, segment = iter_overlays((spike,), ["trough_mv", "trough_amplitude_mv"], None)
    assert point[3].tolist() == [.008]
    assert segment[4][:2].tolist() == [-50, -80]


def test_trough_boundaries_and_missing_slope() -> None:
    """Include the time limit, exclude the next onset and preserve signed depth."""
    t = np.arange(7) / 1000
    mv = np.array([-50., -50, 30, 15, -30, -70, -55])
    for stop, ms, boundary in [(7, 2, "measurement_window"), (5, 50, "next_onset"), (7, 50, "sweep_end")]:
        v = mv if boundary != "sweep_end" else mv[:5]
        spike = _measure(t[:len(v)], v, np.gradient(v), 0, 1, 2, 1, min(stop, len(v)),
                         DetectionParameters(trough_window_ms=ms))
        assert spike.trough_sample == 4 and spike.trough_amplitude_mv == -20
        warning, = (i for i in spike.issues if i.feature == "trough_mv")
        assert warning.code == IssueCode.WINDOW_EDGE
        assert warning.severity == "warning" and warning.boundary == boundary
    spike = _measure(t, mv, np.zeros_like(t), 0, 1, 2, 1, 3)
    assert spike.trough_mv is spike.upstroke_downstroke_ratio is None
    assert any(i.code == IssueCode.EMPTY_MEASUREMENT_WINDOW and i.feature == "trough_mv" for i in spike.issues)
    assert any(i.dependency == "downstroke_dvdt" for i in spike.issues)
    with pytest.raises(ValueError):
        DetectionParameters(trough_window_ms=0)


@pytest.mark.parametrize("change_ms, groups", [
    (2, set()), (4.5, {"fast_ahp", "trough"}), (7, {"fast_ahp", "trough"}),
    (8, {"trough"}), (9, set()),
])
def test_command_clock(change_ms, groups) -> None:
    """Warn independently for each minimum search without changing any values."""
    trace = Trace(np.arange(10) / 1000, np.array([-50., -50, 30, -50, -70, -55, -50, -51, -80, -65]))
    command = Trace(np.array([0., change_ms / 1000, .010]), np.array([0., 20., 20.]))
    params = DetectionParameters(trough_window_ms=6, fast_ahp_window_ms=5)
    original, = detect_spikes(trace, params)
    spike, = detect_spikes(trace, params, current=command)
    assert original.model_dump(exclude={"issues"}) == spike.model_dump(exclude={"issues"})
    assert {i.feature_group for i in spike.issues if i.code == IssueCode.COMMAND_TRANSITION
            and i.severity == "warning"} == groups
