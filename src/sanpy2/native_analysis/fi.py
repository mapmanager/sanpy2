"""Stimulus timing, observed rheobase and equal-current-level FI regression."""

from collections import defaultdict
from collections.abc import Iterable

import numpy as np

from sanpy2.epochs import Epoch
from sanpy2.native_analysis.issues import AnalysisIssue, IssueCode
from sanpy2.native_analysis.models import SpikeResult
from sanpy2.native_analysis.settings import FiSettings
from sanpy2.schema import Model, field_info as info


class FiStepResult(Model):
    """Measure firing in one sweep's selected stimulus epoch.

    Count thresholds from the inclusive start to the exclusive stop.
    Only intervals with both thresholds inside the stimulus contribute
    to instantaneous rates. One spike gives latency, two give an interval
    and three allow frequency ratios. Silent steps retain a zero rate.
    The recording's FiResult summarizes these steps across currents.
    """

    epoch_id: int = info("Epoch ID on this sweep.", "FI")
    start_s: float = info("Inclusive start of the stim epoch.", "FI", "s")
    stop_s: float = info("Exclusive end of the stim epoch.", "FI", "s")
    duration_s: float = info("Duration of the stim epoch.", "FI", "s", gt=0)
    holding_current_pa: float | None = info("Adjacent baseline current.", "FI", "pA")
    delta_current_pa: float | None = info("Stimulus minus holding current.", "FI", "pA", title="Current step")
    spike_count: int = info("Thresholds in the stim epoch.", "FI", ge=0)
    frequency_hz: float = info("Spike count divided by stimulus duration.", "FI", "Hz")
    first_spike_latency_s: float | None = info("First threshold minus the start of the stim epoch.", "FI", "s", default=None)
    first_isi_s: float | None = info("First complete stimulus interval.", "FI", "s", default=None)
    second_isi_s: float | None = info("Second complete stimulus interval.", "FI", "s", default=None)
    last_isi_s: float | None = info("Last complete stimulus interval.", "FI", "s", default=None)
    mean_isi_s: float | None = info("Arithmetic mean of complete intervals.", "FI", "s", default=None)
    first_frequency_hz: float | None = info("Reciprocal of first ISI.", "FI", "Hz", default=None)
    second_frequency_hz: float | None = info("Reciprocal of second ISI.", "FI", "Hz", default=None)
    last_frequency_hz: float | None = info("Reciprocal of last ISI.", "FI", "Hz", default=None)
    mean_instantaneous_frequency_hz: float | None = info("Mean of reciprocal ISIs.", "FI", "Hz", default=None)
    max_instantaneous_frequency_hz: float | None = info("Largest reciprocal ISI.", "FI", "Hz", default=None)
    first_second_frequency_ratio: float | None = info("First divided by second frequency.", "FI", "ratio", default=None, title="First / second frequency")
    first_last_frequency_ratio: float | None = info("First divided by last frequency.", "FI", "ratio", default=None, title="First / last frequency")
    included_in_fi_fit: bool = info("Contributed to a fitted current-level mean.", "FI", default=False)
    issues: tuple[AnalysisIssue, ...] = ()


