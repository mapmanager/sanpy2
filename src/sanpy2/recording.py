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
    """Describe the experiment behind one recording, such as its animal and condition.

    Set these fields with update_metadata(). They become columns in the tables
    from get_collection_df() and get_pooled_tables(), so you can group and compare
    recordings by them.

    When you open an NWB file, SanPy2 fills in animal_id, species, age, sex,
    genotype and strain if the file has them. An ABF file has none of these
    fields. SanPy2 never guesses a value from a filename or folder.

    An ID can repeat. Two animals can both have a cell "1", so use animal_id,
    slice_id and cell_id together to identify a cell.
    """

    animal_id: str | None = field_info("Animal the recording came from.", "Preparation", default=None)
    slice_id: str | None = field_info("Tissue slice from that animal.", "Preparation", default=None)
    cell_id: str | None = field_info("Cell in that slice.", "Preparation", default=None)
    condition: str | None = field_info("Experimental condition, such as control or baseline.", "Grouping", default=None)
    treatment: str | None = field_info("Treatment given, such as vehicle or a drug.", "Grouping", default=None)

    user_1: str | None = field_info("For anything the other fields do not cover. You decide what it means.", "Grouping", default=None)
    user_2: str | None = field_info("A second field for your own use.", "Grouping", default=None)
    user_3: str | None = field_info("A third field for your own use.", "Grouping", default=None)
    species: str | None = field_info("Species of the animal, such as Mus musculus.", "Preparation", default=None)
    age: str | None = field_info("Age of the animal, including units.", "Preparation", default=None)
    sex: str | None = field_info("Sex of the animal.", "Preparation", default=None)
    genotype: str | None = field_info("Genotype of the animal.", "Preparation", default=None)
    strain: str | None = field_info("Strain of the animal.", "Preparation", default=None)
    cell_type: str | None = field_info("Type of cell, such as pyramidal.", "Preparation", default=None)
    region: str | None = field_info("Anatomical region the cell came from.", "Preparation", default=None)
    accept: bool = field_info(
        "Whether you want to use this recording. SanPy2 stores your choice but analyzes the recording either way.",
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
    """Describe how a recording was acquired, such as its session_start_time, lab and device.

    SanPy2 fills in the fields the file reports and includes them when you export
    to NWB. Change them with Recording.update_acquisition(). Animal, cell and
    condition belong in
    [ExperimentalMetadata][sanpy2.recording.ExperimentalMetadata].

    Note:
        An ABF file often gives a time without a time zone. Before you export,
        set session_start_time with the time zone of the lab that recorded it.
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
    """Explain why a sweep was excluded from analysis when it was loaded.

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
    """The samples of one voltage or current signal.

    Attributes:
        time_s: Time of each sample in seconds, from the start of the sweep.
        values: Value of each sample, in mV for voltage and pA for current.

    Note:
        Voltage and current can have different sampling rates, so plot each
        against its own time_s.
    """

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
    """One sweep of a recording, with its voltage and current.

    Attributes:
        sweep_id: ID of the sweep within the recording.
        voltage: The recorded voltage, as a Trace in mV.
        current: The command current, as a Trace in pA, or None if the file does
            not include it.
        epochs: The epochs of the sweep, as an EpochTable.
        loader_issue: A LoaderIssue if the sweep is excluded from analysis, or None.
            This happens when an NWB file holds an incomplete voltage response.
        acquisition: SweepAcquisition metadata, such as the sampling rate and bridge
            balance.
    """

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

    item_id: str | None = field_info("Key that joins the tables of one collection. It can change when files are added.", "Identity", default=None)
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
    Each row holds the recording's ExperimentalMetadata and a summary of its selected
    AnalysisRun, if it has one. The discovery path leads to the saved recording.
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
        return cls(**row.model_dump(exclude={"discovery_path"}), discovery_path=path)


class RecordingRow(_RecordingSummary):
    """Describe one recording in a folder or Dandiset before it is saved.

    These are the rows returned by RecordingCollection.get_collection_df().
    Some values stay empty until the recording is opened or analyzed.
    """

    discovery_path: str | None = field_info(
        "Relative path to the saved recording discovery JSON.", "Source", default=None, gui_visible_by_default=False)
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
    """One recording from one cell, with all of its sweeps.

    Open a recording with load_recording(), then get a sweep and its voltage:

    ```python
    recording = load_recording("my-recording.abf")
    sweep = recording.get_sweep(0)
    sweep.voltage.time_s, sweep.voltage.values
    ```

    Attributes:
        sweeps: The sweeps, in the order they were recorded.
        metadata: Experimental metadata, as
            [ExperimentalMetadata][sanpy2.recording.ExperimentalMetadata].
        acquisition: Acquisition metadata, as
            [AcquisitionMetadata][sanpy2.recording.AcquisitionMetadata].
        source: SourceProvenance, which gives the original file and when SanPy2 opened
            it.
        recording_id: Identifier that SanPy2 creates when it opens the file.

    Note:
        A recording never changes. The update methods return a changed copy, so
        keep the value they return.
    """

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
        """Get one sweep by its ID.

        Args:
            sweep_id: ID of the sweep, as in the sweep_id column of the results
                tables. IDs do not always start at 0 or follow in order.

        Returns:
            The sweep.

        Raises:
            KeyError: The recording has no such sweep.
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
        """Set acquisition metadata, such as the session_start_time or lab.

        ```python
        recording = recording.update_acquisition(lab="Example lab")
        ```

        Args:
            **changes: Fields of
                [AcquisitionMetadata][sanpy2.recording.AcquisitionMetadata] to set, such
                as session_start_time.

        Returns:
            A copy of the recording with the new values.

        Raises:
            ValueError: AcquisitionMetadata has no such field, or the value is
                invalid.
        """
        acquisition = AcquisitionMetadata.model_validate({**self.acquisition.model_dump(), **changes})
        return replace(self, acquisition=acquisition)

    def update_metadata(self, **changes: str | bool | None) -> "Recording":
        """Set experimental metadata, such as the condition or cell type.

        ```python
        recording = recording.update_metadata(condition="control")
        ```

        Args:
            **changes: Fields of
                [ExperimentalMetadata][sanpy2.recording.ExperimentalMetadata] to set. Use
                None to clear a field.

        Returns:
            A copy of the recording with the new values.

        Raises:
            ValueError: ExperimentalMetadata has no such field, or the value is
                invalid.
        """
        metadata = ExperimentalMetadata.model_validate({**self.metadata.model_dump(), **changes})
        return replace(self, metadata=metadata)

    def epoch_table(self, *, role: str | list[str] | None = None) -> DataFrame:
        """List the epochs of every sweep.

        Use this to check that SanPy2 found the right baseline, seal test and
        stimulus before you analyze the recording.

        ```python
        recording.epoch_table(role="stim")
        ```

        Args:
            role: Which epochs to list, as one
                [EpochRole][sanpy2.epochs.EpochRole] or a list of them. The default
                lists all epochs.

        Returns:
            A table with one row per epoch. Besides the fields of Epoch, it has
            delta_current_pa, the change in current from the baseline just before a
            stimulus or seal test.

        Raises:
            ValueError: The role is unknown.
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
