"""Resolve result schema coordinates once for both rendering backends."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

from sanpy2.native_analysis.filtering import filter_voltage
from sanpy2.native_analysis.issues import IssueCode
from sanpy2.native_analysis.models import FeaturePlot, SpikeResult
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.recording import Recording, Trace


class Series(NamedTuple):
    """Describe one rendered trace with backend-independent coordinates."""

    label: str
    x: NDArray
    y: NDArray
    color: str
    mode: str = "lines"
    row: int = 1


Events = tuple[SpikeResult, ...]
SweepEvents = Mapping[int, Events]
Window = tuple[float, float] | None
STACK = ("threshold_mv", "peak_mv")
DETAIL = (*STACK, "upstroke_dvdt", "downstroke_dvdt", "hw50_s", "fast_ahp_mv", "fast_ahp_hw50_s")
_COLORS = {"trough_mv": "#1464ab", "trough_amplitude_mv": "#23748b",
           "fast_ahp_hw50_falling_s": "#7354af", "fast_ahp_hw50_rising_s": "#36822b",
           "threshold_mv": "#e68011", "peak_mv": "#c52c48", "upstroke_dvdt": "#00886f",
           "downstroke_dvdt": "#8452ac", "hw50_s": "#222831", "hw10_s": "#b6550b",
           "fast_ahp_mv": "#b41270", "fast_ahp_hw50_s": "#008b94", "fast_ahp_amplitude_mv": "#ad6537",
           "hw20_s": "#196897", "hw80_s": "#ab387a", "hw90_s": "#487927"}


def _schema() -> dict[str, tuple[str, list[FeaturePlot]]]:
    fields = SpikeResult.model_json_schema()["properties"]
    result = {}
    for name, field in fields.items():
        if "plots" not in field:
            continue
        plots = [FeaturePlot(**item) for item in field["plots"]]
        for plot in plots:
            keys = [plot.x, plot.y]
            if plot.geometry == "segment":
                keys.extend([plot.x2, plot.y2])
            if any(key not in fields for key in keys):
                raise ValueError(f"Unknown plot coordinate for {name}")
        result[name] = (field["gui_axis_label"], plots)
    return result


_PLOTS = _schema()


def _window(trace: Trace, limits: Window) -> slice:
    if limits is None:
        return slice(None)
    start, stop = limits
    if not np.isfinite(limits).all() or start >= stop:
        raise ValueError("time_range_s requires finite increasing times")
    return slice(trace.time_s.searchsorted(start), trace.time_s.searchsorted(stop, side="right"))


def iter_overlays(
    events: Events, features: Sequence[str], limits: Window = None, *, vm_only: bool = False,
) -> Iterator[tuple[FeaturePlot, str, str, NDArray[np.float64], NDArray[np.float64]]]:
    """Read native spike coordinates for a renderer without repeating detection.

    Args:
        events: Measured spikes from one sweep.
        features: Spike field names in display order.
        limits: Inclusive time range in seconds. Only complete segments are included.
        vm_only: Omit derivative overlays for voltage-only views.

    Yields:
        Plot metadata, axis label, color, times and values for each overlay.
        Missing coordinates are omitted. NaNs separate successive segments.

    Raises:
        ValueError: A requested field has no plotting metadata.
    """
    lo, hi = limits or (-np.inf, np.inf)
    for name in features:
        if name not in _PLOTS:
            raise ValueError(f"No plot metadata for {name}")
        label, plots = _PLOTS[name]
        for plot in plots:
            if vm_only and plot.signal != "vm":
                continue
            xs, ys = [], []
            for event in events:
                x, y = getattr(event, plot.x), getattr(event, plot.y)
                if x is None or y is None:
                    continue
                if plot.geometry == "point":
                    if lo <= x <= hi:
                        xs.append(x)
                        ys.append(y)
                else:
                    x2, y2 = getattr(event, plot.x2), getattr(event, plot.y2)
                    if x2 is not None and y2 is not None and lo <= x <= x2 <= hi:
                        xs.extend((x, x2, np.nan))
                        ys.extend((y, y2, np.nan))
            yield plot, label, _COLORS.get(name, "#333333"), np.asarray(xs), np.asarray(ys)


def _stack(recording: Recording, events: SweepEvents, params: DetectionParameters,
           offset_mv: float, limits: Window) -> Iterator[tuple[int, float, NDArray, NDArray, Events]]:
    """Slice after filtering so display boundaries never affect measurement."""
    for index, sweep in enumerate(recording.sweeps):
        trace = sweep.voltage
        window = _window(trace, limits)
        t = trace.time_s[window]
        if t.size:
            yield (sweep.sweep_id, index * offset_mv, t,
                   filter_voltage(trace, params)[window], events[sweep.sweep_id])


def _plot_run[Figure](recording: Recording, run: AnalysisRun, sweep_id: int | None,
                      time_range_s: Window, features: Sequence[str] | None, offset_mv: float,
                      plot_detection: Callable[..., Figure], plot_sweeps: Callable[..., Figure]) -> Figure:
    """Reject mismatched sources and avoid displaying failed sweeps as silent."""
    run.check_recording(recording)
    if run.settings.detection is None:
        raise ValueError("Spike detection has not been run")
    selected = run.sweeps if sweep_id is None else (run.get_sweep(sweep_id),)
    for result in selected:
        if result.detection_status == "failed":
            error = next(i for i in result.issues if i.code == IssueCode.DETECTION_FAILED)
            raise ValueError(f"Detection failed for sweep {result.sweep_id}: {error.description}")
    params = run.settings.detection
    if sweep_id is None:
        return plot_sweeps(recording, {s.sweep_id: s.spikes for s in run.sweeps}, params,
                           offset_mv=offset_mv, time_range_s=time_range_s,
                           features=STACK if features is None else features)
    trace = next(s.voltage for s in recording.sweeps if s.sweep_id == sweep_id)
    return plot_detection(trace, run.get_sweep(sweep_id).spikes, params, time_range_s=time_range_s,
                          features=DETAIL if features is None else features)
