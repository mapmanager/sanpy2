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
    """Report one attempted group or a source failure, including unsuccessful jobs."""

    detection_coverage: DetectionCoverage = field_info("Detection coverage independent of storage.", "Analysis")
    entry: str = field_info("Source catalog entry.", "Source")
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
    """Open the collection table for browsing or the batch report for job diagnostics.

    Table names are restricted because SanPy2 builds file paths from them.
    """

    kind: Literal["collection"] = "collection"
    schema_path: str = "sanpy2/schemas/collection_index.json"
    tables: dict[TableName, TableLink]


class NwbSeriesLink(Model):
    """Identify a complete series in the generated recording.nwb."""

    name: str = Field(min_length=1)
    sample_count: int = Field(gt=0)


class NwbWaveformLink(Model):
    """Locate the exported acquisition and optional stimulus for one sweep."""

    response: NwbSeriesLink
    command: NwbSeriesLink | None


class ArrayLink(Model):
    """A one-dimensional Zarr array and its physical unit."""

    path: str
    units: str


class SweepIndex(Model):
    """Locate a sweep's group metadata and available signal arrays."""

    sweep_id: int
    attributes_path: str
    arrays: dict[str, ArrayLink]


class RunIndex(Model):
    """Locate run attributes, settings schemas and result tables."""

    run_id: str
    results_schema_version: int
    attributes_path: str
    schema_paths: dict[str, str]
    tables: dict[str, TableLink]


class RecordingIndex(_Index):
    """Locate recording and sweep attributes, arrays and all published runs."""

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
