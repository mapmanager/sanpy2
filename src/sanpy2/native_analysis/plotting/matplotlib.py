"""Inspect one sweep with synchronized voltage and derivative plots."""

from collections.abc import Sequence

import matplotlib.pyplot as plt
from matplotlib.figure import Figure

from sanpy2.native_analysis.plotting.data import (
    DETAIL, STACK, Events, SweepEvents, Window, _plot_run, _stack, _window, iter_overlays,
)
from sanpy2.native_analysis.filtering import compute_dvdt, filter_voltage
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
    dvdt = compute_dvdt(trace, voltage_mv=mv)
    window = _window(trace, time_range_s)
    fig, (vm, derivative) = plt.subplots(2, sharex=True, figsize=(12, 7), layout="constrained")
    if params.filter_method != "none":
        vm.plot(t[window], trace.values[window], color="0.7", label="Raw")
        derivative.plot(t[window], compute_dvdt(trace)[window], color="0.7", label="Raw")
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
    """Plot the spikes that were detected, to check that they are right.

    ```python
    plot_run(recording, run, sweep_id=17)
    ```

    With a sweep_id, the plot shows the voltage of that sweep above its rate of
    change (dV/dt). Without one, it stacks the voltage of every sweep.

    Args:
        recording: Recording that was analyzed.
        run: Analysis to plot, as an
            [AnalysisRun][sanpy2.native_analysis.run.AnalysisRun].
        sweep_id: ID of the sweep to plot. The default plots every sweep.
        time_range_s: Start and end of the part to plot, in seconds. The default
            plots the whole sweep.
        features: What to mark on each spike, as a list of columns from the
            spikes table. Choose from:

            - `"threshold_mv"`, `"peak_mv"`, `"trough_mv"` and `"fast_ahp_mv"`:
              the point where each was measured.
            - `"upstroke_dvdt"` and `"downstroke_dvdt"`: the fastest rise and
              fall.
            - `"hw10_s"`, `"hw20_s"`, `"hw50_s"`, `"hw80_s"` and `"hw90_s"`: the
              width at that percentage of the spike height.
            - `"trough_amplitude_mv"`, `"fast_ahp_amplitude_mv"` and
              `"fast_ahp_hw50_s"`: a line showing the size or duration.

            Each width, including `"fast_ahp_hw50_s"`, also has a rising and a
            falling point, such as `"hw50_rising_s"` and `"hw50_falling_s"`.

            The default for one sweep is threshold, peak, upstroke, downstroke,
            50% width and fast AHP. For every sweep it is threshold and peak.
        offset_mv: Distance between stacked sweeps, in mV.

    Returns:
        The figure, as a Matplotlib figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: Spikes were not detected, detection failed on the sweep, the
            AnalysisRun belongs to another recording, or a feature or time range is
            invalid.
    """
    return _plot_run(recording, run, sweep_id, time_range_s, features, offset_mv,
                     plot_detection, plot_sweeps)


def plot_passive(recording: Recording, run: AnalysisRun, sweep_id: int,
                 role: PassiveRole = "seal_test", *, residuals: bool = False) -> Figure:
    """Plot a passive response, with its steady voltage, sag and time constant.

    Args:
        recording: Recording that was analyzed.
        run: Analysis to plot, as an
            [AnalysisRun][sanpy2.native_analysis.run.AnalysisRun]. An epoch without a
            PassiveResult is plotted without markings.
        sweep_id: ID of the sweep to plot.
        role: Role of the epoch to plot. Choose one:

            - `"seal_test"` (default): the seal test epoch.
            - `"stim"`: the stimulus epoch. It is measured only when it has no spikes.
        residuals: Whether to add a plot of the difference between the voltage
            and the fitted curve. The default is False.

    Returns:
        The figure, as a Matplotlib figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: The sweep has no epoch with this role or has several, or the
            AnalysisRun belongs to another recording.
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
    """Plot the QC windows of one sweep, with the mean and slope of each.

    Args:
        recording: Recording that was analyzed.
        run: Analysis to plot, as an
            [AnalysisRun][sanpy2.native_analysis.run.AnalysisRun]. It must include QC.
        sweep_id: ID of the sweep to plot.
        view: Which part of the sweep to plot. Choose one:

            - `"full"` (default): the whole sweep.
            - `"pre"`: the baseline before the stimulus.
            - `"post"`: the baseline after the stimulus.

    Returns:
        The figure, as a Matplotlib figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: The sweep has no QcResult, or no window for this view, or the
            AnalysisRun belongs to another recording.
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
    """Plot the FI curve, spike frequency against stimulus current, with the fitted line.

    Args:
        run: Analysis to plot, as an
            [AnalysisRun][sanpy2.native_analysis.run.AnalysisRun]. It must include the
            FI analysis.
        sweep_id: ID of a sweep to highlight. The default highlights none.
        show_intercept: Whether to extend the line down to a firing rate of
            zero. The default is False.

    Returns:
        The figure, as a Matplotlib figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: The AnalysisRun does not include the FI analysis.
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
    """Plot the spikes during the stim epoch of one sweep.

    The plot shows the voltage, the current and the firing rate between
    neighboring spikes.

    Args:
        recording: Recording that was analyzed.
        run: Analysis to plot, as an
            [AnalysisRun][sanpy2.native_analysis.run.AnalysisRun]. It must include the
            FI analysis.
        sweep_id: ID of the sweep to plot.

    Returns:
        The figure, as a Matplotlib figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: The sweep has no FiStepResult, or the AnalysisRun belongs to another
            recording.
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
