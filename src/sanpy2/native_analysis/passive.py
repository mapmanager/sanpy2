"""Measure one passive voltage response independently of spike selection."""

import warnings
from typing import Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import model_validator

from sanpy2.epochs import Epoch, WaveformType
from sanpy2.native_analysis.filtering import filter_voltage
from sanpy2.native_analysis.issues import AnalysisIssue, IssueCode
from sanpy2.native_analysis.models import FeaturePlot, _feature
from sanpy2.native_analysis.settings import PassiveRole, PassiveSettings
from sanpy2.native_analysis.windows import window_slice
from sanpy2.recording import Sweep
from sanpy2.schema import Model, field_info as info


class ExponentialPlot(Model):
    """Identify PassiveResult fields needed to redraw a fitted response.

    The interval uses sweep time. Subtract the epoch start before evaluating
    the stored exponential coefficients, even when the fit starts later.
    A viewer can reproduce the curve without refitting the voltage.
    """

    geometry: Literal["exponential"] = "exponential"
    signal: Literal["vm"] = "vm"
    start: str = "tau_fit_start_s"
    stop: str = "tau_fit_stop_s"
    origin: str = "pulse_start_s"
    amplitude: str = "tau_fit_amplitude_mv"
    asymptote: str = "tau_fit_asymptote_mv"
    tau: str = "tau_s"


def _segment(x: str, y: str, x2: str, y2: str) -> FeaturePlot:
    """Describe a voltage segment using scalar result coordinates."""
    return FeaturePlot(signal="vm", geometry="segment", x=x, y=y, x2=x2, y2=y2)


class PassiveResult(Model):
    """Retain the available measurements for one selected epoch on a sweep.

    The role selects the seal_test or stim_passive slot on SweepResult.
    Windows use sweep-relative seconds with exclusive stops. Voltage means
    use the configured waveform. Resting voltage requires zero holding current.

    A zero current increment preserves available baseline and steady means
    but leaves resistance and tau undefined. Sag applies to negative steps.
    Consult issues for failures affecting individual measurements.
    """

    role: PassiveRole = info("EpochRole of the measured epoch.", "Identity")
    epoch_id: int = info("Epoch ID on this sweep.", "Identity")
    baseline_epoch_id: int | None = info("Immediately preceding baseline.", "Identity", default=None)
    pulse_start_s: float = info("Start of the epoch.", "Timing", "s")
    pulse_stop_s: float = info("End of the epoch.", "Timing", "s")
    baseline_start_s: float | None = info("Bounded baseline start.", "Timing", "s", default=None)
    steady_start_s: float = info("Start of final averaging interval.", "Timing", "s")
    holding_current_pa: float | None = info("Baseline command.", "Passive", "pA", default=None)
    pulse_current_pa: float | None = info("Command current during the epoch.", "Passive", "pA", default=None)
    delta_current_pa: float | None = info("Epoch minus baseline current.", "Passive", "pA", default=None, title="Current step")
    baseline_mv: float | None = _feature("Mean just before the epoch.", "passive", "mV", "Baseline",
        _segment("baseline_start_s", "baseline_mv", "pulse_start_s", "baseline_mv"), default=None)
    baseline_std_mv: float | None = info("Population SD just before the epoch.", "Passive", "mV", default=None)
    resting_mv: float | None = info("Baseline mean at zero holding current.", "Passive", "mV", default=None, title="Resting Vm")
    steady_mv: float | None = _feature("Mean at the end of the epoch.", "passive", "mV", "Steady",
        _segment("steady_start_s", "steady_mv", "pulse_stop_s", "steady_mv"), default=None)
    steady_std_mv: float | None = info("Population SD in final interval.", "Passive", "mV", default=None)
    delta_voltage_mv: float | None = _feature("Steady minus baseline voltage.", "passive", "mV", "ΔVm",
        _segment("steady_start_s", "baseline_mv", "steady_start_s", "steady_mv"), default=None)
    input_resistance_mohm: float | None = info("Signed steady ΔVm divided by ΔI.", "Passive", "MΩ", default=None)
    tau_s: float | None = _feature("Single exponential time constant.", "passive", "s", "Tau fit",
                                   ExponentialPlot(), default=None)
    tau_fit_start_s: float | None = info("Requested fit start within the epoch.", "Tau", "s", default=None)
    tau_fit_stop_s: float | None = info("Bounded fit stop.", "Tau", "s", default=None)
    tau_fit_amplitude_mv: float | None = info("Fitted offset at the start of the epoch.", "Tau", "mV", default=None)
    tau_fit_asymptote_mv: float | None = info("Fitted limiting voltage.", "Tau", "mV", default=None)
    tau_fit_rmse_mv: float | None = info("Root mean squared fit residual.", "Tau", "mV", default=None)
    sag_min_sample: int | None = info("First sample at the minimum voltage.", "Sag", "samples", default=None)
    sag_min_s: float | None = info("Time of the minimum voltage.", "Sag", "s", default=None, title="Sag minimum time")
    sag_min_mv: float | None = _feature("Minimum voltage, when delta_current_pa is negative.", "passive", "mV", "Minimum",
        FeaturePlot(signal="vm", geometry="point", x="sag_min_s", y="sag_min_mv"), default=None, title="Sag minimum voltage")
    sag_latency_s: float | None = info("Time from the epoch start to the minimum.", "Sag", "s", default=None)
    sag_mv: float | None = _feature("Steady minus minimum voltage.", "passive", "mV", "Sag",
        _segment("sag_min_s", "sag_min_mv", "sag_min_s", "steady_mv"), default=None)
    sag_ratio: float | None = info("Sag divided by baseline minus minimum.", "Sag", "ratio", default=None)
    issues: tuple[AnalysisIssue, ...] = info("Issues for this epoch.", "Quality", default=())


    @model_validator(mode="after")
    def _check_fit(self) -> Self:
        """Require complete, bounded coefficients for reconstructed curves."""
        if self.tau_s is not None and (
            self.tau_s <= 0 or self.tau_fit_amplitude_mv is None or self.tau_fit_asymptote_mv is None
            or self.tau_fit_start_s is None or self.tau_fit_stop_s is None
            or not self.pulse_start_s <= self.tau_fit_start_s < self.tau_fit_stop_s <= self.pulse_stop_s
        ):
            raise ValueError("Incomplete passive exponential fit")
        return self