class FiResult(Model):
    """Summarize a recording's firing rates and fitted FI relationship.

    Observed rheobase and monotonicity use the full set of eligible steps.
    Regression uses only selected current levels, averaging repeated rates
    at each level. A decrease in mean rate produces a warning and does not
    prevent fitting. If the fit fails, independent summaries remain available.
    """

    observed_rheobase_pa: float | None = info("Lowest positive increment with spikes.", "FI", "pA", default=None, title="Rheobase")
    rheobase_sweep_id: int | None = info("First firing sweep at observed rheobase.", "FI", default=None)
    max_frequency_hz: float | None = info("Maximum individual step rate.", "FI", "Hz", default=None, title="Maximum frequency")
    fi_monotonic: bool | None = info("Nondecreasing mean rates across all tested levels.", "FI", default=None)
    fi_decrease_count: int | None = info("Adjacent current levels with decreasing rate.", "FI", default=None)
    fi_max_decrease_hz: float | None = info("Largest adjacent decrease magnitude.", "FI", "Hz", default=None)
    fi_fit_point_count: int = info("Distinct levels selected for fitting.", "FI", default=0)
    fi_fit_current_min_pa: float | None = info("Lowest selected level.", "FI", "pA", default=None)
    fi_fit_current_max_pa: float | None = info("Highest selected level.", "FI", "pA", default=None)
    fi_slope_hz_per_pa: float | None = info("OLS slope of current-level mean rates.", "FI", "Hz/pA", default=None)
    fi_intercept_hz: float | None = info("Fitted rate at zero current increment.", "FI", "Hz", default=None)
    fi_r_squared: float | None = info("Fraction of variance explained, null for constant rates.", "FI", default=None, title="FI R²")
    fi_x_intercept_pa: float | None = info("Extrapolated current at zero fitted rate.", "FI", "pA", default=None)
    issues: tuple[AnalysisIssue, ...] = ()


def fi_issue(code: IssueCode, feature: str, text: str, *, warning: bool = False) -> AnalysisIssue:
    """Tag diagnostics for replacement when FI is rerun."""
    return AnalysisIssue(code=code, feature=feature, description=text, feature_group="fi",
                         severity="warning" if warning else "error")


def measure_step(pulse: Epoch, holding: float | None, spikes: list[SpikeResult]) -> FiStepResult:
    """Summarize one selected step without counting a cross-boundary interval.

    Args:
        pulse: Selected square stimulus.
        holding: Current immediately before the step in pA, when known.
        spikes: Ordered native spikes belonging to this epoch only.

    Returns:
        Step measurements with one timing diagnostic for short trains.
    """
    duration = pulse.stop_s - pulse.start_s
    count = len(spikes)
    issues = []
    delta = None
    if holding is None or pulse.command_level_pa is None:
        issues.append(fi_issue(IssueCode.MISSING_COMMAND, "delta_current_pa", "No current increment for FI."))
    else:
        delta = pulse.command_level_pa - holding
        if delta == 0 and count:
            issues.append(fi_issue(IssueCode.ZERO_CURRENT_FIRING, "frequency_hz",
                                   "Spikes occurred during a zero-current step.", warning=True))
    if count < 3:
        issues.append(fi_issue(IssueCode.INSUFFICIENT_SPIKES, "spike_timing",
                               "Too few spikes. Latency needs one, ISIs two, adaptation three.", warning=True))
    values = {}
    if count:
        values["first_spike_latency_s"] = spikes[0].threshold_s - pulse.start_s
    if count >= 2:
        # The first spike may have a sweep ISI starting outside this stimulus.
        intervals = [s.isi_s for s in spikes[1:]]
        rates = [s.instantaneous_frequency_hz for s in spikes[1:]]
        values.update(first_isi_s=intervals[0], last_isi_s=intervals[-1], mean_isi_s=np.mean(intervals),
                      first_frequency_hz=rates[0], last_frequency_hz=rates[-1],
                      mean_instantaneous_frequency_hz=np.mean(rates), max_instantaneous_frequency_hz=max(rates))
        if count >= 3:
            values.update(second_isi_s=intervals[1], second_frequency_hz=rates[1],
                          first_second_frequency_ratio=rates[0] / rates[1],
                          first_last_frequency_ratio=rates[0] / rates[-1])
    return FiStepResult(epoch_id=pulse.epoch_id, start_s=pulse.start_s, stop_s=pulse.stop_s,
                        duration_s=duration, holding_current_pa=holding, delta_current_pa=delta,
                        spike_count=count, frequency_hz=count / duration, issues=issues, **values)


