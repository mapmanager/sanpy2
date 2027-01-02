"""Explore native detections with linked Plotly time axes."""

from collections.abc import Sequence

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from sanpy2.native_analysis.filtering import compute_dvdt, filter_voltage
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.plotting.data import (
    DETAIL, STACK, Events, SweepEvents, Window, _plot_run, _stack, _window, iter_overlays,
)
from sanpy2.native_analysis.plotting._fi import curve_series, step_series
from sanpy2.native_analysis.plotting._passive import passive_series
from sanpy2.native_analysis.plotting._qc import COLORS, View, qc_data, visible_samples
from sanpy2.native_analysis.settings import PassiveRole
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.recording import Recording, Trace

_BLUE = "#2563ac"
_ORANGE = "#e68011"


def plot_detection(trace: Trace, events: Events, params: DetectionParameters, *,
                   time_range_s: Window = None, features: Sequence[str] = DETAIL) -> go.Figure:
    """Inspect voltage and derivative with synchronized horizontal zoom.

    Args:
        trace: Raw sweep voltage.
        events: Events detected on this trace.
        params: Settings used to detect the events.
        time_range_s: Optional inclusive display interval in seconds.
        features: Result fields to draw using their plot metadata.

    Returns:
        Interactive figure with sample-aligned onsets and peaks.

    Raises:
        ValueError: Invalid interval, feature or filter.
    """
    t = trace.time_s
    mv = filter_voltage(trace, params)
    dvdt = compute_dvdt(trace, voltage_mv=mv)
    window = _window(trace, time_range_s)
    fig = make_subplots(rows=2, shared_xaxes=True, vertical_spacing=.06)
    filtered = params.filter_method != "none"
    for row, values in enumerate((mv, dvdt), start=1):
        if filtered:
            raw = trace.values if row == 1 else compute_dvdt(trace)
            fig.add_trace(go.Scattergl(x=t[window], y=raw[window], mode="lines", name="Raw", line_color="#adb5bd",
                                       legendgroup="raw", showlegend=row == 1), row=row, col=1)
        fig.add_trace(go.Scattergl(x=t[window], y=values[window], mode="lines", line_color=_BLUE,
                                   name=params.filter_method if filtered else "Raw",
                                   legendgroup="signal", showlegend=row == 1), row=row, col=1)
    for plot, label, color, x, y in iter_overlays(events, features, time_range_s):
        row = 1 if plot.signal == "vm" else 2
        fig.add_trace(go.Scattergl(
            x=x, y=y, mode="markers" if plot.geometry == "point" else "lines",
            name=label, marker=dict(color=color, size=8), line=dict(color=color, width=3),
            legendgroup=label, showlegend=row == 1,
        ), row=row, col=1)
    fig.add_hline(y=params.dvdt_threshold, row=2, col=1, line_dash="dash", line_color=_ORANGE)
    fig.update_yaxes(title_text="Vm (mV)", row=1, col=1)
    fig.update_yaxes(title_text="dV/dt (mV/ms)", row=2, col=1)
    fig.update_xaxes(title_text="Time (s)", row=2, col=1)
    fig.update_layout(template="plotly_white", height=680, dragmode="zoom")
    return fig


def plot_sweeps(recording: Recording, events: SweepEvents, params: DetectionParameters,
                *, offset_mv: float = 100, time_range_s: Window = None,
                features: Sequence[str] = STACK) -> go.Figure:
    """Plot successive analyzed sweeps with offsets and unshifted voltage on hover.

    Args:
        recording: Source sweeps in display order.
        events: Detected spikes keyed by sweep ID, including empty tuples.
        params: Settings used to detect the events.
        offset_mv: Display increment per sweep in mV.
        time_range_s: Optional inclusive display interval in seconds.
        features: Result fields to draw using their plot metadata.

    Returns:
        Interactive figure with the first sweep at its original voltage.

    Raises:
        KeyError: A sweep ID is missing from events.
        ValueError: Invalid interval, feature or filter.
    """
    fig = go.Figure()
    ticks, labels = [], []
    for sid, shift, t, mv, spikes in _stack(recording, events, params, offset_mv, time_range_s):
        ticks.append(mv[0] + shift)
        labels.append(str(sid))
        series = [("Vm", _BLUE, t, mv, "lines")]
        for plot, label, color, x, y in iter_overlays(spikes, features, time_range_s, vm_only=True):
            series.append((label, color, x, y, "markers" if plot.geometry == "point" else "lines"))
        for name, color, x, y, mode in series:
            fig.add_trace(go.Scattergl(
                x=x, y=y + shift, customdata=y, mode=mode, line=dict(color=color, width=1 if name == "Vm" else 3),
                marker=dict(color=color, size=6), name=name, legendgroup=name, showlegend=len(labels) == 1,
                hovertemplate=f"Sweep {sid} · {name}<br>" + "%{x:.5f} s · %{customdata:.2f} mV<extra></extra>",
            ))
    fig.update_yaxes(title_text="Sweep ID", tickvals=ticks, ticktext=labels)
    fig.update_layout(template="plotly_white", height=max(500, 55 * len(labels)),
                      xaxis_title="Time (s)", title=f"Vm · {offset_mv:g} mV per sweep")
    return fig