def exponential(t: NDArray, asymptote: float, amplitude: float, tau: float) -> NDArray:
    """Evaluate Vm in mV at times t in seconds relative to pulse onset."""
    return asymptote + amplitude * np.exp(-t / tau)


def _fit(t: NDArray, y: NDArray) -> dict[str, float]:
    """Fit three parameters in pulse-relative seconds, constraining only tau.

    Raises:
        ValueError: Flat response or nonfinite solution.
        RuntimeError: Least squares did not converge.
    """
    from scipy.optimize import OptimizeWarning, curve_fit

    if np.ptp(y) == 0:
        raise ValueError("Constant voltage cannot identify a time constant")
    initial = (y[-1], y[0] - y[-1], (t[-1] - t[0]) / 3)
    with warnings.catch_warnings():
        warnings.simplefilter("error", OptimizeWarning)
        params, _ = curve_fit(exponential, t, y, p0=initial, bounds=([-np.inf, -np.inf, 0], np.inf))
    rmse = np.sqrt(np.mean((y - exponential(t, *params)) ** 2))
    if not np.isfinite([*params, rmse]).all():
        raise ValueError("Nonfinite fit")
    return dict(tau_fit_asymptote_mv=params[0], tau_fit_amplitude_mv=params[1],
                tau_s=params[2], tau_fit_rmse_mv=rmse)


