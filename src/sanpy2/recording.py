"""Represent normalized current-clamp traces, sweeps, and source identity."""


from __future__ import annotations
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

import numpy as np
from numpy.typing import NDArray
from pydantic import AwareDatetime, Field, model_validator

from sanpy2.epochs import Epoch, EpochRole, EpochTable, WaveformType
from sanpy2.schema import DetectionCoverage, Model, field_info


if TYPE_CHECKING:
    from pandas import DataFrame
    from sanpy2.native_analysis.run import AnalysisRun, FileResult


class ExperimentalMetadata(Model):
    """User-editable annotations shared by all sweeps of one recording.

    These fields become columns in the collection and every pooled table. The
    NWB loader copies animal_id (from subject_id), species, age, sex, genotype
    and strain as reported. accept starts as True. All other fields start as
    None and are set by the user. SanPy2 never infers a value from a path or
    free text.

    IDs are opaque labels. Within a dataset, identify a slice by animal and
    slice, and a cell by animal, slice and cell. Values may repeat across
    recordings. Condition and treatment label the experimental state.
    """

    animal_id: str | None = field_info("Animal identifier within the dataset.", "Preparation", default=None)
    slice_id: str | None = field_info("Slice identifier within the animal.", "Preparation", default=None)
    cell_id: str | None = field_info("Cell identifier within the slice.", "Preparation", default=None)
    condition: str | None = field_info("User-defined recording group, e.g. baseline.", "Grouping", default=None)
    treatment: str | None = field_info("User-defined recording group, e.g. vehicle.", "Grouping", default=None)

    user_1: str | None = field_info("Experimenter-defined recording label 1, no prescribed meaning.", "Grouping", default=None)
    user_2: str | None = field_info("Experimenter-defined recording label 2, no prescribed meaning.", "Grouping", default=None)
    user_3: str | None = field_info("Experimenter-defined recording label 3, no prescribed meaning.", "Grouping", default=None)
    species: str | None = field_info("Reported subject species, e.g. Mus musculus.", "Preparation", default=None)
    age: str | None = field_info("Age with units, as reported.", "Preparation", default=None)
    sex: str | None = field_info("Reported sex.", "Preparation", default=None)
    genotype: str | None = field_info("Reported genotype.", "Preparation", default=None)
    strain: str | None = field_info("Reported strain.", "Preparation", default=None)
    cell_type: str | None = field_info("Reported cell type.", "Preparation", default=None)
    region: str | None = field_info("Reported anatomical region.", "Preparation", default=None)
    accept: bool = field_info(
        "User decision to use this recording. SanPy2 does not filter on it. Select files yourself before analysis.",
        "Grouping", default=True)


class DandiSource(Model):
    """Identify the DANDI file that a recording came from.

    It lets you trace a recording back to the published Dandiset.
    """

    dandiset_id: str | None = field_info("Dandiset identifier.", "Source", default=None)
    version: str | None = field_info("Known Dandiset version.", "Source", default=None)
    asset_path: str = field_info("Path relative to the Dandiset root.", "Source")
    asset_id: str | None = field_info("Archive asset identifier.", "Source", default=None)



class SourceProvenance(Model, title="Source provenance"):
    """Record which file a recording came from and when SanPy2 read it.

    These values stay with the recording after it is saved in a collection,
    even if the collection or the original file moves.
    """

    locator: str = field_info("Original absolute path or stable URL.", "Source")
    format: str = field_info("Original recording format.", "Source")
    loader_version: str = field_info("Version of the source reader.", "Source")
    dandi: DandiSource | None = field_info("Dandiset association.", "DANDI", default=None)
    nwb_creation_dates: tuple[datetime, ...] = field_info(
        "Original NWB file creation history as decoded by PyNWB.", "NWB Provenance", default=())
    acquired_at: datetime | None = field_info(
        "Unedited acquisition start reported at ingest, with offset if known.", "Source", default=None
    )
    ingested_at: AwareDatetime = field_info(
        "UTC ingest time.", "Ingestion", default_factory=lambda: datetime.now(UTC)
    )
    sanpy2_git_commit: str | None = field_info(
        "SanPy2 commit that read the source, if run from a Git checkout. Local edits are not represented.",
        "Ingestion", default=None)


