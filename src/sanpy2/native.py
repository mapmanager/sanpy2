"""Read and write provisional SanPy2 Zarr v3 stores and typed CSV results."""

from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from uuid import UUID
from typing import Literal

import zarr

from sanpy2.schema import Model
from sanpy2._storage import _csv_read, _csv_write, _write_schemas
from sanpy2.discovery import DEFAULT_WAVEFORM_BACKEND, ArrayLink, NwbWaveformLink, RecordingIndex, RunIndex, SweepIndex, TableLink, WaveformBackend, _publish_index
from sanpy2.epochs import EpochRole, EpochTable
from sanpy2.native_analysis.run import AnalysisRun, RunMetadata, AnalysisProvenance
from sanpy2.native_analysis.settings import AnalysisSettings
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.tables import ROW_MODELS, analysis_rows, restore_run
from sanpy2.recording import (
    AcquisitionMetadata, ExperimentalMetadata, NwbSweepSource, Recording, RecordingRow,
    SourceProvenance, Sweep, SweepAcquisition, Trace,
)

_LAYOUT_VERSION = 2
_RESULT_VERSION = 15


class RecordingMetadata(Model):
    """Full recording-level metadata, independent of sweep and analysis data."""

    acquisition: AcquisitionMetadata
    source: SourceProvenance
    experimental_metadata: ExperimentalMetadata


class _NativeAttributes(RunMetadata):
    """Native snapshot metadata stored separately from typed result rows."""

    engine: Literal["native"]
    results_schema_version: int
    schemas: dict[str, str]


_NATIVE_SCHEMAS = {
    "analysis_run": AnalysisRun,
    "run_attributes": _NativeAttributes,
    "analysis_settings": AnalysisSettings,
    "analysis_provenance": AnalysisProvenance,
    "detection_parameters": DetectionParameters,
    **ROW_MODELS,
}


