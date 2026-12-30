"""Select saved measurements for either renderer without fitting or detecting."""

from collections.abc import Iterator, Sequence

from numpy.typing import NDArray

from sanpy2.native_analysis.plotting.data import iter_overlays
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.recording import Recording, Sweep


def select(recording: Recording, sweep_id: int, run: AnalysisRun | None = None) -> Sweep:
    """Check the source identity and select by sweep ID, independent of position."""
    if run is not None:
        run.check_recording(recording)
    for sweep in recording.sweeps:
        if sweep.sweep_id == sweep_id:
            return sweep
    raise ValueError(f"Unknown sweep ID {sweep_id}")


def overlay(recording: Recording, sweep_ids: Sequence[int] | None) -> tuple[Sweep, ...]:
    """Keep the requested trace order and reject an empty overlay."""
    if sweep_ids is None:
        return recording.sweeps
    if not sweep_ids:
        raise ValueError("Select at least one sweep")
    return tuple(select(recording, key) for key in sweep_ids)


def markers(run: AnalysisRun | None, sweep_id: int) -> Iterator[tuple[str, str, str, NDArray, NDArray]]:
    """Yield measured voltage points from the selected sweep's native plot schema."""
    if run is None:
        return
    events = run.get_sweep(sweep_id).spikes or ()
    features = ("threshold_mv", "peak_mv", "trough_mv")
    for plot, label, color, times, values in iter_overlays(events, features, vm_only=True):
        if times.size:
            yield plot.y, label, color, times, values
