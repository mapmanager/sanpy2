"""Measure QC windows of the raw voltage, without grading sweeps."""

from typing import Literal

import numpy as np

from sanpy2.epochs import EpochRole
from sanpy2.native_analysis.issues import AnalysisIssue, IssueCode
from sanpy2.native_analysis.models import FeaturePlot, _feature
from sanpy2.native_analysis.settings import QcSettings
from sanpy2.native_analysis.windows import window_slice
from sanpy2.recording import Sweep
from sanpy2.schema import Model, field_info as info


def _line(side: str, start: str, end: str) -> FeaturePlot:
    """Reference the measured endpoints of a raw voltage overlay."""
    return FeaturePlot(signal="vm", geometry="segment", x=f"{side}_start_s", x2=f"{side}_stop_s",
                       y=f"{side}_{start}_mv", y2=f"{side}_{end}_mv")


class QcResult(Model):
    """Describe the raw voltage in the pre and post windows of one sweep.

    The pre and post windows use sweep-relative seconds with exclusive
    stops. Each can succeed independently. Paired changes use post minus
    pre. Window coordinates and fitted endpoints support visual inspection
    without rerunning QC. These measurements do not classify the sweep.
    """

    window_source: Literal["baseline", "sweep_edges"] = info("Window selection rule.", "QC")
    pre_epoch_id: int | None = info("Local pre baseline ID, absent for sweep edges.", "QC", default=None)
    pre_start_s: float | None = info("Inclusive pre window start.", "QC", "s", default=None)
    pre_stop_s: float | None = info("Exclusive pre window stop.", "QC", "s", default=None)
    pre_count: int = info("Number of pre voltage samples.", "QC", "samples", default=0, ge=0)
    pre_mean_mv: float | None = _feature("Mean raw pre voltage.", "qc", "mV", "Mean",
                                         _line("pre", "mean", "mean"), default=None)
    pre_rms_mv: float | None = info("RMS around the pre mean.", "QC", "mV", "RMS", default=None)
    pre_peak_to_peak_mv: float | None = info("Maximum minus minimum pre voltage.", "QC", "mV",
                                             "Peak to peak", default=None)
    pre_slope_mv_per_s: float | None = _feature("Least-squares pre slope.", "qc", "mV/s", "Slope",
                                                _line("pre", "fit_start", "fit_stop"), default=None)
    pre_fit_start_mv: float | None = info("Fitted voltage at pre start.", "QC", "mV", default=None)
    pre_fit_stop_mv: float | None = info("Fitted voltage at pre stop.", "QC", "mV", default=None)
    post_epoch_id: int | None = info("Local post baseline ID, absent for sweep edges.", "QC", default=None)
    post_start_s: float | None = info("Inclusive post window start.", "QC", "s", default=None)
    post_stop_s: float | None = info("Exclusive post window stop.", "QC", "s", default=None)
    post_count: int = info("Number of post voltage samples.", "QC", "samples", default=0, ge=0)
    post_mean_mv: float | None = _feature("Mean raw post voltage.", "qc", "mV", "Mean",
                                         _line("post", "mean", "mean"), default=None)
    post_rms_mv: float | None = info("RMS around the post mean.", "QC", "mV", "RMS", default=None)
    post_peak_to_peak_mv: float | None = info("Maximum minus minimum post voltage.", "QC", "mV",
                                             "Peak to peak", default=None)
    post_slope_mv_per_s: float | None = _feature("Least-squares post slope.", "qc", "mV/s", "Slope",
                                                _line("post", "fit_start", "fit_stop"), default=None)
    post_fit_start_mv: float | None = info("Fitted voltage at post start.", "QC", "mV", default=None)
    post_fit_stop_mv: float | None = info("Fitted voltage at post stop.", "QC", "mV", default=None)
    delta_vm_mv: float | None = info("Post mean minus pre mean.", "QC", "mV", "Mean change", default=None, title="Post − pre mean")
    delta_rms_mv: float | None = info("Post RMS minus pre RMS.", "QC", "mV", "RMS change", default=None, title="Post − pre RMS")
    issues: tuple[AnalysisIssue, ...] = ()