def _id(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError(f"Noncanonical identifier: {value}")
    return value


_RECORDING_SCHEMAS = {
    "recording_index": RecordingIndex,
    "source": SourceProvenance,
    "acquisition": AcquisitionMetadata,
    "sweep_acquisition": SweepAcquisition,
    "experimental_metadata": ExperimentalMetadata,
    "epochs": EpochTable,
    "nwb_source": NwbSweepSource,
    "nwb_waveforms": NwbWaveformLink,
}
_ARRAY_UNITS = {"voltage_time_s": "s", "voltage_mv": "mV", "current_time_s": "s", "current_pa": "pA"}


def _publish_recording(path: Path, root: zarr.Group) -> None:
    """Index metadata and paths without reading any waveform samples."""
    _write_schemas(path / "sanpy2" / "schemas" / "recording", _RECORDING_SCHEMAS)
    sweeps = []
    for sweep_id in root.attrs["sweep_ids"]:
        group_path = f"sanpy2/recording/sweeps/{sweep_id}"
        group = root[group_path]
        sweeps.append(SweepIndex(
            sweep_id=sweep_id, attributes_path=f"{group_path}/zarr.json",
            arrays={name: ArrayLink(path=f"{group_path}/{name}", units=unit)
                    for name, unit in _ARRAY_UNITS.items() if name in group},
        ))
    runs = []
    for run_id in root.attrs["run_ids"]:
        group_path = f"sanpy2/analysis/runs/{_id(run_id)}"
        attrs = NativeStore._run_group(root, run_id).attrs
        schemas = attrs["schemas"]
        runs.append(RunIndex(
            run_id=run_id, results_schema_version=attrs["results_schema_version"],
            attributes_path=f"{group_path}/zarr.json", schema_paths=schemas,
            tables={name: TableLink(path=f"{group_path}/tables/{name}.csv", schema_path=schemas[name])
                    for name in ROW_MODELS},
        ))
    _publish_index(path, RecordingIndex(
        waveform_backend=root.attrs["waveform_backend"],
        nwb_path="recording.nwb" if root.attrs["waveform_backend"] == "nwb" else None,
        nwb_identifier=root.attrs["nwb_identifier"],
        recording_id=root.attrs["recording_id"], sweeps=tuple(sweeps), runs=tuple(runs),
        schema_paths={key: f"sanpy2/schemas/recording/{key}.json" for key in _RECORDING_SCHEMAS},
    ))


class NativeStore:
    """Save one Recording and its AnalysisRuns, and open them again.

    ```python
    store = NativeStore("my-recording.zarr")
    store.create(recording)
    store.append_run(run)
    ```

    Open it later with the same path:

    ```python
    store = NativeStore("my-recording.zarr")
    recording = store.read_recording()
    run = store.read_run(store.run_ids()[-1])
    ```

    To save several recordings together, use
    [RecordingCollection][sanpy2.collection.RecordingCollection].

    Args:
        path: Folder of the saved recording.
    """

    def __init__(self, path: Path) -> None:
        """Bind the store to a local filesystem path."""
        self.path = Path(path)

    def create(self, recording: Recording, *, waveform_backend: WaveformBackend = DEFAULT_WAVEFORM_BACKEND) -> None:
        """Save a recording to a new folder, without analysis.

        Args:
            recording: Recording to save.
            waveform_backend: File format for the voltage and current. Choose one:

                - `"nwb"` (default): [Neurodata Without Borders](https://www.nwb.org),
                  a standard format that other software can open.
                - `"zarr"`: SanPy2's own format, which stores the samples as
                  [Zarr](https://zarr.dev) arrays.

        Raises:
            FileExistsError: The folder already exists.
            ValueError: The format is unknown, or NWB was chosen for a recording
                without an acquisition time.

        Note:
            NWB requires the time the recording was acquired. Use `"zarr"` for a
            recording that does not have one.
        """
        if waveform_backend not in ("zarr", "nwb"):
            raise ValueError("Expected zarr or nwb waveform backend")
        if self.path.exists():
            raise FileExistsError(self.path)
        with TemporaryDirectory(dir=self.path.parent) as tmp:
            stage = Path(tmp) / "recording"
            root = zarr.open_group(str(stage), mode="w", zarr_format=3)
            payload = root.create_group("sanpy2")
            nwb_identifier = None
            if waveform_backend == "nwb":
                from sanpy2.exporters.nwb import _write_nwb

                nwb_identifier, links = _write_nwb(recording, stage / "recording.nwb")
            data = payload.create_group("recording")
            metadata = RecordingMetadata(acquisition=recording.acquisition, source=recording.source,
                                         experimental_metadata=recording.metadata)
            data.attrs.update(metadata.model_dump(mode="json"))
            sweeps = data.create_group("sweeps")
            for sweep in recording.sweeps:
                group = sweeps.create_group(str(sweep.sweep_id))
                group.attrs["sweep_acquisition"] = sweep.acquisition.model_dump(mode="json")
                group.attrs["epochs"] = sweep.epochs.model_dump(mode="json")
                if sweep.nwb_source is not None:
                    group.attrs["nwb_source"] = sweep.nwb_source.model_dump(mode="json")
                if waveform_backend == "nwb":
                    group.attrs["nwb_waveforms"] = links[sweep.sweep_id].model_dump(mode="json")
                    continue
                traces = {"voltage_time_s": sweep.voltage.time_s, "voltage_mv": sweep.voltage.values}
                if sweep.current is not None:
                    traces.update(current_time_s=sweep.current.time_s, current_pa=sweep.current.values)
                for name, values in traces.items():
                    group.create_array(name, data=values, compressors=None, dimension_names=("sample",))
            payload.create_group("analysis").create_group("runs")
            root.attrs.update({
                "waveform_backend": waveform_backend, "nwb_identifier": nwb_identifier,
                "format": "sanpy2", "layout_version": _LAYOUT_VERSION,
                "recording_id": _id(recording.recording_id),
                "sweep_ids": [s.sweep_id for s in recording.sweeps], "run_ids": [],
            })
            _publish_recording(stage, root)
            stage.rename(self.path)

    def _root(self, mode: str = "r"):
        root = zarr.open_group(str(self.path), mode=mode, use_consolidated=False)
        if root.attrs.get("format") != "sanpy2" or root.attrs.get("layout_version") != _LAYOUT_VERSION:
            raise ValueError("Unsupported SanPy2 native layout")
        return root

    @staticmethod
    def _run_group(root: zarr.Group, run_id: str) -> zarr.Group:
        if _id(run_id) not in root.attrs["run_ids"]:
            raise KeyError(run_id)
        group = root["sanpy2/analysis"]["runs"][run_id]
        version = group.attrs.get("results_schema_version")
        if group.attrs.get("engine") != "native" or version != _RESULT_VERSION:
            raise ValueError(f"Unsupported results schema {version!r}. Regenerate the analysis with SanPy2.")
        if group.attrs["run_id"] != run_id:
            raise ValueError("Run ID disagrees with its store path")
        return group

    def read_epochs(self) -> dict[int, EpochTable]:
        """Read only sweep epoch annotations, without loading signal arrays."""
        root = self._root()
        groups = root["sanpy2/recording/sweeps"]
        return {i: EpochTable.model_validate(groups[str(i)].attrs["epochs"]) for i in root.attrs["sweep_ids"]}

    def read_recording_metadata(self) -> RecordingMetadata:
        """Read all three metadata sections without opening sweeps or NWB files.

        Returns:
            Validated recording attributes with the native section names.

        Raises:
            ValueError: The layout or metadata is invalid.
            KeyError: A required group or metadata section is missing.
        """
        return self._recording_metadata(self._root()["sanpy2/recording"])

    @staticmethod
    def _recording_metadata(group: zarr.Group) -> RecordingMetadata:
        """Extract only recording-level sections from an already open group."""
        return RecordingMetadata.model_validate({key: group.attrs[key] for key in RecordingMetadata.model_fields})

    def read_metadata(self, *, run_id: str | None = None) -> RecordingRow:
        """Read metadata and optionally one published file result without waveforms."""
        root = self._root()
        data = root["sanpy2/recording"]
        source = SourceProvenance.model_validate(data.attrs["source"])
        sweep_ids = root.attrs["sweep_ids"]
        first = data["sweeps"][str(sweep_ids[0])].attrs.get("nwb_source")
        summary = None
        if run_id is not None:
            group = self._run_group(root, run_id)
            table = self.path / "sanpy2" / "analysis" / "runs" / run_id / "tables" / "file.csv"
            summary, = _csv_read(table, ROW_MODELS["file"])
            if summary.run_id != run_id:
                raise ValueError("Mismatched summary run ID")
        return RecordingRow._resolved(
            _id(root.attrs["recording_id"]), source,
            ExperimentalMetadata.model_validate(data.attrs["experimental_metadata"]),
            len(sweep_ids), first["electrode_id"] if first else None, run_id, summary,
        )

    def update_metadata(self, metadata: ExperimentalMetadata | None = None, **changes: str | bool | None) -> ExperimentalMetadata:
        """Set experimental metadata of the saved recording.

        Args:
            metadata: A complete ExperimentalMetadata that replaces the existing
                one. Use this or changes, not both.
            **changes: Fields of
                [ExperimentalMetadata][sanpy2.recording.ExperimentalMetadata] to set, such
                as condition. Use None to clear a field.

        Returns:
            All experimental metadata of the recording.

        Raises:
            ValueError: ExperimentalMetadata has no such field, or the value is
                invalid.

        Note:
            The change is written to disk immediately. A recording you have already
            opened keeps its old values until you read it again.
        """
        data = self._root("r+")["sanpy2/recording"]
        if metadata is not None and changes:
            raise ValueError("Supply complete metadata or individual fields")
        values = metadata.model_dump() if metadata is not None else {**data.attrs["experimental_metadata"], **changes}
        metadata = ExperimentalMetadata.model_validate(values)
        data.attrs["experimental_metadata"] = metadata.model_dump(mode="json")
        return metadata

    def read_recording(self) -> Recording:
        """Open the saved recording, including its voltage and current.

        Returns:
            The recording, as it was saved and with any later metadata changes.

        Raises:
            ValueError: The folder was made by an incompatible version of SanPy2, or
                is damaged.
        """
        root = self._root()
        data = root["sanpy2/recording"]
        waveforms = {}
        backend = root.attrs["waveform_backend"]
        if backend == "nwb":
            from sanpy2.loaders.nwb import NwbLoader

            loaded = NwbLoader().open(self.path / "recording.nwb")
            if (loaded.sweeps[0].nwb_source.file_identifier != root.attrs["nwb_identifier"]
                    or [s.sweep_id for s in loaded.sweeps] != root.attrs["sweep_ids"]):
                raise ValueError("NWB identifier or sweep IDs disagree with native store")
            waveforms = {s.sweep_id: s for s in loaded.sweeps}
        elif backend != "zarr":
            raise ValueError("Unsupported waveform backend")
        sweeps = []
        for sweep_id in root.attrs["sweep_ids"]:
            group = data["sweeps"][str(int(sweep_id))]
            if backend == "nwb":
                if "nwb_waveforms" not in group.attrs:
                    raise ValueError("Missing nwb_waveforms. Regenerate the NWB-backed collection.")
                link = NwbWaveformLink.model_validate(group.attrs["nwb_waveforms"])
                exported = waveforms[sweep_id]
                voltage, current = exported.voltage, exported.current
                if (link.response.name != exported.acquisition.response_name
                        or link.response.sample_count != len(voltage.values)
                        or (link.command is None) != (current is None)
                        or (link.command is not None and current is not None and (
                            link.command.name != exported.acquisition.command_name
                            or link.command.sample_count != len(current.values)))):
                    raise ValueError(f"NWB waveform reference mismatch for sweep {sweep_id}")
            else:
                voltage = Trace(group["voltage_time_s"][:], group["voltage_mv"][:])
                current = None
                if "current_pa" in group or "current_time_s" in group:
                    current = Trace(group["current_time_s"][:], group["current_pa"][:])
            source = group.attrs.get("nwb_source")
            sweeps.append(Sweep(
                sweep_id, voltage, current, EpochTable.model_validate(group.attrs["epochs"]),
                NwbSweepSource.model_validate(source) if source is not None else None,
                SweepAcquisition.model_validate(group.attrs["sweep_acquisition"]),
            ))
        metadata = self._recording_metadata(data)
        return Recording(
            acquisition=metadata.acquisition, source=metadata.source, sweeps=tuple(sweeps),
            metadata=metadata.experimental_metadata,
            recording_id=_id(root.attrs["recording_id"]),
        )

    def run_ids(self) -> tuple[str, ...]:
        """List the run_id of every saved AnalysisRun, oldest first.

        Returns:
            One run_id for each AnalysisRun. It is empty if there are none.
        """
        return tuple(self._root().attrs["run_ids"])

    def append_run(self, run: AnalysisRun) -> None:
        """Save an AnalysisRun of the recording.

        Earlier AnalysisRuns are kept, so you can save several and compare them.

        Args:
            run: AnalysisRun to save.

        Raises:
            FileExistsError: This AnalysisRun is already saved.
            ValueError: The AnalysisRun belongs to another recording.
        """
        if not isinstance(run, AnalysisRun):
            raise TypeError("Expected a native AnalysisRun")
        root = self._root("r+")
        run_id = _id(run.run_id)
        if run.file.recording_id != root.attrs["recording_id"]:
            raise ValueError("Analysis run belongs to another recording")
        run_ids = root.attrs["run_ids"]
        if run_id in run_ids:
            raise FileExistsError(run_id)
        destination = self.path / "sanpy2" / "analysis" / "runs" / run_id
        if destination.exists():
            raise FileExistsError(destination)
        # Publication indexes every run. Check existing schemas before writing.
        for previous in run_ids:
            self._run_group(root, previous)
        self._validate_links(root, run)
        rows = analysis_rows(run)
        directory = f"sanpy2/schemas/v{_RESULT_VERSION}/native"
        _write_schemas(self.path / directory, _NATIVE_SCHEMAS)
        with TemporaryDirectory(dir=self.path.parent) as tmp:
            stage = Path(tmp) / run_id
            group = zarr.open_group(str(stage), mode="w", zarr_format=3)
            attrs = _NativeAttributes(
                **run.model_dump(exclude=set(rows)), engine="native",
                results_schema_version=_RESULT_VERSION,
                schemas={name: f"{directory}/{name}.json" for name in _NATIVE_SCHEMAS},
            )
            group.attrs.update(attrs.model_dump(mode="json"))
            tables = stage / "tables"
            tables.mkdir()
            for name, model in ROW_MODELS.items():
                _csv_write(tables / f"{name}.csv", model, rows[name])
            stage.rename(destination)
            try:
                root.attrs["run_ids"] = [*run_ids, run_id]
                _publish_recording(self.path, root)
            except Exception:
                root.attrs["run_ids"] = run_ids
                shutil.rmtree(destination)
                raise

    def clear_analysis(self) -> None:
        """Permanently delete every saved AnalysisRun of the recording.

        The recording and its metadata are kept.
        """
        root = self._root("r+")
        root.attrs["run_ids"] = []
        _publish_recording(self.path, root)
        for path in (self.path / "sanpy2" / "analysis" / "runs").iterdir():
            if path.is_dir():
                shutil.rmtree(path)

    def read_run(self, run_id: str) -> AnalysisRun:
        """Read one saved AnalysisRun.

        Args:
            run_id: The run_id of the AnalysisRun, from run_ids().

        Returns:
            The AnalysisRun. Its settings field holds the AnalysisSettings that were
            used.

        Raises:
            KeyError: There is no such AnalysisRun.
            ValueError: The results are damaged or were made by an incompatible
                version of SanPy2.
        """
        root = self._root()
        attrs = self._run_group(root, run_id).attrs.asdict()
        attrs.pop("results_schema_version")
        attrs.pop("schemas")
        attrs.pop("engine")
        tables = self.path / "sanpy2" / "analysis" / "runs" / run_id / "tables"
        outputs = {name: _csv_read(tables / f"{name}.csv", model) for name, model in ROW_MODELS.items()}
        run = restore_run(RunMetadata.model_validate(attrs), **outputs)
        if run.run_id != run_id or run.file.recording_id != root.attrs["recording_id"]:
            raise ValueError("Run identifiers do not match the native store")
        self._validate_links(root, run)
        return run

    @staticmethod
    def _validate_links(root, run: AnalysisRun) -> None:
        sweep_ids = root.attrs["sweep_ids"]
        results = {row.sweep_id: row for row in run.sweeps}
        if len(results) != len(run.sweeps) or set(results) != set(sweep_ids):
            raise ValueError("Run must contain one result per recording sweep")
        groups = root["sanpy2/recording"]["sweeps"]
        epochs = {sweep_id: EpochTable.model_validate(groups[str(sweep_id)].attrs["epochs"])
                  for sweep_id in sweep_ids}
        if run.provenance.source != SourceProvenance.model_validate(root["sanpy2/recording"].attrs["source"]):
            raise ValueError("Run source differs from recording")
        if list(results) != list(sweep_ids):
            raise ValueError("Native sweep order differs from recording")
        for sweep in run.sweeps:
            if sweep.fi is not None:
                step = sweep.fi
                pulse = epochs[sweep.sweep_id].epoch_at(step.start_s)
                if pulse is None or (pulse.role, pulse.epoch_id, pulse.start_s, pulse.stop_s) != (
                        EpochRole.STIM, step.epoch_id, step.start_s, step.stop_s):
                    raise ValueError("FI step references an invalid stimulus")
            if sweep.qc is not None and sweep.qc.window_source == "baseline":
                intervals = epochs[sweep.sweep_id].epochs
                for side, epoch in (("pre", intervals[0]), ("post", intervals[-1])):
                    epoch_id = getattr(sweep.qc, f"{side}_epoch_id")
                    start = getattr(sweep.qc, f"{side}_start_s")
                    stop = getattr(sweep.qc, f"{side}_stop_s")
                    if epoch_id is not None and (epoch.epoch_id != epoch_id or epoch.role != EpochRole.BASELINE):
                        raise ValueError("QC references an invalid baseline")
                    if start is not None and (epoch_id is None or stop is None
                                              or not epoch.start_s <= start < stop <= epoch.stop_s):
                        raise ValueError("QC window outside its baseline")
            for result in (sweep.seal_test, sweep.stim_passive):
                if result is None:
                    continue
                pulse = epochs[sweep.sweep_id].epoch_at(result.pulse_start_s)
                if pulse is None or (pulse.role, pulse.epoch_id, pulse.start_s, pulse.stop_s) != (
                        result.role, result.epoch_id, result.pulse_start_s, result.pulse_stop_s):
                    raise ValueError("Passive measurement references an invalid pulse")
            for spike in sweep.spikes or ():
                epoch = epochs[sweep.sweep_id].epoch_at(spike.threshold_s)
                if epoch is None or (epoch.epoch_id, epoch.role) != (spike.epoch_id, spike.epoch_role):
                    raise ValueError("Spike references an invalid onset epoch")
