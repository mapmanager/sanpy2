"""Check peak-relative trough and half-recovery measurements."""

import numpy as np
import pytest

from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.models import SpikeResult
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.recording import Trace


def _event(*tail: float, **settings: float) -> SpikeResult:
    mv = np.array([-50., -50., 30., -50., *tail])
    trace = Trace(np.arange(len(mv)) / 1000, mv)
    return detect_spikes(trace, DetectionParameters(**settings))[0]


def test_plateau_and_interpolation() -> None:
    event = _event(-70, -70, -55, -50)
    assert not event.issues
    assert event.fast_ahp_sample == 4
    assert event.fast_ahp_s == .004
    assert event.fast_ahp_latency_s == .002
    assert event.fast_ahp_mv == -70
    assert event.fast_ahp_amplitude_mv == 20
    assert event.fast_ahp_hw50_mv == -60
    assert event.fast_ahp_hw50_falling_s == pytest.approx(.0035)
    assert event.fast_ahp_hw50_rising_s == pytest.approx(.005 + .001 * 2 / 3)
    assert event.fast_ahp_hw50_s == pytest.approx(.0015 + .001 * 2 / 3)
    assert SpikeResult.model_validate_json(event.model_dump_json()) == event


def test_trough_boundary_and_separate_recovery_limit() -> None:
    tail = (-70, -69, -65, -55)
    unconfirmed = _event(*tail, fast_ahp_window_ms=2)
    assert [i.code for i in unconfirmed.issues] == ["unconfirmed_fast_ahp", "missing_dependency"]
    assert unconfirmed.fast_ahp_mv is None
    assert all(i.feature_group == "fast_ahp" for i in unconfirmed.issues)
    partial = _event(*tail, fast_ahp_window_ms=3, fast_ahp_recovery_window_ms=4)
    assert partial.fast_ahp_mv == -70
    assert partial.fast_ahp_hw50_falling_s == pytest.approx(.0035)
    assert partial.fast_ahp_hw50_rising_s is partial.fast_ahp_hw50_s is None
    assert partial.issues[0].code == "missing_rising_crossing"
    assert _event(*tail, fast_ahp_window_ms=3).fast_ahp_hw50_s == pytest.approx(.003)


def test_last_sample_warning_retains_measurement() -> None:
    event = _event(-70, -65, -60)
    assert event.fast_ahp_hw50_s == pytest.approx(.0025)
    issue, = event.issues
    assert (issue.code, issue.severity) == ("window_edge", "warning")


def test_next_onset_is_exclusive() -> None:
    # The next accepted onset at sample 6 reaches the half level exactly.
    event = _event(-70, -65, -60, 30, -60)
    assert event.fast_ahp_mv == -70
    assert event.fast_ahp_hw50_s is None
    assert "next threshold" in event.issues[0].description
    assert event.issues[0].boundary == "next_onset"


def test_positive_windows_and_metadata() -> None:
    for name in ("fast_ahp_window_ms", "fast_ahp_recovery_window_ms"):
        with pytest.raises(ValueError):
            DetectionParameters(**{name: 0})
        assert DetectionParameters.model_json_schema()["properties"][name]["gui_category"] == "Fast AHP"


def test_half_width_overlay() -> None:
    pytest.importorskip("plotly")
    from sanpy2.native_analysis.plotting.plotly import plot_detection

    trace = Trace(np.arange(8) / 1000, np.array([-50., -50., 30., -50., -70., -70., -55., -50.]))
    params = DetectionParameters()
    fig = plot_detection(trace, detect_spikes(trace, params), params, features=["fast_ahp_hw50_s"])
    width = next(line for line in fig.data if line.name == "Fast AHP HW50")
    assert list(width.x[:2]) == pytest.approx([.0035, .005 + .001 * 2 / 3])
    assert list(width.y[:2]) == [-60, -60]


def test_descriptions_do_not_depend_on_setting_values() -> None:
    """Name the setting that ended a search, so equal problems read the same."""
    first = _event(-70, -69, -65, -64, -63, fast_ahp_window_ms=3, fast_ahp_recovery_window_ms=4)
    second = _event(-70, -69, -65, -64, -63, fast_ahp_window_ms=3, fast_ahp_recovery_window_ms=5)
    texts = [[i.description for i in event.issues if i.code == "missing_rising_crossing"] for event in (first, second)]
    assert texts[0] == texts[1] == ["No half recovery before the end of fast_ahp_recovery_window_ms."]
