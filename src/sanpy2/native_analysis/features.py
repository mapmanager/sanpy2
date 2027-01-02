"""Measure waveform kinetics within the boundaries of accepted events."""

import numpy as np
from numpy.typing import NDArray

from sanpy2.native_analysis.issues import AnalysisIssue, Boundary, IssueCode
from sanpy2.native_analysis.models import WIDTHS, SpikeResult
from sanpy2.native_analysis.parameters import DetectionParameters

_Array = NDArray[np.float64]


def _crossing(t: _Array, mv: _Array, anchor: int, bound: int, level: float,
              *, trough: bool = False) -> float | None:
    """Interpolate the nearest crossing while walking outward from an extremum.

    Args:
        t: Sweep times in seconds.
        mv: Analysis voltage in mV.
        anchor: Peak above the level, or trough below it.
        bound: Last allowed sample, inclusive, on either side of the anchor.
        level: Target voltage in mV.
        trough: Search for voltage at or above the level instead of at or below.

    Returns:
        Crossing time in seconds, or None if no bracket exists.
    """
    step = 1 if bound > anchor else -1
    for i in range(anchor + step, bound + step, step):
        reached = mv[i] >= level if trough else mv[i] <= level
        if reached:
            j = i - step
            fraction = (level - mv[i]) / (mv[j] - mv[i])
            return float(t[i] + fraction * (t[j] - t[i]))
    return None


def _event_boundary(stop: int, size: int) -> tuple[Boundary, str]:
    """Return the event limit and its human-readable description."""
    return ("next_onset", "next threshold") if stop < size else ("sweep_end", "end of sweep")


def _window(t: _Array, peak: int, stop: int, params: DetectionParameters,
            setting: str) -> tuple[int, Boundary, str]:
    """Include the peak-relative time limit and exclude the next threshold.

    Args:
        t: Sweep times in seconds.
        peak: Peak sample, where the window starts.
        stop: Exclusive next threshold or array length.
        params: Effective settings for the sweep.
        setting: Name of the setting that holds the window length in milliseconds.

    Returns:
        Exclusive end sample, what set it, and that limit in words. The words
        name the setting without its value, so that an issue reads the same in
        every run.
    """
    limit = int(t.searchsorted(t[peak] + getattr(params, setting) / 1000, side="right"))
    if limit < stop:
        return limit, "measurement_window", f"end of {setting}"
    return stop, *_event_boundary(stop, len(t))


def _warn_transitions(t: _Array, peak: int, stop: int, params: DetectionParameters,
                      changes: _Array, issues: list[AnalysisIssue]) -> None:
    """Report the first post-peak command change in each affected search.

    Command and voltage clocks can differ. Compare the change time with
    the final included voltage sample of each minimum search.
    """
    index = changes.searchsorted(t[peak], side="right")
    if index == len(changes):
        return
    change = changes[index]
    for group in ("trough", "fast_ahp"):
        end, _, _ = _window(t, peak, stop, params, f"{group}_window_ms")
        if change <= t[end - 1]:
            issues.append(AnalysisIssue(
                code=IssueCode.COMMAND_TRANSITION, severity="warning",
                feature=f"{group}_mv", feature_group=group,
                description=f"Command changed at {change:.9g} s during the {group} search."))


def _measure_trough(t: _Array, mv: _Array, onset: int, peak: int, stop: int,
                    params: DetectionParameters,
                    issues: list[AnalysisIssue]) -> dict[str, float | int]:
    """Measure the first occurrence of the post-peak voltage minimum.

    Args:
        t: Sweep times in seconds.
        mv: Analysis voltage in mV.
        onset: Threshold sample for signed amplitude.
        peak: Peak sample, excluded from the minimum search.
        stop: Exclusive next threshold or array length.
        params: Independent trough and fast AHP search limits.
        issues: Diagnostics appended without rejecting measured values.

    Returns:
        Coordinates and signed amplitude, or an empty mapping for an empty window.
    """
    end, boundary, label = _window(t, peak, stop, params, "trough_window_ms")
    if end <= peak + 1:
        issues.append(AnalysisIssue(code=IssueCode.EMPTY_MEASUREMENT_WINDOW, feature="trough_mv",
                                    feature_group="trough", boundary=boundary,
                                    description=f"No samples after peak before the {label}."))
        return {}
    minimum = peak + 1 + int(mv[peak + 1:end].argmin())
    if minimum == end - 1:
        issues.append(AnalysisIssue(code=IssueCode.WINDOW_EDGE, severity="warning",
                                    feature="trough_mv", feature_group="trough", boundary=boundary,
                                    description=f"Trough at the final sample before the {label}."))
    return dict(trough_sample=minimum, trough_s=t[minimum], trough_mv=mv[minimum],
                trough_latency_s=t[minimum] - t[peak], trough_amplitude_mv=mv[onset] - mv[minimum])