def plot_run(recording: Recording, run: AnalysisRun, sweep_id: int | None = None, *,
             time_range_s: Window = None, features: Sequence[str] | None = None,
             offset_mv: float = 100) -> go.Figure:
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
        The figure, as a Plotly figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: Spikes were not detected, detection failed on the sweep, the
            AnalysisRun belongs to another recording, or a feature or time range is
            invalid.
    """
    return _plot_run(recording, run, sweep_id, time_range_s, features, offset_mv,
                     plot_detection, plot_sweeps)


def plot_passive(recording: Recording, run: AnalysisRun, sweep_id: int,
                 role: PassiveRole = "seal_test", *, residuals: bool = False) -> go.Figure:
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
        The figure, as a Plotly figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: The sweep has no epoch with this role or has several, or the
            AnalysisRun belongs to another recording.
    """
    lines = list(passive_series(recording, run, sweep_id, role, residuals=residuals))
    has_fit_error = any(line.row == 3 for line in lines)
    heights = [3, 1, 1] if has_fit_error else [3, 1]
    fig = make_subplots(rows=len(heights), cols=1, shared_xaxes=True, row_heights=heights, vertical_spacing=.06)
    for line in lines:
        fig.add_trace(go.Scatter(x=line.x, y=line.y, name=line.label, mode=line.mode,
                                 marker=dict(color=line.color, size=8),
                                 line=dict(color=line.color, width=2, dash="dash" if line.label == "Tau fit" else "solid")),
                      row=line.row, col=1)
    fig.update_yaxes(title_text="Vm (mV)", row=1, col=1)
    fig.update_yaxes(title_text="Current (pA)", row=2, col=1)
    if has_fit_error:
        fig.add_hline(y=0, line_dash="dot", line_color="#748094", row=3, col=1)
        fig.update_yaxes(title_text="Residual (mV)", row=3, col=1)
    fig.update_xaxes(title_text="Time (s)", row=len(heights), col=1)
    fig.update_layout(template="plotly_white", height=630 if has_fit_error else 520,
                      dragmode="zoom", title=f"{role} · sweep {sweep_id}")
    return fig


def plot_qc(recording: Recording, run: AnalysisRun, sweep_id: int, *, view: View = "full") -> go.Figure:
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
        The figure, as a Plotly figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: The sweep has no QcResult, or no window for this view, or the
            AnalysisRun belongs to another recording.
    """
    sweep, windows = qc_data(recording, run, sweep_id, view)
    rows = 1 if sweep.current is None else 2
    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, row_heights=[3, 1][:rows])
    for row, trace in enumerate((sweep.voltage, sweep.current), 1):
        if trace is not None:
            x, y = visible_samples(trace, view, windows)
            fig.add_trace(go.Scattergl(x=x, y=y, mode="lines",
                                       line=dict(color="#385778", width=1), showlegend=False), row=row, col=1)
            fig.update_yaxes(title_text="Vm (mV)" if row == 1 else "Current (pA)", row=row, col=1)
    for side, bounds, segments in windows:
        color = COLORS[side]
        fig.add_vrect(x0=bounds[0], x1=bounds[1], fillcolor=color, opacity=.1, line_width=0)
        for label, y in segments.items():
            fig.add_trace(go.Scatter(x=bounds, y=y, name=f"{side} {label}", mode="lines",
                                     line=dict(color=color, width=2, dash="dash" if label == "Mean" else "solid")),
                          row=1, col=1)
    if view != "full":
        fig.update_xaxes(range=windows[0].bounds)
    fig.update_xaxes(title_text="Time (s)", row=rows, col=1)
    fig.update_layout(title=f"Sweep {sweep_id} · {view}", template="plotly_white", height=480, dragmode="zoom")
    return fig


def plot_fi(run: AnalysisRun, *, sweep_id: int | None = None, show_intercept: bool = False) -> go.Figure:
    """Plot the FI curve, spike frequency against stimulus current, with the fitted line.

    Args:
        run: Analysis to plot, as an
            [AnalysisRun][sanpy2.native_analysis.run.AnalysisRun]. It must include the
            FI analysis.
        sweep_id: ID of a sweep to highlight. The default highlights none.
        show_intercept: Whether to extend the line down to a firing rate of
            zero. The default is False.

    Returns:
        The figure, as a Plotly figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: The AnalysisRun does not include the FI analysis.
    """
    fig = go.Figure()
    for line in curve_series(run, sweep_id, show_intercept):
        fig.add_scatter(x=line.x, y=line.y, mode=line.mode, name=line.label,
                        marker=dict(size=9, color=line.color),
                        line=dict(color=line.color, dash="dash" if line.label == "Extrapolation" else "solid"))
    if run.fi.observed_rheobase_pa is not None:
        fig.add_vline(x=run.fi.observed_rheobase_pa, line_dash="dot", annotation_text="Rheobase")
    fig.update_layout(template="plotly_white", height=360, xaxis_title="Current increment (pA)",
                      yaxis_title="Step rate (Hz)", margin=dict(t=35, b=45))
    return fig


def plot_fi_step(recording: Recording, run: AnalysisRun, sweep_id: int) -> go.Figure:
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
        The figure, as a Plotly figure.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: The sweep has no FiStepResult, or the AnalysisRun belongs to another
            recording.
    """
    labels = ("Vm (mV)", "Current (pA)", "Instantaneous (Hz)")
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[3, 1, 2], vertical_spacing=.055)
    for line in step_series(recording, run, sweep_id):
        fig.add_scatter(x=line.x, y=line.y, mode=line.mode, name=line.label, line_color=line.color,
                        marker_color=line.color, row=line.row, col=1)
    step = run.get_sweep(sweep_id).fi
    for i, label in enumerate(labels, 1):
        fig.update_yaxes(title_text=label, row=i, col=1)
    fig.add_vrect(x0=step.start_s, x1=step.stop_s, fillcolor="#00806b", opacity=.06, line_width=0)
    fig.update_xaxes(title_text="Sweep time (s)", row=3, col=1)
    fig.update_layout(template="plotly_white", title=f"Sweep {sweep_id} · {step.spike_count} spikes", height=540)
    return fig
