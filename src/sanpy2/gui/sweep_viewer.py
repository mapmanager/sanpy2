"""Render SanPy2 sweeps in notebooks using the optional GUI extra."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.plotting.matplotlib import plot_sweep
from sanpy2.recording import Recording

if TYPE_CHECKING:
    from ipywidgets import VBox


def sweep_browser(recording: Recording, run: AnalysisRun | None = None) -> VBox:
    """Step through the sweeps of a recording in a notebook.

    Args:
        recording: Recording to browse.
        run: Results of analyzing the recording. With them, the browser marks the
            spikes and starts on the first sweep that has any.

    Returns:
        The browser. Put it on the last line of a notebook cell to show it.
    """
    import ipywidgets as widgets
    import matplotlib.pyplot as plt
    from IPython.display import display

    spiking_ids = {s.sweep_id for s in run.sweeps if s.spikes} if run else set()
    position = next((i for i, sweep in enumerate(recording.sweeps)
                     if sweep.sweep_id in spiking_ids), 0)
    previous = widgets.Button(description="Previous sweep")
    following = widgets.Button(description="Next sweep")
    label = widgets.Label()
    output = widgets.Output()

    def render() -> None:
        sweep = recording.sweeps[position]
        label.value = f"{position + 1} / {len(recording.sweeps)} · Sweep {sweep.sweep_id}"
        previous.disabled = position == 0
        following.disabled = position == len(recording.sweeps) - 1
        with output:
            output.clear_output(wait=True)
            figure = plot_sweep(recording, sweep.sweep_id, run)
            display(figure)
            plt.close(figure)

    def move(delta: int) -> None:
        nonlocal position
        position = min(max(position + delta, 0), len(recording.sweeps) - 1)
        render()

    previous.on_click(lambda _: move(-1))
    following.on_click(lambda _: move(1))
    render()
    return widgets.VBox([widgets.HBox([previous, following, label]), output])
