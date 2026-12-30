"""Inspect one sweep with synchronized voltage and derivative plots."""

from collections.abc import Sequence

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import Figure

from sanpy2.native_analysis.plotting.data import (
    DETAIL, STACK, Events, SweepEvents, Window, _plot_run, _stack, _window, iter_overlays,
)
from sanpy2.native_analysis.filtering import filter_voltage
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.plotting._fi import curve_series, step_series
from sanpy2.native_analysis.plotting._passive import passive_series
from sanpy2.native_analysis.plotting._qc import COLORS, View, qc_data, visible_samples
from sanpy2.native_analysis.settings import PassiveRole
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.recording import Recording, Trace


def plot_detection(trace: Trace, events: Events, params: DetectionParameters, *,
                   time_range_s: Window = None, features: Sequence[str] = DETAIL) -> Figure:
    """Plot the waveform and sample-aligned derivative for inspection.

    Args:
        trace: Raw voltage trace.
        events: Accepted events detected on this trace using params.
        params: Effective settings for the waveform and threshold line.
        time_range_s: Optional inclusive display interval in seconds.
        features: Result fields to draw using their plot metadata.

    Returns:
        Figure with a shared time axis for zooming and panning.

    Raises:
        ValueError: Invalid interval, feature or filter.
    """
    t = trace.time_s
    mv = filter_voltage(trace, params)
    dvdt = np.gradient(mv, t) / 1000
    window = _window(trace, time_range_s)
    fig, (vm, derivative) = plt.subplots(2, sharex=True, figsize=(12, 7), layout="constrained")
    if params.filter_method != "none":
        vm.plot(t[window], trace.values[window], color="0.7", label="Raw")
        derivative.plot(t[window], np.gradient(trace.values, t)[window] / 1000, color="0.7", label="Raw")
    label = "Raw" if params.filter_method == "none" else params.filter_method
    vm.plot(t[window], mv[window], label=label)
    vm.set_ylabel("Vm (mV)")
    derivative.plot(t[window], dvdt[window], label=label)
    derivative.axhline(params.dvdt_threshold, color="tab:orange", ls="--", label="Threshold")
    for plot, label, color, x, y in iter_overlays(events, features, time_range_s):
        axis = vm if plot.signal == "vm" else derivative
        if plot.geometry == "point":
            axis.scatter(x, y, color=color, label=label, zorder=3)
        else:
            axis.plot(x, y, color=color, label=label, lw=2, zorder=4)
    derivative.set_ylabel("dV/dt (mV/ms)")
    derivative.set_xlabel("Time (s)")
    for axis in (vm, derivative):
        axis.legend(loc="upper left", bbox_to_anchor=(1, 1))
    return fig


def plot_sweeps(recording: Recording, events: SweepEvents, params: DetectionParameters,
                *, offset_mv: float = 100, time_range_s: Window = None,
                features: Sequence[str] = STACK) -> Figure:
    """Stack the analyzed voltage traces and their accepted events.

    Args:
        recording: Source sweeps in display order.
        events: Detected spikes keyed by sweep ID, including empty tuples.
        params: Settings used to detect the events.
        offset_mv: Display increment per sweep in mV.
        time_range_s: Optional inclusive display interval in seconds.
        features: Result fields to draw using their plot metadata.

    Returns:
        Figure with the first sweep at its original voltage.

    Raises:
        KeyError: A sweep ID is missing from events.
        ValueError: Invalid interval, feature or filter.
    """
    fig, ax = plt.subplots(figsize=(12, max(5, len(recording.sweeps) * .5)), layout="constrained")
    for sid, shift, t, mv, spikes in _stack(recording, events, params, offset_mv, time_range_s):
        ax.plot(t, mv + shift, color="tab:blue", lw=.9)
        ax.text(-.01, mv[0] + shift, str(sid), transform=ax.get_yaxis_transform(),
                ha="right", va="center")
        first = len(ax.texts) == 1
        for plot, label, color, x, y in iter_overlays(spikes, features, time_range_s, vm_only=True):
            if plot.geometry == "point":
                ax.scatter(x, y + shift, color=color, s=12, label=label if first else None, zorder=3)
            else:
                ax.plot(x, y + shift, color=color, label=label if first else None, zorder=4)
    ax.yaxis.tick_right()
    ax.yaxis.set_label_position("right")
    ax.set(xlabel="Time (s)", ylabel="Offset Vm (mV)", title=f"Sweep ID · {offset_mv:g} mV per sweep")
    ax.legend(loc="lower right")
    return fig


def plot_run(recording: Recording, run: AnalysisRun, sweep_id: int | None = None, *,
             time_range_s: Window = None, features: Sequence[str] | None = None,
             offset_mv: float = 100) -> Figure:
    """View one sweep or stack all sweeps using the recorded detection settings.

    Args:
        recording: Original waveforms.
        run: Native analysis of this recording.
        sweep_id: Source identifier for detail, or None for all sweeps.
        time_range_s: Inclusive display limits in seconds.
        features: Optional feature names overriding the view defaults.
        offset_mv: Vertical spacing in the stacked view.

    Returns:
        Figure with overlays from the selected run.

    Raises:
        KeyError: Unknown sweep.
        ValueError: Mismatched recording, failed detection or invalid display options.
    """
    return _plot_run(recording, run, sweep_id, time_range_s, features, offset_mv,
                     plot_detection, plot_sweeps)