def _measure_fast_ahp(t: _Array, mv: _Array, onset: int, peak: int, stop: int,
                      params: DetectionParameters, issues: list[AnalysisIssue]) -> dict[str, float | int | None]:
    """Find the deepest confirmed post-peak trough and its half-amplitude width.

    Args:
        t: Sweep times in seconds.
        mv: Analysis voltage in mV.
        onset: Sample defining the reference voltage.
        peak: Sample defining the origin of both windows.
        stop: Exclusive next threshold or array length.
        params: Peak-relative search and recovery limits in milliseconds.
        issues: Append diagnostics for this spike here.

    Returns:
        Available measurements, retaining partial coordinates on incomplete recovery.
    """
    end, boundary, label = _window(t, peak, stop, params, "fast_ahp_window_ms")
    samples = mv[peak + 1:end]
    minimum = peak + 1 + int(samples.argmin()) if samples.size else None
    reason = None
    if minimum is None:
        code, reason = IssueCode.EMPTY_MEASUREMENT_WINDOW, "No samples after the peak"
    elif mv[minimum] >= mv[onset]:
        code, reason = IssueCode.MISSING_FAST_AHP, "Voltage did not fall below threshold"
    elif not np.any(mv[minimum + 1:end] > mv[minimum]):
        code, reason = IssueCode.UNCONFIRMED_FAST_AHP, "Minimum reached the last sample without a subsequent rise"
    if reason:
        issues.append(AnalysisIssue(code=code, boundary=boundary, feature="fast_ahp_mv",
                                    feature_group="fast_ahp",
                                    description=f"{reason} before the {label}."))
        issues.append(AnalysisIssue(code=IssueCode.MISSING_DEPENDENCY, feature="fast_ahp_hw50_s",
                                    feature_group="fast_ahp", dependency="fast_ahp_mv",
                                    description="No confirmed fast AHP minimum."))
        return {}

    level = (mv[onset] + mv[minimum]) / 2
    fall = _crossing(t, mv, minimum, peak, level, trough=True)
    end, boundary, label = _window(t, peak, stop, params, "fast_ahp_recovery_window_ms")
    rise = _crossing(t, mv, minimum, end - 1, level, trough=True) if end > minimum + 1 else None
    if rise is None:
        issues.append(AnalysisIssue(code=IssueCode.MISSING_RISING_CROSSING, feature="fast_ahp_hw50_s",
                                    feature_group="fast_ahp", boundary=boundary,
                                    description=f"No half recovery before the {label}."))
    elif mv[end - 1] == level and rise == t[end - 1]:
        issues.append(AnalysisIssue(code=IssueCode.WINDOW_EDGE, feature="fast_ahp_hw50_s",
                                    feature_group="fast_ahp", boundary=boundary, severity="warning",
                                    description=f"Half recovery at the final sample before the {label}."))
    return dict(fast_ahp_sample=minimum, fast_ahp_s=t[minimum], fast_ahp_mv=mv[minimum],
                fast_ahp_amplitude_mv=mv[onset] - mv[minimum], fast_ahp_latency_s=t[minimum] - t[peak],
                fast_ahp_hw50_mv=level, fast_ahp_hw50_falling_s=fall, fast_ahp_hw50_rising_s=rise,
                fast_ahp_hw50_s=rise - fall if rise is not None and fall is not None else None)


