"""Self-describing entry points for local stores and static HTTP clients.

Paths are relative to the document that declares them. A CSV schema describes
one decoded row. Zarr v3 supplies the physical dtype, shape and chunk encoding.
"""

from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from pydantic import Field

from sanpy2.schema import DetectionCoverage, Model, field_info


WaveformBackend = Literal["zarr", "nwb"]
DEFAULT_WAVEFORM_BACKEND: WaveformBackend = "nwb"


class BatchReportRow(Model):
    """Report what happened to one recording when a folder was analyzed.

    Every recording gets a row, including those that could not be opened, so
    use this table to find failures. The batch status says whether the job
    finished. The detection counts say how many sweeps were measured.
    """

    detection_coverage: DetectionCoverage = field_info("Detection coverage independent of storage.", "Analysis")
    entry: str = field_info("Entry of the recording in its RecordingCollection.", "Source")
    source: str | None = field_info("Original path or URL when known.", "Source")
    group_index: int | None = field_info("Zero-based group within the source.", "Source")
    batch_status: Literal["analyzed", "saved", "failed"] = field_info(
        "Execution outcome independent of spike detection coverage.", "Batch")
    output_path: str | None = field_info("Relative store directory when published.", "Batch")
    recording_id: str | None = field_info("Recording ID, available before saving.", "Identity", gui_visible_by_default=False)
    run_id: str | None = field_info("Run created by this job.", "Identity", gui_visible_by_default=False)
    detection_success_count: int | None = field_info("Sweeps with successful spike detection, including zero spikes.", "Analysis", ge=0)
    detection_failure_count: int | None = field_info("Sweeps where spike detection failed.", "Analysis", ge=0)
    detection_excluded_count: int | None = field_info("Sweeps excluded by the loader.", "Analysis", ge=0)
    spike_count: int | None = field_info("Total for successful sweeps, null if none succeeded.", "Analysis")
    error: str | None = field_info("Batch execution failure. Detection diagnostics are in the issues table.", "Batch")


class TableLink(Model):
    """Relative links to a CSV, its row schema and optional NicePool workspace.

    Large pooled tables also have a gzip copy of the same CSV for faster
    downloads. The CSV is always present and remains authoritative.
    """

    path: str
    gzip_path: str | None = None
    schema_path: str
    nicepool_state_path: str | None = None
    nicepool_presets_path: str | None = None


class _Index(Model):
    """Common discovery fields. CSV blank cells encode null."""

    format: Literal["sanpy2"] = "sanpy2"
    layout_version: Literal[2] = 2
    sanpy2_version: str = Field(default_factory=lambda: version("sanpy2"))
    schema_path: str
    csv_null: Literal[""] = ""


type TableName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]


class CollectionIndex(_Index):
    """Describe the sanpy2.json file at the top of a saved collection.

    A viewer reads this file first. It lists every table in the collection and
    where to find it. Table names are restricted because SanPy2 builds file
    paths from them.
    """

    kind: Literal["collection"] = "collection"
    schema_path: str = "sanpy2/schemas/collection_index.json"
    tables: dict[TableName, TableLink]


class NwbSeriesLink(Model):
    """Name one voltage or current series in the saved NWB file.

    The sample count lets a reader confirm that it found the right series.
    """

    name: str = Field(min_length=1)
    sample_count: int = Field(gt=0)


class NwbWaveformLink(Model):
    """Link one sweep to its voltage and current in the saved NWB file.

    The command is empty when the recording has no stimulus current.
    """

    response: NwbSeriesLink
    command: NwbSeriesLink | None


class ArrayLink(Model):
    """Link to one saved signal, such as a sweep's voltage, and give its unit.

    These links are used when waveforms are saved as Zarr arrays.
    """

    path: str
    units: str


class SweepIndex(Model):
    """Locate the saved data for one sweep.

    The arrays are empty when the waveforms are in an NWB file.
    """

    sweep_id: int
    attributes_path: str
    arrays: dict[str, ArrayLink]


class RunIndex(Model):
    """Locate the saved AnalysisSettings and result tables of one AnalysisRun.

    A recording can keep several runs, for example with different AnalysisSettings.
    """

    run_id: str
    results_schema_version: int
    attributes_path: str
    schema_paths: dict[str, str]
    tables: dict[str, TableLink]


class RecordingIndex(_Index):
    """Describe the sanpy2.json file at the top of one saved recording.

    It tells a reader where to find the metadata, the waveforms of every sweep
    and the results of every saved run. The collection table links here.
    """

    kind: Literal["recording"] = "recording"
    schema_path: str = "sanpy2/schemas/recording/recording_index.json"
    recording_id: str
    attributes_path: str = "sanpy2/recording/zarr.json"
    waveform_backend: WaveformBackend
    nwb_path: str | None
    nwb_identifier: str | None
    schema_paths: dict[str, str]
    sweeps: tuple[SweepIndex, ...]
    runs: tuple[RunIndex, ...]


def _publish_index(root: Path, index: _Index) -> None:
    """Replace discovery only after the referenced files are available."""
    with TemporaryDirectory(dir=root.parent) as tmp:
        staged = Path(tmp) / "sanpy2.json"
        staged.write_text(index.model_dump_json(indent=2), encoding="utf-8")
        staged.replace(root / "sanpy2.json")