class AcquisitionMetadata(Model, title="Acquisition metadata"):
    """Describe one recording session independently of the source file.

    Session start is the experiment clock, never the ingestion clock. ABF
    usually supplies local wall time without an offset. A separate timestamp
    reference, when present, is the origin of all sweep offsets.
    """

    session_start_time: datetime | None = field_info("Original session start, possibly local without timezone.", "Timing", default=None)
    timestamps_reference_time: AwareDatetime | None = field_info("Explicit zero of the series clocks.", "NWB Timing", default=None)
    session_description: str | None = field_info("Description of the recording session.", "NWB Session", default=None)
    session_id: str | None = field_info("Laboratory session identifier.", "NWB Session", default=None)
    experimenter: tuple[str, ...] = field_info("Experimenter names.", "NWB Session", default=())
    lab: str | None = field_info("Laboratory.", "NWB Session", default=None)
    institution: str | None = field_info("Institution.", "NWB Session", default=None)
    experiment_description: str | None = field_info("Experimental design.", "NWB Session", default=None)
    protocol: str | None = field_info("Acquisition protocol.", "Acquisition", default=None)
    keywords: tuple[str, ...] = field_info("Session keywords.", "NWB Session", default=())
    related_publications: tuple[str, ...] = field_info("Publication references.", "NWB Session", default=())
    notes: str | None = field_info("Session notes.", "NWB Session", default=None)
    data_collection: str | None = field_info("Data collection methods.", "NWB Session", default=None)
    surgery: str | None = field_info("Surgical procedures.", "NWB Session", default=None)
    slices: str | None = field_info("Slice preparation.", "NWB Session", default=None)
    stimulus_notes: str | None = field_info("Stimulus notes.", "NWB Session", default=None)
    pharmacology: str | None = field_info("Pharmacology notes.", "NWB Session", default=None)
    virus: str | None = field_info("Viral constructs.", "NWB Session", default=None)
    device_name: str | None = field_info("Acquisition device.", "NWB Device", default=None)
    device_description: str | None = field_info("Device description.", "NWB Device", default=None)
    device_serial_number: str | None = field_info("Device serial number.", "NWB Device", default=None)
    device_manufacturer: str | None = field_info("Device manufacturer.", "NWB Device", default=None)
    device_model_name: str | None = field_info("Device model name.", "NWB Device", default=None)
    device_model_number: str | None = field_info("Device model number.", "NWB Device", default=None)
    device_model_description: str | None = field_info("Device model description.", "NWB Device", default=None)
    electrode_slice: str | None = field_info("Reported slice description.", "NWB Electrode", default=None)
    electrode_seal: str | None = field_info("Reported electrode seal.", "NWB Electrode", default=None)
    electrode_filtering: str | None = field_info("Electrode filtering.", "NWB Electrode", default=None)
    electrode_initial_access_resistance: str | None = field_info("Initial access resistance.", "NWB Electrode", default=None)
    electrode_name: str | None = field_info("Recording electrode or channel.", "Acquisition", default=None)
    electrode_description: str | None = field_info("Description of the electrode.", "NWB Electrode", default=None)
    electrode_location: str | None = field_info("Reported electrode location.", "NWB Electrode", default=None)
    electrode_resistance: str | None = field_info("Reported electrode resistance.", "NWB Electrode", default=None)
    subject_description: str | None = field_info("Subject description.", "NWB Subject", default=None)
    date_of_birth: AwareDatetime | None = field_info("Subject birth date.", "NWB Subject", default=None)
    weight: str | None = field_info("Reported subject weight with units.", "NWB Subject", default=None)
    age_reference: str | None = field_info("Reference event for subject age.", "NWB Subject", default=None)