def _measure_window(sweep: Sweep, side: str, start: float, stop: float) -> dict[str, float]:
    """Measure a covered window on actual sample times, centering for stability."""
    trace = sweep.voltage
    region = window_slice(trace.time_s, start, stop)
    t, v = trace.time_s[region], trace.values[region]
    values = {f"{side}_start_s": start, f"{side}_stop_s": stop, f"{side}_count": len(v)}
    if len(v) < 2:
        return values
    mean = v.mean()
    values.update({f"{side}_mean_mv": mean, f"{side}_rms_mv": v.std(),
                   f"{side}_peak_to_peak_mv": np.ptp(v)})
    center = t.mean()
    x = t - center
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        slope = np.dot(x, v - mean) / np.dot(x, x)
        left, right = mean + slope * (np.array([start, stop]) - center)
    if np.isfinite([slope, left, right]).all():
        values.update({f"{side}_slope_mv_per_s": slope, f"{side}_fit_start_mv": left,
                       f"{side}_fit_stop_mv": right})
    return values


def measure_qc(sweep: Sweep, settings: QcSettings) -> QcResult:
    """Measure pre and post voltage windows without clipping or filtering.

    Args:
        sweep: Eligible source sweep with ordered, gap-filled epochs.
        settings: Requested window lengths and offsets.

    Returns:
        Raw voltage statistics, window coordinates and local failure reasons.
    """
    edges = len(sweep.epochs.epochs) == 1 or not sweep.epochs.by_role(EpochRole.BASELINE)
    values = {}
    issues = []

    def report(code: IssueCode, feature: str, message: str, dependency: str | None = None) -> None:
        """Keep diagnostic ownership local to this sweep's QC result."""
        issues.append(AnalysisIssue(code=code, feature=feature, feature_group="qc",
                                    description=message, dependency=dependency))

    for side, epoch in (("pre", sweep.epochs.epochs[0]), ("post", sweep.epochs.epochs[-1])):
        width = getattr(settings, f"{side}_window_ms") / 1000
        gap = getattr(settings, f"{side}_offset_ms") / 1000
        if edges:
            lo, hi = sweep.voltage.time_s[0], sweep.voltage.stop_s
        elif epoch.role == EpochRole.BASELINE:
            lo, hi = epoch.start_s, epoch.stop_s
            values[f"{side}_epoch_id"] = epoch.epoch_id
        else:
            report(IssueCode.MISSING_BASELINE, side, f"No {side} baseline at the sweep boundary.")
            continue
        stop = lo + gap + width if edges and side == "pre" else hi - gap
        start = stop - width
        if start < lo - 1e-12 or stop > hi + 1e-12:
            report(IssueCode.WINDOW_OUTSIDE_COVERAGE, side, f"Requested {side} window exceeds available interval.")
            continue
        values.update(_measure_window(sweep, side, max(start, lo), min(stop, hi)))
        if values[f"{side}_count"] < 2:
            report(IssueCode.INSUFFICIENT_SAMPLES, side, f"Need two samples in the {side} window.")
        elif f"{side}_slope_mv_per_s" not in values:
            report(IssueCode.FIT_FAILED, f"{side}_slope_mv_per_s", "Linear fit is nonfinite.")

    for metric, feature in (("mean", "delta_vm_mv"), ("rms", "delta_rms_mv")):
        pre, post = f"pre_{metric}_mv", f"post_{metric}_mv"
        if pre in values and post in values:
            values[feature] = values[post] - values[pre]
        else:
            for key in (pre, post):
                if key not in values:
                    report(IssueCode.MISSING_DEPENDENCY, feature, f"Missing {key}.", key)
    return QcResult(window_source="sweep_edges" if edges else "baseline", issues=issues, **values)
