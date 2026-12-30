"""Check general recording plots with and without native measurements."""

from dataclasses import replace
from importlib import import_module

import numpy as np
import pytest

from sanpy2.native_analysis.analyzer import analyze_spikes
from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace


@pytest.fixture
def recording():
    """Include a silent sweep and a spike with a non-positional sweep ID."""
    time = np.arange(1000) / 10000
    vm = np.interp(time, [0, .03, .031, .032, .035, .038, .1], [-70, -70, -45, 30, -78, -70, -70])
    quiet = Sweep(7, Trace(time, np.full_like(time, -70.)))
    active = Sweep(12, Trace(time, vm), Trace(time, np.full_like(time, -20.)))
    return Recording(SourceProvenance(locator="example.abf", format="abf", loader_version="test"),
                     (quiet, active))


@pytest.mark.parametrize("backend", ["matplotlib", "plotly"])
def test_recording_plots(recording, backend):
    """Match native coordinates to their owning sweep without repeating detection."""
    pytest.importorskip(backend)
    plots = import_module(f"sanpy2.plotting.{backend}")
    run = analyze_spikes(recording)
    spike, = run.get_sweep(12).spikes
    with pytest.raises(ValueError, match="match recording"):
        plots.plot_sweep(replace(recording, recording_id="other"), 12, run)
    with pytest.raises(ValueError, match="Unknown sweep"):
        plots.plot_sweeps(recording, [42])
    raw = plots.plot_sweep(recording, 7)
    fig = plots.plot_sweep(recording, 12, run)
    overlay = plots.plot_sweeps(recording, [12, 7])
    if backend == "matplotlib":
        from matplotlib import pyplot as plt
        assert not raw.axes[1].lines
        assert len(overlay.axes[0].lines) == 2
        assert fig.axes[1].get_ylabel() == "Command current (pA)"
        assert fig.axes[0].texts
        points = [item.get_offsets()[0] for item in fig.axes[0].collections]
        for figure in (raw, fig, overlay):
            figure.canvas.draw()
            plt.close(figure)
    else:
        assert len(raw.data) == 1 and len(overlay.data) == 2
        assert fig.data[1].name == "Command current"
        points = [(item.x[0], item.y[0]) for item in fig.data[2:]]
    np.testing.assert_allclose(points, [(spike.threshold_s, spike.threshold_mv),
                                        (spike.peak_s, spike.peak_mv), (spike.trough_s, spike.trough_mv)])


def test_browser_starts_on_first_spike(recording):
    """Navigate from a detected spike back to a quiet sweep."""
    pytest.importorskip("ipywidgets")
    pytest.importorskip("matplotlib")
    from sanpy2.gui.sweep_viewer import sweep_browser

    browser = sweep_browser(recording, analyze_spikes(recording))
    previous, _, label = browser.children[0].children
    assert label.value.endswith("Sweep 12")
    previous.click()
    assert label.value.endswith("Sweep 7")