class SweepAcquisition(Model):
    """Keep the timing and amplifier settings reported for one sweep.

    The origin places the sweep within the recording session. Missing values
    mean the source file did not report them. They are used when exporting to
    NWB and do not change measurements.
    """

    origin_s: float | None = field_info("Time of sweep zero from the timestamp reference.", "Timing", "s", default=None)
    izero: bool = field_info("Explicit zero-current clamp mode, independent of command availability.", "Hardware", default=False)
    response_rate_hz: float | None = field_info("Declared regular voltage clock.", "Timing", "Hz", default=None, gt=0)
    command_rate_hz: float | None = field_info("Declared regular command clock.", "Timing", "Hz", default=None, gt=0)
    comments: str | None = field_info("Response comments.", "Session", default=None)
    resolution: float | None = field_info("Voltage resolution (-1 if unknown).", "Hardware", "V", default=None)
    command_comments: str | None = field_info("Command comments.", "Session", default=None)
    command_resolution: float | None = field_info("Current resolution (-1 if unknown).", "Hardware", "A", default=None)
    command_stimulus_description: str | None = field_info("Command stimulus protocol.", "Session", default=None)
    gain: float | None = field_info("Response gain.", "Hardware", default=None)
    bias_current: float | None = field_info("Bias current.", "Hardware", "A", default=None)
    bridge_balance: float | None = field_info("Bridge balance.", "Hardware", "ohm", default=None)
    capacitance_compensation: float | None = field_info("Capacitance compensation.", "Hardware", "F", default=None)
    stimulus_description: str | None = field_info("Applied stimulus.", "Session", default=None)
    description: str | None = field_info("Voltage series description.", "Session", default=None)
    response_name: str | None = field_info("Acquisition series name when available.", "Session", default=None)
    command_name: str | None = field_info("Command series name when available.", "Session", default=None)
    command_description: str | None = field_info("Command series description.", "Session", default=None)
    command_gain: float | None = field_info("Command gain.", "Hardware", default=None)


class NwbCurrentCalibration(Model):
    """Record how the current in an NWB file was converted to pA.

    Some files declare the wrong unit for the stimulus. These fields keep the
    declared values beside the scale SanPy2 used, so the conversion can be
    checked.
    """

    series_name: str
    declared_unit: str
    declared_conversion: float
    declared_offset: float
    scale_to_pa: float
    offset_pa: float
    inferred_raw_pa: bool = False


class LoaderIssue(Model):
    """Explain why a sweep was left out of the analysis when it was loaded.

    The sweep can still be viewed. It has no measurements, and its spike count
    is missing rather than zero.
    """

    code: Literal["truncated_voltage_response"] = "truncated_voltage_response"
    severity: Literal["error"] = "error"
    description: str


class NwbSweepSource(Model):
    """Locate one sweep inside its original NWB file.

    SanPy2 uses these names and sample positions to trace a saved sweep back
    to the source series.
    """

    file_identifier: str
    electrode_id: str
    response_name: str
    response_object_id: str
    response_start_sample: int = Field(ge=0)
    response_sample_count: int = Field(ge=2)
    session_origin_s: float
    intracellular_row_id: int | None = None
    current_calibration: NwbCurrentCalibration | None = None


@dataclass(frozen=True)
class Trace:
    """Hold adjacent samples on an explicit sweep-relative time axis."""

    time_s: NDArray[np.floating]
    values: NDArray[np.floating]

    def __post_init__(self) -> None:
        """Validate shape, finite values, and strictly increasing timestamps."""
        t = np.asarray(self.time_s, dtype=np.float64)
        y = np.asarray(self.values, dtype=np.float64)
        if t.ndim != 1 or t.shape != y.shape or t.size < 2:
            raise ValueError("Trace requires matching one-dimensional arrays with at least two samples")
        if not np.isfinite(t).all() or not np.isfinite(y).all() or np.any(np.diff(t) <= 0):
            raise ValueError("Trace values must be finite and time strictly increasing")
        object.__setattr__(self, "time_s", t)
        object.__setattr__(self, "values", y)

    @property
    def stop_s(self) -> float:
        """Return the exclusive end of the final sample interval."""
        return float(self.time_s[-1] + (self.time_s[-1] - self.time_s[-2]))


    def samples_in_window(self, window_s: tuple[float, float]) -> NDArray[np.floating] | None:
        """Return samples in a half-open time interval, or None outside coverage."""
        start, stop = window_s
        if not self.time_s[0] <= start < stop <= self.stop_s:
            return None
        first, last = self.time_s.searchsorted(window_s)
        return self.values[first:last]


