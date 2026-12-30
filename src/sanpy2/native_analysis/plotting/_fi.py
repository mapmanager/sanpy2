"""Build FI plots from retained step membership, rates and spike coordinates."""

from collections.abc import Iterator

import numpy as np

from sanpy2.native_analysis.fi import mean_rates
from sanpy2.native_analysis.plotting.data import STACK, Series, iter_overlays
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.recording import Recording


def curve_series(run: AnalysisRun, sweep_id: int | None, show_intercept: bool) -> Iterator[Series]:
    """Show every measured point, the fitted level means and optional extrapolation."""
    fit = run.fi
    if fit is None:
        raise ValueError("Run FI analysis before plotting")
    steps = [s.fi for s in run.sweeps if s.fi and s.fi.delta_current_pa is not None]
    yield Series("Steps", np.array([s.delta_current_pa for s in steps]),
                 np.array([s.frequency_hz for s in steps]), "#385778", "markers")
    if fit.fi_slope_hz_per_pa is not None:
        rates = mean_rates(s for s in steps if s.included_in_fi_fit)
        x = np.array(list(rates))
        yield Series("Fit means", x, np.array(list(rates.values())), "#00806b", "markers")
        ends = x[[0, -1]]
        y = fit.fi_slope_hz_per_pa * ends + fit.fi_intercept_hz
        yield Series("Linear fit", ends, y, "#00806b")
        if show_intercept and fit.fi_x_intercept_pa is not None:
            yield Series("Extrapolation", np.array([fit.fi_x_intercept_pa, ends[0]]),
                         np.array([0., y[0]]), "#82669c")
    if sweep_id is not None:
        step = run.get_sweep(sweep_id).fi
        if step and step.delta_current_pa is not None:
            yield Series(f"Sweep {sweep_id}", np.array([step.delta_current_pa]),
                         np.array([step.frequency_hz]), "#c04d17", "markers")


def step_series(recording: Recording, run: AnalysisRun, sweep_id: int) -> Iterator[Series]:
    """Align response, command and complete within-step intervals on the sweep clock."""
    run.check_recording(recording)
    row = run.get_sweep(sweep_id)
    step = row.fi
    if step is None:
        raise ValueError("No measured FI step on this sweep")
    source = next(s for s in recording.sweeps if s.sweep_id == sweep_id)
    for index, (trace, label) in enumerate(((source.voltage, "Raw Vm"), (source.current, "Command")), 1):
        if trace is not None:
            region = slice(*trace.time_s.searchsorted([step.start_s - .02, step.stop_s + .02]))
            yield Series(label, trace.time_s[region], trace.values[region], "#385778", row=index)
    spikes = tuple(s for s in row.spikes if s.epoch_id == step.epoch_id)
    if spikes:
        for _, label, color, x, y in iter_overlays(spikes, STACK, None, vm_only=True):
            yield Series(label, x, y, color, "markers")
        yield Series("Latency", np.array([step.start_s, spikes[0].threshold_s]),
                     np.full(2, spikes[0].threshold_mv), "#7142ac")
    if len(spikes) >= 2:
        yield Series("Instantaneous", np.array([s.threshold_s for s in spikes[1:]]),
                     np.array([s.instantaneous_frequency_hz for s in spikes[1:]]), "#00806b", "lines+markers", 3)
