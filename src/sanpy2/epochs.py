"""Describe stimulus waveform shapes within sweep epochs."""

from enum import StrEnum
from typing import Self

from pydantic import model_validator

from sanpy2.schema import Model, field_info


class WaveformType(StrEnum):
    """Identify the stimulus shape associated with an epoch.

    Attributes:
        STEP: A square-step stimulus interval.
        RAMP: A stimulus that changes linearly over the interval.
        SIN: A sinusoidal stimulus.
        CONSTANT: A flat interval, such as baseline or holding current.
        UNKNOWN: An interval with no established waveform classification.
    """

    STEP = "step"
    RAMP = "ramp"
    SIN = "sin"
    CONSTANT = "constant"
    UNKNOWN = "unknown"


class EpochRole(StrEnum):
    """Classify an epoch by its experimental purpose."""

    UNKNOWN = "unknown"
    BASELINE = "baseline"
    STIM = "stim"
    SEAL_TEST = "seal_test"


class Epoch(Model):
    """Describe one part of a sweep, such as the baseline or the current step.

    Measurements use the role to find the part they need. For example, firing
    rate is measured in the stim epoch and resting voltage in the baseline
    before it. Times start at zero for each sweep. The start is included and
    the stop is not, so adjacent epochs never share a sample.

    The source fields keep what the original file reported.
    """

    epoch_id: int = field_info("Epoch identifier within the sweep.", "Identity", ge=0)
    start_s: float = field_info("Inclusive start time.", "Timing", "s", "Time (s)", ge=0)
    stop_s: float = field_info("Exclusive stop time.", "Timing", "s", "Time (s)", gt=0)
    waveform_type: WaveformType = field_info("Stimulus waveform type.", "Stimulus")
    role: EpochRole = field_info("Experimental role of the epoch.", "Stimulus", default=EpochRole.UNKNOWN)
    generated: bool = field_info("Whether SanPy2 filled uncovered time.", "Source", default=False)

    source_start_sample: int | None = field_info(
        "Inclusive sample index in the source epoch table.", "Source", "sample", default=None, ge=0,
    )
    source_stop_sample: int | None = field_info(
        "Exclusive sample index in the source epoch table.", "Source", "sample", default=None, gt=0,
    )
    source_waveform_type: str | None = field_info(
        "Waveform name reported by the source format.", "Source", default=None,
    )
    command_level_pa: float | None = field_info(
        "Command level reported for the epoch.", "Stimulus", "pA", "Current (pA)", default=None,
    )

    @model_validator(mode="after")
    def _validate_bounds(self) -> Self:
        if self.stop_s <= self.start_s:
            raise ValueError("Epoch stop must be after its start")
        if self.source_start_sample is None and self.source_stop_sample is None:
            return self
        if (
            self.source_start_sample is None
            or self.source_stop_sample is None
            or self.source_stop_sample <= self.source_start_sample
        ):
            raise ValueError("Source sample bounds must form a complete increasing interval")
        return self


class EpochTable(Model):
    """List the epochs of one sweep in time order, without overlaps.

    Use it to find the epoch at a given time, the epochs with a given role or
    the baseline before a pulse. Each spike is assigned to an epoch this way.
    """

    epochs: tuple[Epoch, ...] = field_info("Ordered intervals for one sweep.", "Timing", default=())

    @model_validator(mode="after")
    def _validate_order(self) -> Self:
        if len({epoch.epoch_id for epoch in self.epochs}) != len(self.epochs):
            raise ValueError("Epoch IDs must be unique within a sweep")
        for left, right in zip(self.epochs, self.epochs[1:]):
            if right.start_s < left.stop_s:
                raise ValueError("Epochs must be ordered and nonoverlapping")
        return self

    def epoch_at(self, time_s: float) -> Epoch | None:
        """Find the epoch containing a time on the sweep axis.

        Args:
            time_s: Sweep-relative time in seconds.

        Returns:
            The epoch containing the time, or None for an uncovered time.
        """
        return next(
            (epoch for epoch in self.epochs if epoch.start_s <= time_s < epoch.stop_s),
            None,
        )

    def preceding_baseline(self, pulse: Epoch) -> Epoch | None:
        """Resolve the immediately preceding baseline on this sweep.

        Args:
            pulse: Selected pulse belonging to this table.

        Returns:
            Adjacent baseline, or None if absent.

        Raises:
            ValueError: The pulse is not in this table.
        """
        index = self.epochs.index(pulse)
        prior = self.epochs[index - 1] if index else None
        return prior if prior and prior.role == EpochRole.BASELINE else None

    def by_role(self, role: EpochRole | str, *, start_s: float | None = None) -> tuple[Epoch, ...]:
        """Resolve a role on this sweep without assuming a shared epoch ID.

        Args:
            role: Experimental purpose, such as "seal_test".
            start_s: Optional onset in sweep seconds, allowing 1 ns clock roundoff.

        Returns:
            All matching epochs in time order, possibly empty.

        Raises:
            ValueError: Unknown role.
        """
        purpose = EpochRole(role)
        return tuple(epoch for epoch in self.epochs if epoch.role == purpose
                     and (start_s is None or abs(epoch.start_s - start_s) <= 1e-9))