@dataclass(frozen=True)
class Sweep:
    """Hold one voltage response, optional command, and complete epoch coverage."""

    sweep_id: int
    voltage: Trace
    current: Trace | None = None
    epochs: EpochTable = field(default_factory=EpochTable)
    nwb_source: NwbSweepSource | None = None
    acquisition: SweepAcquisition = field(default_factory=SweepAcquisition)

    @property
    def loader_issue(self) -> LoaderIssue | None:
        """Report trimmed NWB responses using the original saved sample span.

        Returns:
            An exclusion reason for a shortened response. Different command
            and voltage sampling rates alone never trigger exclusion.
        """
        source = self.nwb_source
        count = len(self.voltage.values)
        if source is None or count >= source.response_sample_count:
            return None
        return LoaderIssue(description=(
            f"Incomplete voltage response. Retained {count} of {source.response_sample_count} samples."
        ))

    def __post_init__(self) -> None:
        """Fill uncovered voltage intervals while preserving source epoch IDs."""
        next_id = max((row.epoch_id for row in self.epochs.epochs), default=-1) + 1
        start = float(self.voltage.time_s[0])
        stop = self.voltage.stop_s
        cursor = start
        completed = []
        for epoch in self.epochs.epochs:
            if epoch.start_s < start:
                raise ValueError("Epoch starts before the voltage time axis")
            # Session-clock roundoff must not rewrite the saved final boundary
            # or create a sub-picosecond gap at the end of a sweep.
            if epoch is self.epochs.epochs[-1] and np.isclose(epoch.stop_s, stop, atol=1e-12, rtol=0):
                stop = epoch.stop_s
            if epoch.stop_s > stop:
                raise ValueError("Epoch ends after the voltage time axis")
            if cursor < epoch.start_s:
                completed.append(Epoch(epoch_id=next_id, start_s=cursor, stop_s=epoch.start_s,
                                       waveform_type=WaveformType.UNKNOWN, generated=True))
                next_id += 1
            completed.append(epoch)
            cursor = epoch.stop_s
        if cursor < stop:
            completed.append(Epoch(epoch_id=next_id, start_s=cursor, stop_s=stop,
                                   waveform_type=WaveformType.UNKNOWN, generated=True))
        object.__setattr__(self, "epochs", EpochTable(epochs=tuple(completed)))


def detection_coverage(successful: int | None, failed: int | None) -> DetectionCoverage:
    """Describe detection coverage independently of saving and spike count."""
    if successful is None or (successful == 0 and failed == 0):
        return "not_run"
    if not successful:
        return "failed"
    return "partial" if failed else "complete"


# Collection-only defaults in display order. Other columns remain selectable.
_COLLECTION_COLUMNS = {
    "filename": "Filename",
    "sweep_count": "Sweeps",
    "spike_count": "Spikes",
    "animal_id": "Animal ID",
    "age": "Age",
    "sex": "Sex",
    "cell_type": "Cell type",
}


class _RecordingSummary(ExperimentalMetadata):
    """Describe a catalog asset or a resolved recording in a collection table."""

    item_id: str | None = field_info("Stable collection-local recording key.", "Identity", default=None)
    detection_coverage: DetectionCoverage = field_info("Detection coverage across sweeps.", "Analysis", default="not_run")
    filename: str | None = field_info("Original file name.", "Source", default=None)
    source: str = field_info("Original path or URL retained for provenance.", "Source", gui_visible_by_default=False)
    format: str = field_info("Source file format.", "Source")
    electrode_id: str | None = field_info("NWB electrode identifier.", "Source", default=None)
    dandiset_id: str | None = field_info("Dandiset identifier.", "Source", default=None)
    dandiset_version: str | None = field_info("Dandiset version.", "Source", default=None)
    sweep_count: int | None = field_info("Number of sweeps in a resolved recording.", "Recording", default=None)
    spike_count: int | None = field_info("Total spikes, null when no sweep completed detection.", "Analysis", default=None)
    detection_success_count: int | None = field_info("Sweeps with successful spike detection, including zero spikes.", "Analysis", default=None, ge=0)
    detection_failure_count: int | None = field_info("Sweeps where spike detection failed.", "Analysis", default=None, ge=0)
    detection_excluded_count: int | None = field_info("Sweeps excluded by the loader.", "Analysis", default=None, ge=0)

    @classmethod
    def collection_schema(cls, visibility: dict[str, bool]) -> dict:
        """Apply catalog presentation to a fresh schema in CSV field order.

        Args:
            visibility: Per-collection overrides keyed by field name.

        Returns:
            JSON schema with display titles, order and default visibility.
        """
        schema = cls.model_json_schema()
        columns = schema["properties"]
        for key, field in columns.items():
            field["gui_visible_by_default"] = visibility.get(key, key in _COLLECTION_COLUMNS)
        for order, (key, title) in enumerate(_COLLECTION_COLUMNS.items()):
            columns[key].update(title=title, gui_order=order)
        return schema



