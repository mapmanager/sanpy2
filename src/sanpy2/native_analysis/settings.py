"""Explicit recording-level requests, separate from per-trace detection."""

from typing import Literal, Self

from pydantic import field_validator, model_validator

from sanpy2.native_analysis.filtering import FilterSettings
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.schema import Model, field_info as info


PassiveRole = Literal["seal_test", "stim"]


def passive_slot(role: PassiveRole) -> str:
    """Map a pulse role to its result, settings and provenance field."""
    return {"seal_test": "seal_test", "stim": "stim_passive"}[role]


class PassiveSettings(FilterSettings):
    """Choose where to measure the passive response to a seal_test or stim epoch.

    Each PassiveResult has the baseline and steady voltage, input resistance, membrane
    time constant (tau) and sag. Change the windows when they include a transient, or
    when the tau fit covers too much or too little of the charging curve.

    The role is the EpochRole of the epoch to measure. A seal_test epoch can be measured
    on its own. A stim epoch requires spike detection first and is measured only when it
    contains no spikes. Give pulse_start_s when a sweep has several epochs with that
    role.

    Pass PassiveSettings to AnalysisSession.analyze_passive(), or as seal_test or
    stim_passive in AnalysisSettings. Each role has its own PassiveSettings, including
    the filter. Results for both roles appear in the passive table.
    """

    role: PassiveRole = info("EpochRole of the epoch to measure.", "Passive")
    pulse_start_s: float | None = info("Start of the epoch to measure, when several epochs have this role.",
                                       "Passive", "s", default=None, ge=0)
    baseline_window_ms: float = info("Final part of the preceding baseline.", "Passive", "ms", default=20, gt=0)
    steady_fraction: float = info("Final fraction of the epoch for the steady mean.", "Passive",
                                  default=0.2, gt=0, le=1)
    tau_start_ms: float = info("Start of the fit after the epoch starts.", "Tau", "ms", default=1, ge=0)
    tau_stop_ms: float = info("Exclusive end of the fit after the epoch starts, bounded by the epoch end.", "Tau", "ms",
                               default=80, gt=0)

    @property
    def slot(self) -> str:
        """Return the matching settings, provenance and result attribute."""
        return passive_slot(self.role)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        """Reject empty or reversed fit windows before processing sweeps."""
        if self.tau_stop_ms <= self.tau_start_ms:
            raise ValueError("Tau stop must follow tau start")
        return self


class SealTestSettings(PassiveSettings):
    """Choose where to measure the passive response to a seal_test epoch.

    These are PassiveSettings with the role fixed to seal_test. Use them for
    a form or script that should never select the main stimulus.
    """

    role: Literal["seal_test"] = info(
        "Only seal-test epochs are eligible.", "Passive", default="seal_test",
        gui_visible_by_default=False,
    )


class QcSettings(Model):
    """Choose the pre and post windows used for QC.

    QC measures the mean, RMS, peak-to-peak and slope of the raw voltage in each window,
    and the change from pre to post. Change the windows when a baseline is short or
    includes a transient.

    By default the windows end where the first and last baseline epochs end. Increasing
    an offset moves its window earlier. Without baseline epochs, the windows start at
    the two edges of the sweep and an offset moves them inward.

    Pass QcSettings to AnalysisSession.analyze_qc(), or as qc in AnalysisSettings. Spike
    detection is not required. Results appear in the qc table. QC never accepts or
    rejects a sweep.
    """

    pre_window_ms: float = info("Duration of the initial baseline sample.", "QC", "ms", default=100, gt=0)
    post_window_ms: float = info("Duration of the final baseline sample.", "QC", "ms", default=100, gt=0)
    pre_offset_ms: float = info("Gap from initial baseline end, or from sweep start on fallback.",
                                "QC", "ms", default=0, ge=0)
    post_offset_ms: float = info("Gap before final baseline or sweep end.", "QC", "ms", default=0, ge=0)


class FiSettings(Model):
    """Choose which currents to include in the FI fit, of spike frequency against stimulus current.

    SanPy2 counts the spikes during each stim epoch, averages the frequency at each
    distinct current, then fits a straight line. Change the current range when the fit
    should leave out part of the curve, such as the currents where the frequency levels
    off.

    By default the fit starts at the lowest positive current that produced a
    spike and includes every higher current. Changing the range changes only
    the fit. Give pulse_start_s when sweeps contain several stim epochs.

    Pass FiSettings to AnalysisSession.analyze_fi(), or as fi in AnalysisSettings. Spike
    detection must run first. The frequency for each stim epoch appears in the fi_steps
    table, and the fit in the fi table.
    """

    pulse_start_s: float | None = info("Start of the stim epoch to use, when a sweep has several.", "FI", "s", default=None, ge=0)
    min_fit_levels: int = info("Minimum distinct currents required for regression.", "FI", default=3, ge=3)
    current_range_pa: tuple[float, float] | None = info(
        "Inclusive lower and upper fit currents.", "FI", "pA", default=None)

    @field_validator("current_range_pa")
    @classmethod
    def _ordered(cls, value: tuple[float, float] | None) -> tuple[float, float] | None:
        """Require distinct currents in increasing order."""
        if value is not None and value[0] >= value[1]:
            raise ValueError("FI current limits must increase")
        return value


class AnalysisSettings(Model):
    """Choose which analysis steps to run on a recording.

    The detection field holds the DetectionParameters. The other fields hold the
    PassiveSettings, QcSettings and FiSettings. A step whose field is None is skipped.
    By default only spike detection runs. AnalysisSettings.all_steps() turns on every
    step with its default values. FI and the passive analysis of stim epochs require
    spike detection. QC and the passive analysis of seal_test epochs can run without it.

    Pass AnalysisSettings to analyze() for one recording, or to CollectionAnalyzer for a
    RecordingCollection. They apply to every sweep. Each AnalysisRun keeps a copy in
    run.settings.
    """

    detection: DetectionParameters | None = info("DetectionParameters, or None to skip spike detection.", "Detection", default_factory=DetectionParameters)
    seal_test: PassiveSettings | None = info("PassiveSettings for seal_test epochs, or None to skip them.", "Passive", default=None)
    stim_passive: PassiveSettings | None = info("PassiveSettings for stim epochs without spikes, or None to skip them.", "Passive", default=None)
    qc: QcSettings | None = info("QcSettings, or None to skip QC.", "QC", default=None)
    fi: FiSettings | None = info("FiSettings, or None to skip FI.", "FI", default=None)

    @classmethod
    def all_steps(cls, *, passive: bool = True) -> Self:
        """Turn on every analysis step, each with its default values.

        Args:
            passive: Whether to include the passive analysis of seal_test and stim
                epochs. The default is True.

        Returns:
            AnalysisSettings to pass to analyze() or CollectionAnalyzer.
        """
        return cls(
            qc=QcSettings(),
            fi=FiSettings(),
            seal_test=PassiveSettings(role="seal_test") if passive else None,
            stim_passive=PassiveSettings(role="stim") if passive else None,
        )

    @model_validator(mode="after")
    def _roles(self) -> Self:
        """Ensure role-specific requests land in the correct result slot."""
        for slot in ("seal_test", "stim_passive"):
            request = getattr(self, slot)
            if request is not None and request.slot != slot:
                raise ValueError(f"Wrong passive role for {slot}")
        if self.fi is not None and self.detection is None:
            raise ValueError("FI requires spike detection")
        if self.stim_passive is not None and self.detection is None:
            raise ValueError("Stimulus passive analysis requires spike detection")
        return self