def _measure(t: _Array, mv: _Array, dvdt: _Array, spike_id: int,
             onset: int, peak: int, upstroke: int, stop: int,
             params: DetectionParameters = DetectionParameters(),
             changes: _Array | None = None) -> SpikeResult:
    """Measure one accepted spike on the analysis waveform.

    Args:
        t: Sweep times in seconds.
        mv: Analysis voltage in mV.
        dvdt: Aligned derivative in mV/ms.
        spike_id: Zero-based event index.
        onset: Threshold sample.
        peak: Voltage peak sample.
        upstroke: Maximum rising derivative sample.
        stop: Exclusive next threshold or array length.
        params: Effective settings for the sweep.
        changes: Ordered command transition times in sweep-relative seconds.

    Returns:
        Spike measurements and any feature-specific issues.
    """
    issues = []
    values: dict[str, float | int | None] = {}
    boundary, label = _event_boundary(stop, len(t))
    height = mv[peak] - mv[onset]

    # Include the first sample that has returned to threshold voltage.
    returns = np.flatnonzero(mv[peak:stop] <= mv[onset])
    end = peak + int(returns[0]) + 1 if returns.size else stop
    falling = dvdt[peak:end]
    if falling.size and falling.min() < 0:
        down = peak + int(falling.argmin())
        values["upstroke_downstroke_ratio"] = dvdt[upstroke] / abs(dvdt[down])
        values.update(downstroke_sample=down, downstroke_s=t[down],
                      downstroke_mv=mv[down], downstroke_dvdt=dvdt[down])
    else:
        issues.append(AnalysisIssue(code=IssueCode.MISSING_DOWNSTROKE, feature="downstroke_dvdt",
                                    feature_group="downstroke", boundary=boundary,
                                    description=f"No negative derivative before the {label}."))

        issues.append(AnalysisIssue(code=IssueCode.MISSING_DEPENDENCY, feature="upstroke_downstroke_ratio",
                                    feature_group="upstroke", dependency="downstroke_dvdt",
                                    description="No negative downstroke for the slope ratio."))

    for percent in WIDTHS:
        name = f"hw{percent}"
        level = mv[onset] + height * (percent / 100)
        rise = _crossing(t, mv, peak, onset, level)
        fall = _crossing(t, mv, peak, stop - 1, level) if stop > peak + 1 else None
        values[f"{name}_mv"] = level
        values[f"{name}_rising_s"] = rise
        values[f"{name}_falling_s"] = fall
        if rise is not None and fall is not None:
            values[f"{name}_s"] = fall - rise
        else:
            side = "rising" if rise is None else "falling"
            issues.append(AnalysisIssue(
                code=IssueCode.MISSING_RISING_CROSSING if rise is None else IssueCode.MISSING_FALLING_CROSSING,
                feature=f"{name}_s", feature_group="widths", boundary=boundary,
                description=f"No {percent}% {side} crossing within the event ending at the {label}.",
            ))

    values.update(_measure_fast_ahp(t, mv, onset, peak, stop, params, issues))
    values.update(_measure_trough(t, mv, onset, peak, stop, params, issues))
    if changes is not None:
        _warn_transitions(t, peak, stop, params, changes, issues)
    return SpikeResult(
        spike_id=spike_id, threshold_sample=onset, threshold_s=t[onset], threshold_mv=mv[onset],
        threshold_dvdt=dvdt[onset], peak_sample=peak, peak_s=t[peak], peak_mv=mv[peak],
        height_mv=height, upstroke_sample=upstroke, upstroke_s=t[upstroke],
        upstroke_mv=mv[upstroke], upstroke_dvdt=dvdt[upstroke], issues=tuple(issues), **values,
    )


def _with_intervals(events: tuple[SpikeResult, ...]) -> tuple[SpikeResult, ...]:
    """Attach sweep intervals to later spikes after all detection decisions.

    Args:
        events: Accepted spikes in threshold order for one sweep.

    Returns:
        The same events with a null first interval and frequency.
    """
    output = list(events[:1])
    for previous, spike in zip(events, events[1:]):
        isi = spike.threshold_s - previous.threshold_s
        output.append(spike.model_copy(update={"isi_s": isi, "instantaneous_frequency_hz": 1 / isi}))
    return tuple(output)