class SavedRecordingRow(_RecordingSummary):
    """Describe one recording in a saved collection.

    These are the rows of the collection table that a viewer lists first.
    Each row holds the recording's labels and a summary of its selected
    analysis, if it has one. The discovery path leads to the saved recording.
    """

    recording_id: str = field_info("Unique recording in this collection.", "Source",
                                   gui_visible_by_default=False, min_length=1, pattern=r"\S")
    run_id: str | None = field_info("Selected run, null for an unanalyzed recording.", "Analysis",
                             gui_visible_by_default=False, min_length=1, pattern=r"\S")
    discovery_path: str = field_info(
        "Recording index relative to the collection index.", "Source",
        gui_visible_by_default=False, pattern=r"^([a-zA-Z0-9_-][a-zA-Z0-9._-]*/)+sanpy2\.json$")

    @model_validator(mode="after")
    def _check_selection(self) -> "SavedRecordingRow":
        if self.detection_coverage != detection_coverage(self.detection_success_count, self.detection_failure_count):
            raise ValueError("Detection coverage disagrees with sweep counts")
        counts = (self.detection_success_count, self.detection_failure_count, self.detection_excluded_count)
        if self.run_id is None:
            if self.spike_count is not None or any(v is not None for v in counts):
                raise ValueError("Analysis summary requires a selected run")
        elif (None in counts or (self.detection_success_count == 0) != (self.spike_count is None)
              or (self.sweep_count is not None and sum(counts) > self.sweep_count)):
            raise ValueError("Selected run has inconsistent sweep or spike counts")
        return self

    @classmethod
    def from_row(cls, row: RecordingRow, path: str) -> SavedRecordingRow:
        """Validate a resolved summary before publishing or refreshing its link."""
        return cls(**row.model_dump(exclude={"selection_key", "discovery_path"}), discovery_path=path)


class RecordingRow(_RecordingSummary):
    """Describe one recording in a folder or Dandiset before it is saved.

    These are the rows returned by RecordingCollection.get_collection_df().
    Some values stay empty until the recording is opened or analyzed.
    """

    discovery_path: str | None = field_info(
        "Relative path to the saved recording discovery JSON.", "Source", default=None, gui_visible_by_default=False)
    selection_key: str | None = field_info("Catalog selection identifier.", "Source", default=None, gui_visible_by_default=False)
    recording_id: str | None = field_info("Loaded recording identifier.", "Source", default=None, gui_visible_by_default=False)
    run_id: str | None = field_info("Selected analysis run.", "Analysis", default=None, gui_visible_by_default=False)

    @classmethod
    def _resolved(cls, recording_id: str, source: SourceProvenance, metadata: ExperimentalMetadata,
                  sweep_count: int, electrode_id: str | None, run_id: str | None,
                  summary: FileResult | None) -> "RecordingRow":
        """Use one projection for live recordings and waveform-free native reads."""
        if summary is not None and summary.recording_id != recording_id:
            raise ValueError("Analysis run belongs to another recording")
        dandi = source.dandi
        return cls(
            **metadata.model_dump(),
            filename=PurePosixPath(dandi.asset_path if dandi else source.locator).name,
            source=source.locator, format=source.format, recording_id=recording_id,
            electrode_id=electrode_id, sweep_count=sweep_count,
            dandiset_id=dandi.dandiset_id if dandi else None,
            dandiset_version=dandi.version if dandi else None,
            detection_coverage=detection_coverage(summary.detection_success_count, summary.detection_failure_count) if summary else "not_run",
            run_id=run_id, spike_count=summary.spike_count if summary else None,
            detection_success_count=summary.detection_success_count if summary else None,
            detection_failure_count=summary.detection_failure_count if summary else None,
            detection_excluded_count=summary.detection_excluded_count if summary else None,
        )


