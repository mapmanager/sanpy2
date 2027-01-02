"""Organize immutable native measurements by recording, sweep and event.

AnalysisRun is the root of the result tree. The analyzer replaces snapshots
when a step runs, and the tables module projects a snapshot into scalar rows.
"""

from math import isclose
from typing import TYPE_CHECKING, Literal, Self
from uuid import uuid4

from pydantic import AwareDatetime, model_validator

from sanpy2.epochs import EpochRole
from sanpy2.native_analysis.fi import FiResult, FiStepResult
from sanpy2.native_analysis.qc import QcResult
from sanpy2.native_analysis.issues import AnalysisIssue, IssueCode
from sanpy2.native_analysis.models import SpikeResult
from sanpy2.native_analysis.passive import PassiveResult
from sanpy2.native_analysis.settings import AnalysisSettings
from sanpy2.recording import Recording, SourceProvenance
from sanpy2.schema import DetectionStatus, Model, field_info as info

if TYPE_CHECKING:
    from sanpy2.native_analysis.tables import AnalysisTables


class StepProvenance(Model):
    """Record when one analysis step started and which software ran it.

    The stamp travels with retained measurements across reruns of other
    steps. The Git commit can be absent outside a source checkout.
    """

    started_at: AwareDatetime
    sanpy2_version: str
    sanpy2_git_commit: str | None


class AnalysisProvenance(Model):
    """Link a recording source to the execution history of a single AnalysisRun.

    Each enabled step in AnalysisSettings has a matching StepProvenance.
    A missing stamp means the step is absent from this AnalysisRun. A stamp
    records execution even when measurements failed on individual sweeps.
    """

    analyzer: Literal["native"] = "native"
    source: SourceProvenance
    detection: StepProvenance | None = None
    seal_test: StepProvenance | None = None
    stim_passive: StepProvenance | None = None
    qc: StepProvenance | None = None
    fi: StepProvenance | None = None


class RecordedSpike(SpikeResult):
    """Attach a detected SpikeResult to its epoch.

    The threshold time determines membership even if the peak falls in a
    later epoch. FI and stimulus passive analysis use this assignment.
    """

    epoch_id: int = info(
        "Sweep-local ID of the epoch containing the spike threshold time (threshold_s).",
        "Identity", gui_axis_label="Onset epoch ID", ge=0,
    )
    epoch_role: EpochRole = info(
        "Experimental role of the epoch containing threshold_s, even if the peak occurs later in another epoch.",
        "Identity", gui_axis_label="Onset epoch role",
    )


class SweepResult(Model):
    """Collect measurements and diagnostics for one source sweep.

    Detection status is 'ok' for a completed pass, including a quiet sweep
    with spikes=(). When spikes is None, detection_status distinguishes 'not_requested',
    'failed' and 'excluded'. An incomplete voltage response excludes the
    sweep from measurement.

    Seal tests and QC can exist without detection. Stimulus passive results
    require a spike-free selected epoch. FI steps can include firing or
    silent stimuli. Each result retains its own measurement issues.
    """

    sweep_id: int = info("Source sweep identifier.", "Identity")
    fi: FiStepResult | None = None
    qc: QcResult | None = None
    seal_test: PassiveResult | None = None
    stim_passive: PassiveResult | None = None
    spikes: tuple[RecordedSpike, ...] | None = None
    issues: tuple[AnalysisIssue, ...] = ()

    @property
    def detection_status(self) -> DetectionStatus:
        """Distinguish a failed detector from a successful quiet sweep."""
        if any(i.code == IssueCode.TRUNCATED_VOLTAGE_RESPONSE for i in self.issues):
            return "excluded"
        if any(i.code == IssueCode.DETECTION_FAILED for i in self.issues):
            return "failed"
        return "not_requested" if self.spikes is None else "ok"

    @property
    def spike_count(self) -> int | None:
        """Count accepted events only when detection succeeded."""
        return len(self.spikes) if self.spikes is not None else None


