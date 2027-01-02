"""Create Matplotlib figures without displaying them."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.plotting import _data
from sanpy2.recording import Recording

if TYPE_CHECKING:
    from matplotlib.figure import Figure


def plot_sweep(recording: Recording, sweep_id: int, run: AnalysisRun | None = None) -> Figure:
    """Plot the voltage and current of one sweep, with its epochs.

    Use this to look at a recording before you analyze it.

    Args:
        recording: Recording to plot.
        sweep_id: ID of the sweep to plot.
        run: Results of analyzing the recording. With them, the plot marks the
            threshold, peak and trough of each spike.

    Returns:
        The figure, as a Matplotlib figure.

    Raises:
        ValueError: The recording has no such sweep, or the results belong to
            another recording.
    """
    sweep = _data.select(recording, sweep_id, run)
    import matplotlib.pyplot as plt
    fig, voltage_ax = plt.subplots(figsize=(10, 4), layout="constrained")
    current_ax = voltage_ax.twinx()
    voltage_ax.plot(sweep.voltage.time_s, sweep.voltage.values, color="tab:blue")
    voltage_ax.set(xlabel="Sweep time (s)", ylabel="Voltage (mV)",
                   title=f"Sweep {sweep.sweep_id}")
    voltage_ax.yaxis.label.set_color("tab:blue")
    current_ax.set_ylabel("Command current (pA)", color="tab:orange")
    if sweep.current is not None:
        current_ax.plot(sweep.current.time_s, sweep.current.values, color="tab:orange")
    else:
        current_ax.set_yticks([])
        current_ax.text(.98, .04, "Current unavailable", transform=current_ax.transAxes, ha="right")

    for index, epoch in enumerate(sweep.epochs.epochs):
        voltage_ax.axvline(epoch.start_s, color="0.45", linestyle="--", linewidth=.8)
        voltage_ax.annotate(
            epoch.role.value, xy=(epoch.start_s, .96), xycoords=voltage_ax.get_xaxis_transform(),
            xytext=(3, -14 * (index % 2)), textcoords="offset points", va="top", color="0.25",
        )
    voltage_ax.set_xlim(sweep.voltage.time_s[0], sweep.voltage.stop_s)
    styles = {"threshold_mv": "^", "peak_mv": "o", "trough_mv": "v"}
    for field, label, color, times, voltages in _data.markers(run, sweep_id):
        marker = styles[field]
        voltage_ax.scatter(times, voltages, marker=marker, color=color, label=label, zorder=4)
    if voltage_ax.collections:
        voltage_ax.legend(loc="lower right")
    return fig


def plot_sweeps(recording: Recording, sweep_ids: Sequence[int] | None = None) -> Figure:
    """Plot the voltage of several sweeps on top of each other.

    Args:
        recording: Recording to plot.
        sweep_ids: IDs of the sweeps to plot. The default plots every sweep.

    Returns:
        The figure, as a Matplotlib figure.

    Raises:
        ValueError: sweep_ids is empty, or the recording has no such sweep.
    """
    import matplotlib.pyplot as plt
    sweeps = _data.overlay(recording, sweep_ids)
    fig, ax = plt.subplots(layout="constrained")
    for sweep in sweeps:
        ax.plot(sweep.voltage.time_s, sweep.voltage.values, label=f"Sweep {sweep.sweep_id}")
    ax.set(xlabel="Sweep time (s)", ylabel="Voltage (mV)")
    ax.legend()
    return fig