@dataclass(frozen=True)
class Recording:
    """Group independently sized sweeps with metadata and original provenance."""

    source: SourceProvenance
    sweeps: tuple[Sweep, ...]
    metadata: ExperimentalMetadata = field(default_factory=ExperimentalMetadata)
    recording_id: str = field(default_factory=lambda: str(uuid4()))
    acquisition: AcquisitionMetadata = field(default_factory=AcquisitionMetadata)

    def __post_init__(self) -> None:
        """Require at least one sweep and unique sweep identifiers."""
        if not self.sweeps or len({s.sweep_id for s in self.sweeps}) != len(self.sweeps):
            raise ValueError("Recording requires nonempty, uniquely identified sweeps")

    def get_sweep(self, sweep_id: int) -> Sweep:
        """Return a sweep by source identifier, independent of tuple position.

        Args:
            sweep_id: Identifier assigned by the recording source.

        Returns:
            The existing sweep, sharing its original arrays.

        Raises:
            KeyError: The recording has no sweep with this identifier.
        """
        for sweep in self.sweeps:
            if sweep.sweep_id == sweep_id:
                return sweep
        raise KeyError(sweep_id)

    def __str__(self) -> str:
        """Summarize the source and sweep count without displaying arrays."""
        row = self.to_row()
        electrode = f", electrode {row.electrode_id}" if row.electrode_id else ""
        return f"{row.source} ({row.sweep_count} sweeps{electrode})"

    def update_acquisition(self, **changes: object) -> "Recording":
        """Return a copy with validated session edits, preserving source provenance.

        Args:
            **changes: AcquisitionMetadata fields, such as session_start_time.

        Returns:
            A recording sharing the original sweeps and identity.
        """
        acquisition = AcquisitionMetadata.model_validate({**self.acquisition.model_dump(), **changes})
        return replace(self, acquisition=acquisition)

    def update_metadata(self, **changes: str | bool | None) -> "Recording":
        """Return a recording with validated annotation edits and the same ID.

        Args:
            **changes: ExperimentalMetadata fields to replace. None clears a field.

        Returns:
            A new recording sharing the original sweeps and source.

        Raises:
            ValueError: A field name or value is invalid.
        """
        metadata = ExperimentalMetadata.model_validate({**self.metadata.model_dump(), **changes})
        return replace(self, metadata=metadata)

    def epoch_table(self, *, role: str | list[str] | None = None) -> DataFrame:
        """Inspect assigned epochs in sweep and time order without inferring roles.

        Args:
            role: One role, a list of roles, or None for all epochs.

        Raises:
            ValueError: Unrecognized role.

        Returns:
            A new nullable DataFrame with every epoch, including baselines
            and unknowns. For stim and seal_test, delta_current_pa is the
            command minus the immediately preceding baseline command. It is
            null without a known reference, and zero for an aligned flat
            stimulus. Epoch IDs are local to their sweep.
        """
        import pandas as pd

        from sanpy2.tables import model_frame

        requested = [role] if isinstance(role, str) else role
        roles = None if requested is None else {EpochRole(r) for r in requested}
        rows, ids, changes = [], [], []
        for sweep in self.sweeps:
            prior = None
            for epoch in sweep.epochs.epochs:
                change = None
                if (epoch.role in (EpochRole.STIM, EpochRole.SEAL_TEST)
                        and prior is not None and prior.role == EpochRole.BASELINE
                        and prior.command_level_pa is not None and epoch.command_level_pa is not None):
                    change = epoch.command_level_pa - prior.command_level_pa
                if roles is None or epoch.role in roles:
                    rows.append(epoch)
                    ids.append(sweep.sweep_id)
                    changes.append(change)
                prior = epoch
        frame = model_frame(Epoch, rows)
        frame.insert(0, "sweep_id", pd.array(ids, dtype="Int64"))
        frame["delta_current_pa"] = pd.array(changes, dtype="Float64")
        return frame

    def to_row(self, *, run: AnalysisRun | None = None) -> RecordingRow:
        """Summarize this recording and optionally an explicitly selected run."""
        source = self.sweeps[0].nwb_source
        return RecordingRow._resolved(
            self.recording_id, self.source, self.metadata, len(self.sweeps),
            source.electrode_id if source else None, run.run_id if run else None, run.file if run else None,
        )