def measure_passive(sweep: Sweep, pulse: Epoch, settings: PassiveSettings) -> PassiveResult:
    """Measure a selected step using its adjacent baseline and full sweep filter.

    Args:
        sweep: Source waveform with annotated epochs.
        pulse: Selected epoch from this sweep.
        settings: Role, averaging windows, filter and fit limits.

    Returns:
        Pulse measurements including partial coordinates and diagnostics.

    Raises:
        ValueError: Pulse role or sweep membership does not match.
    """
    if pulse.role != settings.role:
        raise ValueError("Pulse role does not match passive settings")
    baseline = sweep.epochs.preceding_baseline(pulse)
    start, stop = pulse.start_s, pulse.stop_s
    steady = stop - settings.steady_fraction * (stop - start)
    values = dict(role=settings.role, epoch_id=pulse.epoch_id, pulse_start_s=start, pulse_stop_s=stop,
                  steady_start_s=steady, pulse_current_pa=pulse.command_level_pa)
    issues = []

    def report(code: IssueCode, feature: str, description: str, *, warning: bool = False) -> None:
        """Attach a diagnostic to this pulse without discarding other features."""
        issues.append(AnalysisIssue(code=code, feature=feature, feature_group=settings.slot,
                                    description=description, severity="warning" if warning else "error"))

    if pulse.waveform_type != WaveformType.STEP:
        report(IssueCode.UNSUPPORTED_WAVEFORM, "passive", "Passive measurements require a square step.")
        return PassiveResult(**values, issues=issues)
    t = sweep.voltage.time_s
    try:
        mv = filter_voltage(sweep.voltage, settings)
    except ValueError as exc:
        report(IssueCode.FILTER_FAILED, "passive", str(exc))
        return PassiveResult(**values, issues=issues)

    holding = baseline.command_level_pa if baseline else None
    if baseline is None:
        report(IssueCode.MISSING_BASELINE, "baseline_mv", "No adjacent baseline epoch.")
    else:
        left = max(baseline.start_s, start - settings.baseline_window_ms / 1000)
        values.update(baseline_epoch_id=baseline.epoch_id, baseline_start_s=left, holding_current_pa=holding)
        pre = mv[window_slice(t, left, start)]
        if pre.size:
            values.update(baseline_mv=pre.mean(), baseline_std_mv=pre.std())
            if holding == 0:
                values["resting_mv"] = pre.mean()
            elif holding is not None:
                report(IssueCode.NONZERO_HOLDING_CURRENT, "resting_mv", "Holding current is nonzero.", warning=True)
        else:
            report(IssueCode.INSUFFICIENT_SAMPLES, "baseline_mv", "No baseline samples.")
    steady_window = window_slice(t, steady, stop)
    tail = mv[steady_window]
    if tail.size:
        values.update(steady_mv=tail.mean(), steady_std_mv=tail.std())
        if "baseline_mv" in values:
            values["delta_voltage_mv"] = tail.mean() - values["baseline_mv"]
    else:
        report(IssueCode.INSUFFICIENT_SAMPLES, "steady_mv", "No steady samples.")
    delta = None
    if holding is None or pulse.command_level_pa is None:
        report(IssueCode.MISSING_COMMAND, "input_resistance_mohm", "Current increment unavailable.")
    else:
        delta = pulse.command_level_pa - holding
        values["delta_current_pa"] = delta
        if delta == 0:
            report(IssueCode.ZERO_CURRENT_STEP, "input_resistance_mohm", "Resistance requires a nonzero current step.")
            report(IssueCode.ZERO_CURRENT_STEP, "tau_s", "No current step to fit a charging response.")
            return PassiveResult(**values, issues=issues)
        if "delta_voltage_mv" in values:
            values["input_resistance_mohm"] = 1000 * values["delta_voltage_mv"] / delta

    left = min(start + settings.tau_start_ms / 1000, stop)
    right = min(start + settings.tau_stop_ms / 1000, stop)
    fit = window_slice(t, left, right)
    values.update(tau_fit_start_s=left, tau_fit_stop_s=right)
    if mv[fit].size < 4:
        report(IssueCode.INSUFFICIENT_SAMPLES, "tau_s", "Need four or more fit samples.")
    else:
        from scipy.optimize import OptimizeWarning

        try:
            values.update(_fit(t[fit] - start, mv[fit]))
        except (ValueError, RuntimeError, OptimizeWarning, FloatingPointError, np.linalg.LinAlgError) as exc:
            report(IssueCode.FIT_FAILED, "tau_s", str(exc))

    response = window_slice(t, start, stop)
    if delta is not None and delta < 0 and not mv[response].size:
        report(IssueCode.INSUFFICIENT_SAMPLES, "sag_min_mv", "No samples in the epoch.")
    if delta is not None and delta < 0 and mv[response].size:
        k = response.start + int(mv[response].argmin())
        values.update(sag_min_sample=k, sag_min_s=t[k], sag_min_mv=mv[k], sag_latency_s=t[k] - start)
        if k >= steady_window.start:
            report(IssueCode.MINIMUM_IN_STEADY_WINDOW, "sag_min_mv", "Minimum in steady window.", warning=True)
        if k == response.stop - 1:
            report(IssueCode.WINDOW_EDGE, "sag_min_mv", "Minimum at the final sample of the epoch.", warning=True)
        if tail.size:
            values["sag_mv"] = tail.mean() - mv[k]
            if "baseline_mv" in values:
                denominator = values["baseline_mv"] - mv[k]
                if denominator == 0:
                    report(IssueCode.ZERO_DENOMINATOR, "sag_ratio", "Baseline equals minimum.")
                else:
                    values["sag_ratio"] = values["sag_mv"] / denominator
    return PassiveResult(**values, issues=issues)
