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
    """Plot voltage and command current with epoch boundaries and optional spike features.

    Args:
        recording: Normalized recording containing the sweep.
        sweep_id: Sweep identifier, independent of its list position.
        run: Optional matching analysis for threshold, peak and trough markers.

    Returns:
        A Matplotlib figure ready to display or save.

    Raises:
        ValueError: The sweep is missing or the run belongs to another recording.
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
    """Overlay voltage traces on their own time axes.

    Args:
        recording: Recording to inspect.
        sweep_ids: Ordered sweep identifiers. Omit to overlay all sweeps.

    Returns:
        A Matplotlib figure ready to display or save.

    Raises:
        ValueError: The selection is empty or a sweep is missing.
    """
    import matplotlib.pyplot as plt
    sweeps = _data.overlay(recording, sweep_ids)
    fig, ax = plt.subplots(layout="constrained")
    for sweep in sweeps:
        ax.plot(sweep.voltage.time_s, sweep.voltage.values, label=f"Sweep {sweep.sweep_id}")
    ax.set(xlabel="Sweep time (s)", ylabel="Voltage (mV)")
    ax.legend()
    return fig
