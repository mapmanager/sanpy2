"""Build interactive Plotly figures independently of Jupyter and widgets."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.plotting import _data
from sanpy2.recording import Recording

if TYPE_CHECKING:
    from plotly.graph_objects import Figure


def plot_sweep(recording: Recording, sweep_id: int, run: AnalysisRun | None = None) -> Figure:
    """Plot the voltage and current of one sweep, with its epochs.

    Use this to look at a recording before you analyze it.

    Args:
        recording: Recording to plot.
        sweep_id: ID of the sweep to plot.
        run: Results of analyzing the recording. With them, the plot marks the
            threshold, peak and trough of each spike.

    Returns:
        The figure, as a Plotly figure.

    Raises:
        ValueError: The recording has no such sweep, or the results belong to
            another recording.
    """
    import plotly.graph_objects as go
    sweep = _data.select(recording, sweep_id, run)
    from plotly.subplots import make_subplots

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(x=sweep.voltage.time_s, y=sweep.voltage.values, name="Voltage"))
    if sweep.current is not None:
        fig.add_trace(go.Scatter(x=sweep.current.time_s, y=sweep.current.values,
                                 name="Command current"), secondary_y=True)
        fig.update_yaxes(title_text="Command current (pA)", secondary_y=True)
    for index, epoch in enumerate(sweep.epochs.epochs):
        fig.add_vline(x=epoch.start_s, line_dash="dot", line_color="gray", annotation_text=epoch.role.value,
                      annotation_yshift=-18 * (index % 2))
    for _, label, color, times, values in _data.markers(run, sweep_id):
        fig.add_trace(go.Scatter(x=times, y=values, mode="markers", marker_color=color, name=label))
    fig.update_yaxes(title_text="Voltage (mV)", secondary_y=False)
    fig.update_layout(title=f"Sweep {sweep_id}", xaxis_title="Sweep time (s)", template="plotly_white")
    return fig


def plot_sweeps(recording: Recording, sweep_ids: Sequence[int] | None = None) -> Figure:
    """Plot the voltage of several sweeps on top of each other.

    Args:
        recording: Recording to plot.
        sweep_ids: IDs of the sweeps to plot. The default plots every sweep.

    Returns:
        The figure, as a Plotly figure.

    Raises:
        ValueError: sweep_ids is empty, or the recording has no such sweep.
    """
    import plotly.graph_objects as go
    sweeps = _data.overlay(recording, sweep_ids)
    fig = go.Figure()
    for sweep in sweeps:
        fig.add_trace(go.Scatter(x=sweep.voltage.time_s, y=sweep.voltage.values,
                                 mode="lines", name=f"Sweep {sweep.sweep_id}"))
    fig.update_layout(xaxis_title="Sweep time (s)", yaxis_title="Voltage (mV)", template="plotly_white")
    return fig
