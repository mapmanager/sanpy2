"""Diagnostics owned by the result whose measurement was attempted."""

from enum import StrEnum, auto
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    import pandas as pd

from sanpy2.schema import Model, field_info


Boundary = Literal["next_onset", "sweep_end", "measurement_window"]


class IssueCode(StrEnum):
    """Name the reason a measurement is missing or needs review.

    SanPy2 keeps every measurement it can make. When one fails or looks
    doubtful, it records an issue instead of stopping the analysis. For
    example, a spike without a clear fast AHP still has a peak and a width.

    Find issues in the issues table of a run or a collection. The code is the
    same for every recording, so use it to count or filter issues. Each row
    also names the affected measurement and explains what happened. An error
    means the measurement could not be made. A warning marks something to
    review, and the value may still be present.
    """

    MISSING_RISING_CROSSING = auto()
    MISSING_FALLING_CROSSING = auto()
    MISSING_DEPENDENCY = auto()
    EMPTY_MEASUREMENT_WINDOW = auto()
    WINDOW_OUTSIDE_COVERAGE = auto()
    WINDOW_EDGE = auto()
    COMMAND_TRANSITION = auto()
    MISSING_FAST_AHP = auto()
    UNCONFIRMED_FAST_AHP = auto()
    MISSING_DOWNSTROKE = auto()
    TRUNCATED_VOLTAGE_RESPONSE = auto()
    DETECTION_FAILED = auto()
    MISSING_BASELINE = auto()
    MISSING_COMMAND = auto()
    ZERO_CURRENT_STEP = auto()
    NONZERO_HOLDING_CURRENT = auto()
    INSUFFICIENT_SAMPLES = auto()
    FIT_FAILED = auto()
    MINIMUM_IN_STEADY_WINDOW = auto()
    ZERO_DENOMINATOR = auto()
    AMBIGUOUS_EPOCH = auto()
    INSUFFICIENT_SPIKES = auto()
    NO_EVOKED_SPIKES = auto()
    ZERO_CURRENT_FIRING = auto()
    INSUFFICIENT_FIT_LEVELS = auto()
    NONMONOTONIC_FI = auto()
    ZERO_FIT_SLOPE = auto()
    INCONSISTENT_STIMULUS_DURATION = auto()
    FILTER_FAILED = auto()
    UNSUPPORTED_WAVEFORM = auto()


class AnalysisIssue(Model):
    """Explain why one measurement is missing or needs review.

    The code names the general reason, as defined by IssueCode. The feature
    names the affected measurement, and the description explains what happened
    this time. For example, a missing fast AHP prevents its half-width.
    The description names a field, such as fast_ahp_window_ms, without its value, so
    that the same issue reads the same in every AnalysisRun. Find the value in
    run.settings.

    An error means the measurement could not be made. A warning marks
    something to review, and the value may still be present. Measurements that
    do not depend on it are kept.
    In the issues table, IssueRow adds the sweep, epoch and spike.
    """

    code: IssueCode = field_info("Stable machine-readable reason.", "Issue")
    feature: str = field_info("Affected result field.", "Issue")
    description: str = field_info("Measurement-specific diagnostic.", "Issue")
    feature_group: str | None = field_info("Related measurement family.", "Issue", default=None)
    boundary: Boundary | None = field_info("Limit of the measurement search.", "Issue", default=None)
    dependency: str | None = field_info("Unavailable prerequisite field.", "Issue", default=None)
    severity: Literal["warning", "error"] = field_info("Diagnostic severity.", "Issue", default="error")


