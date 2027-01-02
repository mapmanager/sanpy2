"""Describe stimulus waveform shapes within sweep epochs."""

from enum import StrEnum
from typing import Self

from pydantic import model_validator

from sanpy2.schema import Model, field_info


class WaveformType(StrEnum):
    """The shape of the current during an epoch.

    Attributes:
        STEP: `"step"`, a square pulse.
        RAMP: `"ramp"`, a current that changes at a steady rate.
        SIN: `"sin"`, a sine wave.
        CONSTANT: `"constant"`, a flat current, such as the baseline.
        UNKNOWN: `"unknown"`, a shape that SanPy2 could not identify.
    """

    STEP = "step"
    RAMP = "ramp"
    SIN = "sin"
    CONSTANT = "constant"
    UNKNOWN = "unknown"


class EpochRole(StrEnum):
    """What an epoch is for.

    SanPy2 works out the roles from the command current when it opens a file.

    Attributes:
        BASELINE: `"baseline"`, the holding current before or after a seal_test or stim
            epoch.
        SEAL_TEST: `"seal_test"`, a negative current pulse that is the same on
            every sweep. It is used for the passive analysis.
        STIM: `"stim"`, the main stimulus. Its current usually changes from sweep
            to sweep.
        UNKNOWN: `"unknown"`, an epoch that SanPy2 could not identify.
    """

    UNKNOWN = "unknown"
    BASELINE = "baseline"
    STIM = "stim"
    SEAL_TEST = "seal_test"


class Epoch(Model):
    """A time interval within a sweep, with one EpochRole and one WaveformType.

    The analysis uses the role to choose epochs. For example, FI uses the epoch whose
    role is stim. See [Epochs][epochs] for a figure.

    Times are in seconds from the start of the sweep. An epoch includes its start
    but not its stop, so two neighboring epochs never share a sample.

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
    """The epochs of one sweep, in time order.

    ```python
    stimulus = sweep.epochs.by_role("stim")[0]
    stimulus.start_s, stimulus.stop_s
    ```

    Attributes:
        epochs: Every epoch of the sweep.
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
        """Find the epoch at a given time.

        Args:
            time_s: Time in seconds from the start of the sweep.

        Returns:
            The epoch, or None if the time is outside the sweep.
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
        """Find the epochs with a given role.

        Args:
            role: Role to find, as an [EpochRole][sanpy2.epochs.EpochRole], such as
                `"stim"`.
            start_s: Start time of the epoch in seconds. Use it when a sweep has
                several epochs with the same role.

        Returns:
            The matching epochs in time order. It is empty if there are none.

        Raises:
            ValueError: The role is unknown.
        """
        purpose = EpochRole(role)
        return tuple(epoch for epoch in self.epochs if epoch.role == purpose
                     and (start_s is None or abs(epoch.start_s - start_s) <= 1e-9))
