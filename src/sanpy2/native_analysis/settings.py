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
    """Select one square pulse per sweep for passive analysis.

    Resolve the role on each sweep, using pulse_start_s to distinguish
    repeated pulses. Fit offsets are relative to pulse onset. Each role
    filters the sweep independently of spike detection.

    Seal tests can run first. A stimulus requires successful detection
    and no spike thresholds inside the selected epoch.
    """

    role: PassiveRole = info("Pulse role resolved on each sweep.", "Passive")
    pulse_start_s: float | None = info("Optional pulse onset to disambiguate repeated roles.",
                                       "Passive", "s", default=None, ge=0)
    baseline_window_ms: float = info("Final part of the preceding baseline.", "Passive", "ms", default=20, gt=0)
    steady_fraction: float = info("Final fraction of the pulse for the steady mean.", "Passive",
                                  default=0.2, gt=0, le=1)
    tau_start_ms: float = info("Start of the fit after pulse onset.", "Tau", "ms", default=1, ge=0)
    tau_stop_ms: float = info("Exclusive fit limit after onset, bounded by pulse end.", "Tau", "ms",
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
    """Constrain the shared passive controls to independent seal-test pulses."""

    role: Literal["seal_test"] = info(
        "Only seal-test epochs are eligible.", "Passive", default="seal_test",
        gui_visible_by_default=False,
    )


class QcSettings(Model):
    """Choose two raw voltage windows for sweep QC.

    Offsets move the windows earlier from their respective baseline ends.
    For unannotated sweeps the pre offset instead advances from sweep start
    and the post offset counts back from sweep end. These settings define
    measurements only. They impose no acceptance thresholds.
    """

    pre_window_ms: float = info("Duration of the initial baseline sample.", "QC", "ms", default=100, gt=0)
    post_window_ms: float = info("Duration of the final baseline sample.", "QC", "ms", default=100, gt=0)
    pre_offset_ms: float = info("Gap from initial baseline end, or from sweep start on fallback.",
                                "QC", "ms", default=0, ge=0)
    post_offset_ms: float = info("Gap before final baseline or sweep end.", "QC", "ms", default=0, ge=0)


class FiSettings(Model):
    """Select the stimulus and current range for a recording's FI fit.

    Use pulse_start_s to disambiguate repeated stimulus epochs. Each
    distinct current increment contributes one mean rate with equal weight.
    The default range starts at observed rheobase. Explicit bounds change
    the regression range while preserving the full-curve checks.
    """

    pulse_start_s: float | None = info("Optional onset for repeated stimulus pulses.", "FI", "s", default=None, ge=0)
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
    """Select the steps to run and retain their effective settings.

    A direct analyze() call defaults to spike detection alone. None disables
    a step. FI and stimulus passive analysis require detection. QC and seal
    tests can run independently, including with detection=None.

    Each passive role has separate filter and window settings. A request
    applies across the recording, but a sweep may lack the selected pulse.
    """

    detection: DetectionParameters | None = info("Trace settings, or None to skip detection.", "Detection", default_factory=DetectionParameters)
    seal_test: PassiveSettings | None = info("Independent seal pulses.", "Passive", default=None)
    stim_passive: PassiveSettings | None = info("Spike-free stimulus pulses.", "Passive", default=None)
    qc: QcSettings | None = info("Raw baseline stability measurements.", "QC", default=None)
    fi: FiSettings | None = info("Stimulus rates and recording FI fit.", "FI", default=None)

    @classmethod
    def all_steps(cls, *, passive: bool = True) -> Self:
        """Build the default collection request for one or many recordings.

        Args:
            passive: Include seal-test and spike-free stimulus measurements.

        Returns:
            Fresh settings for spike detection, QC, FI and the requested passive roles.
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