class FileResult(Model):
    """Summarize spike detection coverage for one recording.

    AnalysisRun.file counts successful and failed sweeps separately.
    Excluded and unrequested sweeps contribute to neither count. The total
    is zero for successful silent sweeps and null if none succeeded.
    """

    recording_id: str = info("Source recording identifier.", "Identity")
    detection_success_count: int = info("Sweeps with successful spike detection, including zero spikes.", "Quality", ge=0)
    detection_failure_count: int = info("Sweeps where spike detection failed.", "Quality", ge=0)
    detection_excluded_count: int = info("Sweeps excluded by the loader.", "Quality", ge=0)
    spike_count: int | None = info("Total detections, null if no sweep completed detection.", "Detection")


class RunMetadata(Model):
    """Identify an AnalysisRun and describe how its measurements were produced.

    The recording ID links AnalysisRuns from the same recording. Each rerun
    gets a fresh run ID. Settings describe the retained requests and
    provenance identifies the source and execution of each step.
    """

    recording_id: str = info("Source recording identifier.", "Identity")
    run_id: str = info("Unique analysis identifier.", "Identity", default_factory=lambda: str(uuid4()))
    settings: AnalysisSettings
    provenance: AnalysisProvenance


class AnalysisRun(RunMetadata):
    """The results of analyzing one recording.

    Get the results as pandas tables:

    ```python
    tables = run.to_tables()
    tables.spikes
    ```

    Attributes:
        settings: The
            [AnalysisSettings][sanpy2.native_analysis.settings.AnalysisSettings] that
            were used, including the detection parameters.
        provenance: When each analysis step ran and with which version of SanPy2, as
            AnalysisProvenance.
        sweeps: One SweepResult for each sweep.
        fi: The FiResult, or None if the FI analysis was not run.
        file: The FileResult, which counts spikes and the sweeps that succeeded, failed
            or were excluded.
        run_id: Identifier of this AnalysisRun.
        recording_id: Identifier of the recording.

    Note:
        An AnalysisRun never changes. Analyzing again gives a new one.
    """

    issues: tuple[AnalysisIssue, ...] = ()
    fi: FiResult | None = None
    sweeps: tuple[SweepResult, ...] = info("Results in recording order.", "Results", min_length=1)

    @model_validator(mode="after")
    def _check_sweeps(self) -> Self:
        """Keep sweep lookup unambiguous."""
        if len({s.sweep_id for s in self.sweeps}) != len(self.sweeps):
            raise ValueError("Duplicate sweep ID")
        for name in ("detection", "seal_test", "stim_passive", "qc", "fi"):
            if (getattr(self.settings, name) is None) != (getattr(self.provenance, name) is None):
                raise ValueError(f"Inconsistent settings and provenance for {name}")
        if (self.fi is None) != (self.settings.fi is None):
            raise ValueError("FI summary disagrees with settings")
        for sweep in self.sweeps:
            if sweep.fi is not None:
                if self.fi is None or sweep.detection_status != "ok":
                    raise ValueError("FI step requires a summary and successful detection")
                if sum(s.epoch_id == sweep.fi.epoch_id for s in sweep.spikes) != sweep.fi.spike_count:
                    raise ValueError("FI spike count disagrees with stimulus thresholds")
            expected_qc = self.settings.qc is not None and sweep.detection_status != "excluded"
            if (sweep.qc is not None) != expected_qc:
                raise ValueError("Sweep QC disagrees with settings or source exclusion")
            if sweep.detection_status == "excluded":
                if sweep.spikes is not None or sweep.seal_test is not None or sweep.stim_passive is not None:
                    raise ValueError("Excluded sweeps cannot contain measurements")
                continue
            for slot in ("seal_test", "stim_passive"):
                result = getattr(sweep, slot)
                if result is None:
                    continue
                request = getattr(self.settings, slot)
                if request is None or request.role != result.role:
                    raise ValueError("Passive result disagrees with role settings")
                if slot == "stim_passive" and (sweep.detection_status != "ok" or any(
                        spike.epoch_id == result.epoch_id for spike in sweep.spikes or ())):
                    raise ValueError("Stimulus passive response requires spike-free epoch")
            if (sweep.detection_status == "not_requested") != (self.settings.detection is None):
                raise ValueError("Sweep outcome disagrees with detection request")
            if sweep.detection_status == "failed" and sweep.spikes is not None:
                raise ValueError("Failed detection cannot have spike results")
            previous = None
            for index, spike in enumerate(sweep.spikes or ()):
                if index != spike.spike_id:
                    raise ValueError("Spike IDs must be sequential within a sweep")
                if previous is None:
                    if spike.isi_s is not None or spike.instantaneous_frequency_hz is not None:
                        raise ValueError("The first spike cannot have a preceding interval")
                else:
                    interval = spike.threshold_s - previous.threshold_s
                    if (interval <= 0 or spike.isi_s is None or spike.instantaneous_frequency_hz is None
                            or not isclose(spike.isi_s, interval)
                            or not isclose(spike.instantaneous_frequency_hz, 1 / interval)):
                        raise ValueError("Spike interval disagrees with adjacent thresholds")
                previous = spike
        return self

    def check_recording(self, recording: Recording) -> None:
        """Check identity before plotting or retaining measurements.

        Args:
            recording: Source recording in the original sweep order.

        Raises:
            ValueError: Source, identifier or sweep order differs.
        """
        if (self.recording_id != recording.recording_id or self.provenance.source != recording.source
                or [s.sweep_id for s in self.sweeps] != [s.sweep_id for s in recording.sweeps]):
            raise ValueError("Analysis run does not match recording")
        for source, result in zip(recording.sweeps, self.sweeps, strict=True):
            if (source.loader_issue is not None) != (result.detection_status == "excluded"):
                raise ValueError("Analysis exclusions disagree with source. Regenerate this run.")

    def get_sweep(self, sweep_id: int) -> SweepResult:
        """Get the results of one sweep by its ID.

        Args:
            sweep_id: ID of the sweep, as in the sweep_id column of the tables.

        Returns:
            The SweepResult.

        Raises:
            KeyError: The recording has no such sweep.
        """
        for sweep in self.sweeps:
            if sweep.sweep_id == sweep_id:
                return sweep
        raise KeyError(sweep_id)

    @property
    def file(self) -> FileResult:
        """Derive totals from sweep outcomes without storing a second copy."""
        counts = [len(s.spikes) for s in self.sweeps if s.spikes is not None]
        return FileResult(recording_id=self.recording_id, detection_success_count=len(counts),
                          detection_failure_count=sum(s.detection_status == "failed" for s in self.sweeps),
                          detection_excluded_count=sum(s.detection_status == "excluded" for s in self.sweeps),
                          spike_count=sum(counts) if counts else None)

    def get_rows(self, name: str, *, sweep_id: int | None = None) -> list[Model]:
        """Return typed native rows without constructing DataFrames or unrelated tables.

        Args:
            name: Native table name, for example "spikes" or "issues".
            sweep_id: Optional source sweep ID. Scoped issues omit recording-wide issues.

        Returns:
            A list of Pydantic rows. Use row.model_dump(mode="json") for transport.

        Raises:
            KeyError: Unknown table or sweep.
            ValueError: A sweep was supplied for the file or fi summary.
        """
        from sanpy2.native_analysis.tables import iter_rows

        return list(iter_rows(self, name, sweep_id=sweep_id))

    @staticmethod
    def get_schema(name: str) -> dict[str, object]:
        """Return the same JSON Schema used to export a native result table.

        Args:
            name: Native table name, even if the table currently has no rows.

        Returns:
            A fresh schema including units and plotting annotations.

        Raises:
            KeyError: Unknown table name.
        """
        from sanpy2.native_analysis.tables import ROW_MODELS

        return ROW_MODELS[name].model_json_schema()

    def to_tables(self) -> "AnalysisTables":
        """Get the results as pandas tables.

        Returns:
            The tables, as [AnalysisTables][sanpy2.native_analysis.tables.AnalysisTables].
            Changing a table does not change the results.
        """
        from sanpy2.native_analysis.tables import analysis_tables

        return analysis_tables(self)