def mean_rates(steps: Iterable[FiStepResult]) -> dict[float, float]:
    """Return one arithmetic mean rate per known current in increasing order."""
    groups = defaultdict(list)
    for step in steps:
        if step.delta_current_pa is not None:
            groups[step.delta_current_pa].append(step.frequency_hz)
    return {x: float(np.mean(groups[x])) for x in sorted(groups)}


def summarize_fi(steps: dict[int, FiStepResult], settings: FiSettings) -> FiResult:
    """Check all current levels, then fit only the requested level means.

    Args:
        steps: Measured responses by sweep ID in acquisition order.
        settings: Inclusive fit bounds and minimum distinct current count.

    Returns:
        Recording summary. Missing fits preserve individual observations.
    """
    rates = mean_rates(steps.values())
    firing = [(s.delta_current_pa, sid) for sid, s in steps.items()
              if s.delta_current_pa is not None and s.delta_current_pa > 0 and s.spike_count]
    threshold, sweep_id = min(firing, key=lambda item: item[0], default=(None, None))
    values = dict(observed_rheobase_pa=threshold, rheobase_sweep_id=sweep_id,
                  max_frequency_hz=max((s.frequency_hz for s in steps.values()), default=None))
    issues = []
    if threshold is None:
        issues.append(fi_issue(IssueCode.NO_EVOKED_SPIKES, "observed_rheobase_pa",
                               "No positive step with detected spikes."))
    if steps and np.ptp([s.duration_s for s in steps.values()]) > 1e-9:
        issues.append(fi_issue(IssueCode.INCONSISTENT_STIMULUS_DURATION, "frequency_hz",
                               "The stim epochs differ in duration. Each frequency uses its own duration.", warning=True))
    if len(rates) >= 2:
        drops = -np.diff(list(rates.values()))
        decreases = drops[drops > 1e-12]
        values.update(fi_monotonic=not decreases.size, fi_decrease_count=decreases.size,
                      fi_max_decrease_hz=decreases.max(initial=0.))
        if decreases.size:
            issues.append(fi_issue(IssueCode.NONMONOTONIC_FI, "fi_monotonic",
                                   "Mean firing rate decreases with current. Review the fit range.", warning=True))

    bounds = settings.current_range_pa
    if bounds is None and threshold is not None:
        bounds = (threshold, max(rates))
    selected = [x for x in rates if bounds and bounds[0] <= x <= bounds[1]]
    values["fi_fit_point_count"] = len(selected)
    if selected:
        values.update(fi_fit_current_min_pa=selected[0], fi_fit_current_max_pa=selected[-1])
    if len(selected) < settings.min_fit_levels:
        issues.append(fi_issue(IssueCode.INSUFFICIENT_FIT_LEVELS, "fi_slope_hz_per_pa",
                               "Fewer current levels than min_fit_levels."))
    else:
        y = [rates[x] for x in selected]
        try:
            from scipy.stats import linregress

            fit = linregress(selected, y)
            if not np.isfinite([fit.slope, fit.intercept]).all():
                raise ValueError("Nonfinite FI coefficients")
        except (ValueError, FloatingPointError) as exc:
            issues.append(fi_issue(IssueCode.FIT_FAILED, "fi_slope_hz_per_pa", str(exc)))
            return FiResult(**values, issues=issues)
        values.update(fi_slope_hz_per_pa=fit.slope, fi_intercept_hz=fit.intercept)
        if np.ptp(y):
            values["fi_r_squared"] = fit.rvalue ** 2
        else:
            issues.append(fi_issue(IssueCode.ZERO_DENOMINATOR, "fi_r_squared", "All selected rates are equal."))
        if fit.slope == 0:
            issues.append(fi_issue(IssueCode.ZERO_FIT_SLOPE, "fi_x_intercept_pa",
                                   "A horizontal fit has no unique current-axis intercept."))
        else:
            values["fi_x_intercept_pa"] = -fit.intercept / fit.slope
    return FiResult(**values, issues=issues)
