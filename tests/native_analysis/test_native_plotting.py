"""Verify native figures from both optional plotting packages."""

from pathlib import Path

import numpy as np
import pytest

from sanpy2.loading import load_recording
from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.parameters import DetectionParameters


@pytest.fixture
def example():
    recording = load_recording(Path(__file__).parents[1] / "data/abf/2021_07_20_0010.abf")
    params = DetectionParameters(filter_method="median")
    events = {s.sweep_id: detect_spikes(s.voltage, params) for s in recording.sweeps}
    return recording, params, events


def test_plotly(example) -> None:
    pytest.importorskip("plotly")
    from sanpy2.native_analysis.plotting.plotly import plot_detection, plot_sweeps

    rec, params, events = example
    trace = rec.sweeps[-1].voltage
    fig = plot_detection(trace, events[17], params)
    assert fig.layout.xaxis.matches == "x2"
    assert fig.layout.shapes[0].y0 == params.dvdt_threshold
    for series in fig.data:
        if series.name == "Onset":
            np.testing.assert_array_equal(series.x, [e.threshold_s for e in events[17]])
    assert fig.to_json()
    stack = plot_sweeps(rec, events, params, offset_mv=75)
    peaks = stack.data[-1]
    np.testing.assert_allclose(peaks.customdata, [e.peak_mv for e in events[17]])
    np.testing.assert_allclose(peaks.y, peaks.customdata + 17 * 75)
    assert len(stack.layout.yaxis.tickvals) == 18


def test_matplotlib_stack(example) -> None:
    plt = pytest.importorskip("matplotlib.pyplot")
    from sanpy2.native_analysis.plotting.matplotlib import plot_sweeps

    rec, params, events = example
    fig = plot_sweeps(rec, events, params)
    assert len(fig.axes[0].lines) == 18
    np.testing.assert_allclose(fig.axes[0].collections[-1].get_offsets()[:, 1],
                               [e.peak_mv + 1700 for e in events[17]])
    plt.close(fig)


def test_plotly_window_and_interpolated_segments(example) -> None:
    pytest.importorskip("plotly")
    from sanpy2.native_analysis.plotting.plotly import plot_detection, plot_sweeps

    rec, params, events = example
    trace = rec.sweeps[-1].voltage
    window = (.026, .045)
    fig = plot_detection(trace, events[17], params, time_range_s=window, features=["hw50_s"])
    width = fig.data[-1]
    event = events[17][0]
    assert width.name == "HW50"
    np.testing.assert_allclose(width.x[:2], [event.hw50_rising_s, event.hw50_falling_s])
    assert np.isnan(width.x[2])
    assert width.y[0] == width.y[1] == event.hw50_mv
    stack = plot_sweeps(rec, events, params, time_range_s=window, features=["hw50_s"])
    for line in (*fig.data, *stack.data):
        assert all(window[0] <= x <= window[1] for x in line.x if np.isfinite(x))
    with pytest.raises(ValueError, match="metadata"):
        plot_detection(trace, events[17], params, features=["unknown"])


def test_incomplete_segment_omitted() -> None:
    plt = pytest.importorskip("matplotlib.pyplot")
    from sanpy2.native_analysis.plotting.matplotlib import plot_detection
    from sanpy2.recording import Trace

    trace = Trace(np.arange(5) / 1000, np.array([-60, -60, -10, 40, 0]))
    fig = plot_detection(trace, detect_spikes(trace), DetectionParameters(), features=["hw50_s"])
    assert len(fig.axes[0].lines[-1].get_xdata()) == 0
    plt.close(fig)
