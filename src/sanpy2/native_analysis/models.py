"""Native measurements and their backend-independent plotting coordinates."""

from typing import Any, Literal, Self

from pydantic import model_validator

from sanpy2.native_analysis.issues import AnalysisIssue
from sanpy2.native_analysis.schema import feature_info as info
from sanpy2.schema import Model, field_info

WIDTHS = (10, 20, 50, 80, 90)


class FeaturePlot(Model):
    """Describe a point or segment overlay using result field names.

    Plotters resolve x and y on the same measurement and draw on the
    specified signal. A segment requires both second coordinates. For
    example, HW50 connects two crossing times at the same voltage.
    The stored coordinates let viewers draw the feature without measuring
    the waveform again.
    """

    signal: Literal["vm", "dvdt"]
    geometry: Literal["point", "segment"]
    x: str
    y: str
    x2: str | None = None
    y2: str | None = None

    @model_validator(mode="after")
    def _validate_geometry(self) -> Self:
        """Require a complete second endpoint only for segments."""
        if self.geometry == "segment":
            if self.x2 is None or self.y2 is None:
                raise ValueError("Segments require x2 and y2")
        elif self.x2 is not None or self.y2 is not None:
            raise ValueError("Points cannot have a second endpoint")
        return self


def _feature(description: str, group: str, units: str, label: str, *plots: Model, **kwargs: Any) -> Any:
    """Attach backend-independent overlay coordinates to a scientific field."""
    field = info(description, group, units, label, **kwargs)
    field.json_schema_extra["plots"] = [p.model_dump(exclude_none=True) for p in plots]
    return field


def _point(signal: Literal["vm", "dvdt"], name: str) -> FeaturePlot:
    return FeaturePlot(signal=signal, geometry="point", x=f"{name}_s",
                       y=f"{name}_{'mv' if signal == 'vm' else 'dvdt'}")


def _crossing_point(name: str, side: str) -> Any:
    """Expose a crossing even when its companion is unavailable."""
    ahp = name == "fast_ahp_hw50"
    label = "Fast AHP HW50" if ahp else name.upper()
    point = FeaturePlot(signal="vm", geometry="point", x=f"{name}_{side}_s", y=f"{name}_mv")
    return _feature(f"Interpolated {label} {side} crossing.", "fast_ahp" if ahp else "widths",
                    "s", f"{label} {side}", point, default=None)


def _width(percent: int) -> Any:
    name = f"hw{percent}"
    segment = FeaturePlot(signal="vm", geometry="segment", x=f"{name}_rising_s", y=f"{name}_mv",
                          x2=f"{name}_falling_s", y2=f"{name}_mv")
    return _feature(f"Width at {percent}% of threshold-to-peak height.", "widths", "s", name.upper(),
                    segment, default=None)