# General definitions live here. Each occurrence retains its specific context.
_DEFINITIONS = {
    IssueCode.INSUFFICIENT_SPIKES: (
        "Too few spikes", "The stimulus contains fewer spikes than a timing statistic requires.",
        "Keep the count, rate and available intervals."),
    IssueCode.NO_EVOKED_SPIKES: (
        "No observed positive-step firing", "No measured positive increment produced a spike.",
        "Observed rheobase and its default fit range are unavailable."),
    IssueCode.ZERO_CURRENT_FIRING: (
        "Firing without a current increment", "Spikes occurred during a zero step.",
        "Retain the rate and review the positive-current rheobase."),
    IssueCode.INSUFFICIENT_FIT_LEVELS: (
        "Too few distinct currents", "The selected FI range has fewer levels than requested.",
        "The regression is unavailable. Keep the measured points."),
    IssueCode.NONMONOTONIC_FI: (
        "Decreasing mean rate", "A higher current level has a lower mean firing rate.",
        "Retain the measurements and review the regression range."),
    IssueCode.ZERO_FIT_SLOPE: (
        "Horizontal fitted line", "The measured FI slope is zero.",
        "No unique current-axis intercept exists."),
    IssueCode.INCONSISTENT_STIMULUS_DURATION: (
        "Different stimulus lengths", "The stim epochs differ in duration.",
        "Compare frequencies using the duration of each epoch, and review the protocol."),
    IssueCode.MISSING_RISING_CROSSING: (
        "No rising crossing", "The waveform never brackets the level on the rising side.",
        "The rising time and dependent width are unavailable."),
    IssueCode.MISSING_FALLING_CROSSING: (
        "No falling crossing", "Recovery does not reach the level before the boundary.",
        "The falling time and dependent width are unavailable."),
    IssueCode.MISSING_DEPENDENCY: (
        "Missing prerequisite", "A required measurement is unavailable.",
        "The dependent feature remains null. See the dependency field."),
    IssueCode.EMPTY_MEASUREMENT_WINDOW: (
        "Empty interval", "Boundaries leave no samples for the search.",
        "The requested measurement is unavailable."),
    IssueCode.WINDOW_OUTSIDE_COVERAGE: (
        "Incomplete window coverage", "The requested duration or offset exceeds the available interval.",
        "The affected window is skipped without shortening it."),
    IssueCode.COMMAND_TRANSITION: (
        "Command transition", "Injected current changed during the post-peak minimum search.",
        "Review the waveform and command together. Available measurements are retained."),
    IssueCode.WINDOW_EDGE: (
        "Feature at a boundary", "The search ends at a measured extremum or crossing.",
        "Review the endpoint and adjacent samples."),
    IssueCode.MISSING_FAST_AHP: (
        "No fast AHP minimum", "The search cannot locate a minimum after the peak.",
        "Fast AHP measurements requiring that minimum are unavailable."),
    IssueCode.UNCONFIRMED_FAST_AHP: (
        "Unconfirmed fast AHP minimum", "No subsequent sample rises above the candidate minimum.",
        "The candidate cannot establish a completed trough."),
    IssueCode.MISSING_DOWNSTROKE: (
        "Missing downstroke", "No qualifying repolarization follows the peak in the interval.",
        "Downstroke measurements are unavailable."),
    IssueCode.TRUNCATED_VOLTAGE_RESPONSE: (
        "Incomplete voltage response", "Trailing missing samples shortened the recorded response.",
        "The sweep remains viewable and is excluded from analysis."),
    IssueCode.DETECTION_FAILED: (
        "Spike detection failed", "The detector could not process the voltage trace.",
        "Spike count is unknown. Independent measurements may remain available."),
    IssueCode.MISSING_BASELINE: (
        "Missing baseline", "The required adjacent or boundary baseline is absent.",
        "Measurements requiring that baseline are unavailable."),
    IssueCode.MISSING_COMMAND: (
        "Missing current information", "The current of the baseline or measured epoch is unavailable.",
        "The current increment and resistance cannot be calculated."),
    IssueCode.ZERO_CURRENT_STEP: (
        "Zero current increment", "The command remains at the holding level.",
        "Resistance and charging tau are unavailable. Voltage statistics remain available."),
    IssueCode.NONZERO_HOLDING_CURRENT: (
        "Nonzero holding current", "The baseline includes injected current.",
        "Baseline voltage is retained without a resting voltage."),
    IssueCode.INSUFFICIENT_SAMPLES: (
        "Insufficient samples", "The interval contains too few observations.",
        "The affected statistic or fit is unavailable."),
    IssueCode.FIT_FAILED: (
        "Numerical fit failed", "The solver failed or returned nonfinite coefficients.",
        "Fit measurements are unavailable. Independent statistics are retained."),
    IssueCode.MINIMUM_IN_STEADY_WINDOW: (
        "Minimum within steady window", "The lowest voltage lies in the final averaging interval.",
        "Sag remains available for review."),
    IssueCode.ZERO_DENOMINATOR: (
        "Undefined ratio", "The denominator is zero.",
        "The ratio is unavailable. Its components are retained."),
    IssueCode.AMBIGUOUS_EPOCH: (
        "Ambiguous epoch selection", "Several epochs match the requested role and timing.",
        "Choose one epoch with pulse_start_s."),
    IssueCode.FILTER_FAILED: (
        "Filtering failed", "The requested filter cannot process this trace.",
        "Measurements requiring the filtered signal are unavailable."),
    IssueCode.UNSUPPORTED_WAVEFORM: (
        "Unsupported command shape", "The selected waveform is incompatible with the requested measurement.",
        "The affected measurement is skipped."),
}


def issue_table() -> "pd.DataFrame":
    """Return the reference for all native diagnostic codes in enum order.

    Returns:
        A fresh table of definitions, typical causes and consequences.
        Individual occurrences are in session.run.to_tables().issues.
    """
    import pandas as pd

    return pd.DataFrame([(code.value, *_DEFINITIONS[code]) for code in IssueCode],
                        columns=["code", "definition", "typical_cause", "consequence"])
