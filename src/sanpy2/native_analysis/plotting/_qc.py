"""Resolve QC windows and overlay metadata for both plotting backends."""

from typing import Literal, NamedTuple

from numpy.typing import NDArray

from sanpy2.native_analysis.windows import window_slice
from sanpy2.native_analysis.qc import QcResult
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.recording import Recording, Sweep, Trace

View = Literal["full", "pre", "post"]
COLORS = {"pre": "#00796b", "post": "#b04b16"}


class WindowPlot(NamedTuple):
    """Describe one measured interval and its voltage segments."""

    side: str
    bounds: tuple[float, float]
    segments: dict[str, tuple[float, float]]


def qc_data(recording: Recording, run: AnalysisRun, sweep_id: int, view: View) -> tuple[Sweep, list[WindowPlot]]:
    """Resolve available windows and saved line endpoints without refitting.

    Args:
        recording: Original waveform source.
        run: Snapshot carrying QC measurements.
        sweep_id: Source sweep identifier.
        view: Entire sweep or a single measured interval.

    Returns:
        Source sweep and visible overlays in time order.

    Raises:
        KeyError: Unknown sweep ID.
        ValueError: Mismatched recording or unavailable window.
    """
    run.check_recording(recording)
    qc = run.get_sweep(sweep_id).qc
    if qc is None:
        raise ValueError("No QC result for this sweep")
    windows = []
    for side in ("pre", "post"):
        start, stop = getattr(qc, f"{side}_start_s"), getattr(qc, f"{side}_stop_s")
        if view not in ("full", side) or start is None or stop is None:
            continue
        segments = {}
        for key, field in QcResult.model_fields.items():
            if key.startswith(side + "_") and getattr(qc, key) is not None:
                for spec in field.json_schema_extra.get("plots", ()):
                    label = field.json_schema_extra["gui_axis_label"]
                    segments[label] = (getattr(qc, spec["y"]), getattr(qc, spec["y2"]))
        windows.append(WindowPlot(side, (start, stop), segments))
    if view != "full" and not windows:
        raise ValueError(f"No {view} window available")
    return next(s for s in recording.sweeps if s.sweep_id == sweep_id), windows


def visible_samples(trace: Trace, view: View, windows: list[WindowPlot]) -> tuple[NDArray, NDArray]:
    """Slice the displayed samples so both time and voltage autoscale on zoom."""
    region = slice(None) if view == "full" else window_slice(trace.time_s, *windows[0].bounds)
    return trace.time_s[region], trace.values[region]