def plot_passive(recording: Recording, run: AnalysisRun, sweep_id: int,
                 role: PassiveRole = "seal_test", *, residuals: bool = False) -> Figure:
    """Plot a pulse, its measured windows and the stored fit without refitting.

    Args:
        recording: Source waveforms.
        run: Analysis snapshot with passive measurements.
        sweep_id: Source sweep identifier.
        role: Pulse family, either seal_test or stim. Unmeasured pulses show raw data.
        residuals: Show analysis Vm minus the fitted curve when a fit exists.

    Returns:
        Linked Vm and injected current panels with sweep-relative seconds.

    Raises:
        KeyError: Unknown sweep identifier.
        ValueError: Missing or ambiguous pulse, or mismatched recording.
    """
    lines = list(passive_series(recording, run, sweep_id, role, residuals=residuals))
    has_fit_error = any(line.row == 3 for line in lines)
    heights = [3, 1, 1] if has_fit_error else [3, 1]
    fig, axes = plt.subplots(len(heights), sharex=True, height_ratios=heights,
                             figsize=(10, 6 if has_fit_error else 5), layout="constrained")
    for line in lines:
        style = "o" if line.mode == "markers" else "--" if line.label == "Tau fit" else "-"
        axes[line.row - 1].plot(line.x, line.y, style, label=line.label, color=line.color)
    axes[0].set(title=f"{role} · sweep {sweep_id}", ylabel="Vm (mV)")
    axes[0].legend(loc="upper left", bbox_to_anchor=(1, 1))
    axes[1].set_ylabel("Current (pA)")
    if has_fit_error:
        axes[2].axhline(0, color="#748094", ls=":")
        axes[2].set_ylabel("Residual (mV)")
    axes[-1].set_xlabel("Time (s)")
    return fig


def plot_qc(recording: Recording, run: AnalysisRun, sweep_id: int, *, view: View = "full") -> Figure:
    """Plot raw voltage, current and stored QC statistics on shared time axes.

    Args:
        recording: Source recording.
        run: Native snapshot with sweep QC.
        sweep_id: Source sweep identifier.
        view: Full sweep or a close-up of the pre or post window.

    Returns:
        Figure with shaded windows, dashed means and solid linear fits.

    Raises:
        KeyError: Unknown sweep ID.
        ValueError: Missing QC result, unavailable view or inconsistent source.
    """
    sweep, windows = qc_data(recording, run, sweep_id, view)
    rows = 1 if sweep.current is None else 2
    fig, axes = plt.subplots(rows, 1, squeeze=False, sharex=True, figsize=(10, 4),
                             height_ratios=[3, 1][:rows], layout="constrained")
    vm = axes[0, 0]
    for axis, trace, label in zip(axes[:, 0], (sweep.voltage, sweep.current), ("Vm (mV)", "Current (pA)")):
        axis.plot(*visible_samples(trace, view, windows), color="#385778", lw=1)
        axis.set_ylabel(label)
        for side, bounds, _ in windows:
            axis.axvspan(*bounds, color=COLORS[side], alpha=.1)
    for side, bounds, segments in windows:
        for label, y in segments.items():
            vm.plot(bounds, y, "--" if label == "Mean" else "-", color=COLORS[side], label=f"{side} {label}")
    if view != "full":
        vm.set_xlim(windows[0].bounds)
    if any(window.segments for window in windows):
        vm.legend(loc="upper left", bbox_to_anchor=(1, 1))
    axes[-1, 0].set_xlabel("Time (s)")
    vm.set_title(f"Sweep {sweep_id} · {view}")
    return fig


def plot_fi(run: AnalysisRun, *, sweep_id: int | None = None, show_intercept: bool = False) -> Figure:
    """Plot firing rate against current increment, including silent responses.

    Args:
        run: Snapshot with FI results.
        sweep_id: Optional sweep to highlight.
        show_intercept: Extend the fitted line to its current-axis intercept.

    Returns:
        FI curve with the observed rheobase marked separately.

    Raises:
        ValueError: Missing FI analysis.
        KeyError: Unknown sweep.
    """
    fig, ax = plt.subplots(figsize=(6, 4), layout="constrained")
    for line in curve_series(run, sweep_id, show_intercept):
        style = "o" if line.mode == "markers" else "--" if line.label == "Extrapolation" else "-"
        ax.plot(line.x, line.y, style, color=line.color, label=line.label)
    if run.fi.observed_rheobase_pa is not None:
        ax.axvline(run.fi.observed_rheobase_pa, ls=":", color="0.3", label="Rheobase")
    ax.set(xlabel="Current increment (pA)", ylabel="Step rate (Hz)")
    ax.legend(fontsize="small")
    return fig


def plot_fi_step(recording: Recording, run: AnalysisRun, sweep_id: int) -> Figure:
    """Link voltage, current and instantaneous frequency for one stimulus.

    Args:
        recording: Original recording.
        run: Snapshot with FI results.
        sweep_id: Source sweep to inspect.

    Returns:
        Three synchronized panels in sweep-relative seconds.

    Raises:
        KeyError: Unknown sweep.
        ValueError: Mismatched source or missing step.
    """
    labels = ("Vm (mV)", "Current (pA)", "Instantaneous (Hz)")
    fig, axes = plt.subplots(3, 1, sharex=True, figsize=(8, 5), height_ratios=[3, 1, 2], layout="constrained")
    for line in step_series(recording, run, sweep_id):
        style = {"lines": "-", "markers": "o", "lines+markers": "-o"}[line.mode]
        axes[line.row - 1].plot(line.x, line.y, style, color=line.color, ms=4, lw=1, label=line.label)
    step = run.get_sweep(sweep_id).fi
    for ax, label in zip(axes, labels):
        ax.set_ylabel(label)
        ax.axvspan(step.start_s, step.stop_s, color="#00806b", alpha=.06)
    axes[0].legend(loc="upper left", bbox_to_anchor=(1, 1), fontsize="small")
    axes[0].set_title(f"Sweep {sweep_id} · {step.spike_count} spikes")
    axes[-1].set_xlabel("Sweep time (s)")
    return fig