class SpikeResult(Model):
    """Describe one accepted event on the spike analysis waveform.

    Times are sweep-relative seconds and sample indices refer to the
    original sweep grid. Intervals use consecutive thresholds across epoch
    boundaries. The first event in each sweep has no preceding interval.

    The general trough is the lowest post-peak voltage within the search
    interval. Unlike the fast AHP it may lie above threshold or lack recovery.

    A missing crossing can leave a width null while preserving the other
    crossing and the event. Inspect issues for measurement failures and
    field metadata for overlay coordinates. RecordedSpike adds the epoch when the
    event joins an AnalysisRun.
    """

    spike_id: int = field_info("Zero-based event index.", "Identity")
    isi_s: float | None = field_info("Threshold interval from previous spike in this sweep, including across epochs.",
                                     "Timing", "s", default=None, gt=0)
    instantaneous_frequency_hz: float | None = field_info(
        "Reciprocal of isi_s at the later threshold. Missing on the first sweep spike.", "Timing", "Hz",
        default=None, gt=0)
    threshold_sample: int = info("Start of the above-threshold interval containing maximum upstroke.", "onset", "samples")
    threshold_s: float = info("Time of threshold.", "onset", "s", title="Onset time")
    threshold_mv: float = _feature("Voltage at threshold.", "onset", "mV", "Onset",
                                   _point("vm", "threshold"), _point("dvdt", "threshold"), title="Onset voltage")
    threshold_dvdt: float = info("Derivative at the threshold sample.", "onset", "mV/ms", title="Onset dV/dt")
    peak_sample: int = info("Sample of the voltage maximum.", "peak", "samples")
    peak_s: float = info("Time of peak.", "peak", "s", title="Peak time")
    peak_mv: float = _feature("Voltage at peak.", "peak", "mV", "Peak", _point("vm", "peak"), title="Peak voltage")
    height_mv: float = info("Peak minus threshold voltage.", "peak", "mV")
    upstroke_sample: int = info("Maximum rising derivative sample.", "upstroke", "samples")
    upstroke_s: float = info("Time of maximum upstroke.", "upstroke", "s", title="Upstroke time")
    upstroke_mv: float = info("Voltage at maximum upstroke.", "upstroke", "mV", title="Upstroke voltage")
    upstroke_dvdt: float = _feature("Maximum derivative before peak.", "upstroke", "mV/ms", "Upstroke",
                                   _point("vm", "upstroke"), _point("dvdt", "upstroke"))
    downstroke_sample: int | None = info("Minimum falling derivative sample.", "downstroke", "samples", default=None)
    downstroke_s: float | None = info("Time of maximum downstroke.", "downstroke", "s", default=None, title="Downstroke time")
    downstroke_mv: float | None = info("Voltage at maximum downstroke.", "downstroke", "mV", default=None, title="Downstroke voltage")
    downstroke_dvdt: float | None = _feature("Most negative derivative through return to threshold voltage.",
                                            "downstroke", "mV/ms", "Downstroke", _point("vm", "downstroke"),
                                            _point("dvdt", "downstroke"), default=None)
    upstroke_downstroke_ratio: float | None = info(
        "Maximum upstroke divided by the magnitude of the maximum downstroke.",
        "upstroke", None, "Upstroke/downstroke ratio", default=None)
    trough_sample: int | None = info("First sample at the post-peak minimum.", "trough", "samples", default=None)
    trough_s: float | None = info("Time of the post-peak minimum.", "trough", "s", default=None, title="Trough time")
    trough_mv: float | None = _feature(
        "Lowest voltage in the post-peak search interval.", "trough", "mV", "Trough",
        _point("vm", "trough"), default=None, title="Trough voltage")
    trough_latency_s: float | None = info("Time from peak to trough.", "trough", "s", default=None)
    trough_amplitude_mv: float | None = _feature(
        "Threshold voltage minus trough voltage.", "trough", "mV", "Trough amplitude",
        FeaturePlot(signal="vm", geometry="segment", x="trough_s", y="threshold_mv",
                    x2="trough_s", y2="trough_mv"), default=None)
    hw10_s: float | None = _width(10)
    hw10_rising_s: float | None = _crossing_point("hw10", "rising")
    hw10_falling_s: float | None = _crossing_point("hw10", "falling")
    hw10_mv: float | None = info("10% crossing voltage.", "widths", "mV", default=None, title="HW10 voltage")
    hw20_s: float | None = _width(20)
    hw20_rising_s: float | None = _crossing_point("hw20", "rising")
    hw20_falling_s: float | None = _crossing_point("hw20", "falling")
    hw20_mv: float | None = info("20% crossing voltage.", "widths", "mV", default=None, title="HW20 voltage")
    hw50_s: float | None = _width(50)
    hw50_rising_s: float | None = _crossing_point("hw50", "rising")
    hw50_falling_s: float | None = _crossing_point("hw50", "falling")
    hw50_mv: float | None = info("50% crossing voltage.", "widths", "mV", default=None, title="HW50 voltage")
    hw80_s: float | None = _width(80)
    hw80_rising_s: float | None = _crossing_point("hw80", "rising")
    hw80_falling_s: float | None = _crossing_point("hw80", "falling")
    hw80_mv: float | None = info("80% crossing voltage.", "widths", "mV", default=None, title="HW80 voltage")
    hw90_s: float | None = _width(90)
    hw90_rising_s: float | None = _crossing_point("hw90", "rising")
    hw90_falling_s: float | None = _crossing_point("hw90", "falling")
    hw90_mv: float | None = info("90% crossing voltage.", "widths", "mV", default=None, title="HW90 voltage")
    fast_ahp_sample: int | None = info("First sample of the confirmed trough.", "fast_ahp", "samples", default=None)
    fast_ahp_s: float | None = info("Time of the trough.", "fast_ahp", "s", default=None, title="Fast AHP time")
    fast_ahp_mv: float | None = _feature(
        "Minimum voltage below threshold with subsequent recovery.", "fast_ahp", "mV", "Fast AHP",
        _point("vm", "fast_ahp"), default=None, title="Fast AHP voltage")
    fast_ahp_amplitude_mv: float | None = _feature(
        "Threshold voltage minus trough voltage.", "fast_ahp", "mV", "Fast AHP amplitude",
        FeaturePlot(signal="vm", geometry="segment", x="fast_ahp_s", y="threshold_mv",
                    x2="fast_ahp_s", y2="fast_ahp_mv"), default=None)
    fast_ahp_latency_s: float | None = info("Time from peak to trough.", "fast_ahp", "s", default=None)
    fast_ahp_hw50_mv: float | None = info("Midpoint of threshold and trough voltages.", "fast_ahp", "mV", default=None, title="Fast AHP HW50 voltage")
    fast_ahp_hw50_falling_s: float | None = _crossing_point("fast_ahp_hw50", "falling")
    fast_ahp_hw50_rising_s: float | None = _crossing_point("fast_ahp_hw50", "rising")
    fast_ahp_hw50_s: float | None = _feature(
        "Recovery minus descending half crossing time.", "fast_ahp", "s", "Fast AHP HW50",
        FeaturePlot(signal="vm", geometry="segment", x="fast_ahp_hw50_falling_s", y="fast_ahp_hw50_mv",
                    x2="fast_ahp_hw50_rising_s", y2="fast_ahp_hw50_mv"), default=None)
    issues: tuple[AnalysisIssue, ...] = field_info("Feature diagnostics for this event.", "Quality", default=())
