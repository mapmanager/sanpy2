"""Work with a group of recordings, before and after saving.

RecordingCollection lists original files. Metadata edits stay in memory.
SavedCollection is a SanPy2 Zarr on disk. Edits are written immediately.

Usual order: open the files, set metadata, save(), then analyze the saved copy.
CollectionAnalyzer can also analyze and save in one step.
"""

import json
from copy import deepcopy
import logging
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from os.path import commonpath
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Protocol, Self


import pandas as pd
import yaml

from sanpy2._collection_writer import collection_row, publish_collection, save_group, write_pools, write_visibility
from sanpy2._filenames import choose_index, find_row, match_filename, row_filenames, short_names
from sanpy2._file_tables import file_table_model, is_file_table, refresh_file_tables, write_file_table
from sanpy2._storage import _csv_read, _csv_write, _write_schemas, compress_pool
from sanpy2.analysis.epoch_inference import infer_epoch_roles
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.analysis.pooling import POOL_MODELS, PooledTables, item_key
from sanpy2.nicepool.layouts import CollectionLayouts, Layout, DefaultLayout, default_presets, layout_path, save_layout
from sanpy2.nicepool.presets import Presets, preset_path, read_presets, validate_presets, write_presets
from sanpy2.discovery import DEFAULT_WAVEFORM_BACKEND, BatchReportRow, CollectionIndex, WaveformBackend, _publish_index
from sanpy2.native import NativeStore
from sanpy2.loaders.abf import AbfLoader
from sanpy2.loaders.dandi import (
    CachedDandiAsset, ManifestAsset, RemoteDandiset, is_release, parse_manifest, published_source,
)
from sanpy2.loaders.nwb import NwbLoader
from sanpy2.recording import DandiSource, ExperimentalMetadata, Recording, RecordingRow, SavedRecordingRow
from sanpy2.schema import Model
from sanpy2.tables import model_frame

logger = logging.getLogger(__name__)


class RecordingLoader(Protocol):
    """Describe the minimum interface shared by recording format adapters."""

    def open(self, path: Path) -> Recording:
        """Open one recording from a filesystem path.

        Args:
            path: Recording source path.

        Returns:
            Normalized recording with ingest provenance.
        """
        ...


class LoaderRegistry:
    """Dispatch paths to configured recording adapters by suffix."""

    def __init__(self, loaders: dict[str, RecordingLoader] | None = None) -> None:
        """Register supported suffixes, using ABF and NWB by default."""
        self._loaders = {key.lower(): value for key, value in
                         (loaders if loaders is not None else {".abf": AbfLoader(), ".nwb": NwbLoader()}).items()}

    @property
    def extensions(self) -> tuple[str, ...]:
        """Return registered lowercase suffixes including the leading dot."""
        return tuple(self._loaders)

    def supports(self, path: Path) -> bool:
        """Return whether a path matches a registered format."""
        return path.suffix.lower() in self._loaders

    def open(self, path: Path) -> Recording:
        """Open a recording using the registered adapter for its suffix."""
        path = Path(path)
        return self._loader_for(path).open(path)

    def open_recordings(self, path: Path) -> tuple[Recording, ...]:
        """Open every recording from a format adapter that supports grouping."""
        path = Path(path)
        loader = self._loader_for(path)
        open_all = getattr(loader, "open_recordings", None)
        return open_all(path) if open_all is not None else (loader.open(path),)

    def _loader_for(self, path: Path) -> RecordingLoader:
        try:
            return self._loaders[path.suffix.lower()]
        except KeyError:
            raise ValueError(f"Unsupported recording format: {path.suffix!r}") from None


@dataclass(frozen=True)
class CollectionTable:
    """Hold rows and their column schema for browsing and grouping.

    A saved collection deliberately duplicates selected annotations and results
    so one CSV serves all rows without per-recording requests. Recording stores
    remain authoritative. Refresh after editing stored annotations.
    """

    rows: tuple[RecordingRow | SavedRecordingRow, ...]
    _model: type[RecordingRow] | type[SavedRecordingRow] = RecordingRow

    visibility: dict[str, bool] = field(default_factory=dict)

    @classmethod
    def from_recording(cls, recording: Recording, *, run: AnalysisRun | None = None) -> Self:
        """Build a one-row catalog without saving or reopening the recording.

        Args:
            recording: An already loaded recording.
            run: Optional analysis snapshot for its summary columns.

        Returns:
            A table with the same first item key as a recording collection.

        Raises:
            ValueError: The run belongs to another recording.
        """
        row = recording.to_row(run=run).model_copy(update={"item_id": item_key(0)})
        return cls((row,))

    @property
    def column_schema(self) -> dict:
        """Return JSON Schema properties keyed by column name."""
        return self._model.collection_schema(self.visibility)["properties"]

    def to_dataframe(self) -> pd.DataFrame:
        """Materialize rows using nullable column types from the schema."""
        return model_frame(self._model, self.rows)


class ColumnVisibility:
    """Collection-local display preferences. Hidden columns remain exported."""

    _visibility: dict[str, bool]

    def set_column_visible(self, column: str, visible: bool) -> None:
        """Set initial visibility for one collection column."""
        self.set_column_visibility({column: visible})

    def set_column_visibility(self, changes: dict[str, bool]) -> None:
        """Apply validated preferences together and persist for an opened store."""
        if any(k not in SavedRecordingRow.model_fields or type(v) is not bool for k, v in changes.items()):
            raise ValueError("Expected collection columns and boolean visibility")
        updated = self._visibility | changes
        if isinstance(self, SavedCollection):
            write_visibility(self._root, updated)
        self._visibility.update(changes)


@dataclass(frozen=True)
class RecordingCollection(ColumnVisibility, CollectionLayouts):
    """A group of ABF and NWB files to analyze or save together.

    Create a RecordingCollection from a folder, a list of files or a Dandiset.
    Then use update_metadata() to describe each recording, for example by its
    condition:

    ```python
    folder = "my-data"  # a folder of ABF and NWB files
    collection = RecordingCollection.from_folder(folder)
    print(collection.filenames)  # the names you can use below
    collection.update_metadata("cell1.abf", condition="control")
    ```

    Next, do one of these:

    - Analyze and save the recordings with
      [CollectionAnalyzer][sanpy2.analysis.batch.CollectionAnalyzer].
    - Save them without analysis, with save().

    Note:
        The original files are never changed. Experimental metadata you set is kept in
        memory until you save.
    """

    root: Path
    entries: tuple[Path, ...]
    registry: LoaderRegistry
    dandiset_metadata: tuple[str | None, str | None] | None = None
    _remote: RemoteDandiset | None = field(default=None, repr=False)
    _source_url: str | None = None
    _manifest: dict[PurePosixPath, ManifestAsset] = field(default_factory=dict, repr=False, compare=False)
    _visibility: dict[str, bool] = field(default_factory=dict, init=False, compare=False)
    _presets: dict[str, Presets] = field(default_factory=dict, init=False, compare=False, repr=False)
    _layouts: dict[str, Layout] = field(default_factory=dict, init=False, compare=False, repr=False)
    _overrides: dict[tuple[Path, int], dict[str, str | bool | None]] = field(
        default_factory=dict, init=False, compare=False, repr=False)
    # How many recordings each file has, for the files that have been opened.
    _counts: dict[Path, int] = field(default_factory=dict, init=False, compare=False, repr=False)

    @classmethod
    def from_paths(cls, paths: Iterable[str | Path], *, registry: LoaderRegistry | None = None) -> Self:
        """Create a collection from a list of files.

        Args:
            paths: ABF or NWB files, in the order you want them listed.
            registry: File readers to use. The default reads ABF and NWB.

        Returns:
            The recordings, in the order given. Files are not opened yet.

        Raises:
            ValueError: The list is empty, repeats a file or includes an unsupported
                format.
        """
        registry = registry if registry is not None else LoaderRegistry()
        sources = tuple(Path(p).expanduser().absolute() for p in paths)
        if not sources or len(set(sources)) != len(sources):
            raise ValueError("Select one or more distinct recording paths")
        for path in sources:
            if not registry.supports(path):
                raise ValueError(f"Unsupported recording format: {path.suffix!r}")
        root = Path(commonpath([p.parent for p in sources]))
        return cls(root, tuple(p.relative_to(root) for p in sources), registry)

    @classmethod
    def from_source(cls, source: str | Path, *, max_depth: int = 0,
                    cache_root: Path | None = None) -> "RecordingCollection":
        """Create a collection from a folder, a downloaded Dandiset or a web address.

        Use this when the source can be any of the three, such as in a script that
        takes it as an argument.

        Args:
            source: Where the recordings are. Choose one:

                - A folder of ABF and NWB files.
                - A folder that contains a downloaded
                  [Dandiset](https://dandiarchive.org).
                - The web address of a published Dandiset.
            max_depth: How many levels of subfolders to search. Used only for a
                folder of files.
            cache_root: Folder for downloaded files. Required for a web address.

        Returns:
            The recordings found. Files from the web are downloaded when opened.

        Raises:
            ValueError: A web address was given without cache_root.
        """
        if isinstance(source, str) and source.startswith(("https://", "http://")):
            if cache_root is None:
                raise ValueError("Remote DANDI requires a cache_root")
            return cls.from_dandiset(RemoteDandiset.from_url(source), cache_root)
        root = Path(source).expanduser()
        if (root / "dandiset.yaml").is_file():
            return cls.from_local_dandiset(root)
        return cls.from_folder(root, max_depth=max_depth)

    @classmethod
    def from_dandiset(cls, remote: RemoteDandiset, cache_root: Path) -> "RecordingCollection":
        """Catalog a listed Dandiset and download each file when it is opened.

        Args:
            remote: Published Dandiset listing.
            cache_root: Directory for downloaded files.
        """
        return cls(
            Path(cache_root).expanduser().resolve(), tuple(Path(asset.path) for asset in remote.assets),
            LoaderRegistry(), (remote.dandiset_id, remote.version), remote,
            f"https://dandiarchive.org/dandiset/{remote.dandiset_id}/{remote.version}",
        )

    def locate_remote(self, entry: Path) -> CachedDandiAsset | None:
        """Describe a remote entry's cached file without downloading, or None if local.

        Raises:
            KeyError: The entry is not in a remote collection.
        """
        return None if self._remote is None else self._remote.locate(PurePosixPath(entry), self.root)

    def __str__(self) -> str:
        """Summarize the catalog without opening its entries."""
        return f"{self._source_url or self.root} ({len(self.entries)} entries)"

    def __iter__(self) -> Iterator[Recording]:
        """Open one asset at a time and yield its recording groups."""
        for entry in self.entries:
            yield from self.open_groups(entry)

    def get_nicepool_presets(self, name: str) -> Presets:
        """Return independent named workspaces for a built-in pooled table.

        Args:
            name: Table name without the pooled prefix.

        Returns:
            Additional layouts in menu order.
        """
        layout_path(name)
        return deepcopy(self._presets[name]) if name in self._presets else default_presets(name)

    def update_nicepool_presets(self, name: str, presets: Presets) -> None:
        """Replace named workspaces for live sessions and future exports.

        Args:
            name: Built-in table name.
            presets: Ordered name-to-layout mapping. An empty mapping disables presets.

        Raises:
            ValueError: Unknown table or invalid preset.
        """
        layout_path(name)
        validate_presets(presets, POOL_MODELS[name].model_fields)
        self._presets[name] = deepcopy(presets)

    def metadata_table(self) -> CollectionTable:
        """List source assets without opening files or downloading waveforms.

        Metadata columns show edits made here and defaults for the rest. Values
        the loader reads from a file, and edits to its second or later recording
        group, need the file to be opened. Use to_table() for those.
        """
        identifier, version = self.dandiset_metadata or (None, None)
        return CollectionTable(tuple(
            RecordingRow(
                filename=entry.name, source=entry.as_posix(), format=entry.suffix.lower().lstrip("."),
                dandiset_id=identifier, dandiset_version=version, **self._overrides.get((entry, 0), {}),
            )
            for entry in self.entries
        ), visibility=self._visibility)

    def to_table(self) -> CollectionTable:
        """Build one row per recording group by opening the catalog entries."""
        return CollectionTable(tuple(
            rec.to_row().model_copy(update={"item_id": item_key(i, g)})
            for i, entry in enumerate(self.entries) for g, rec in enumerate(self.open_groups(entry))
        ), visibility=self._visibility)

    @property
    def filenames(self) -> list[str]:
        """The name of every file in the collection.

        Each name is one you can use to choose a recording:

        ```python
        print(collection.filenames)
        collection.update_metadata("cell1.abf", condition="control")
        ```

        A name is the file's own name, such as `"cell1.abf"`. If two folders have
        a file with this name, the folder is included, as in `"day1/cell1.abf"`.
        No files are opened.
        """
        return short_names(self._paths())

    def get_collection_df(self) -> pd.DataFrame:
        """List the recordings and their experimental metadata.

        Returns:
            A table with one row per recording. Its columns include the filename,
            the number of sweeps and every field of ExperimentalMetadata.

        Note:
            This opens every file, so it can be slow for a large collection.
        """
        return self.to_table().to_dataframe()

    def save(self, path: str | Path, *, waveform_backend: WaveformBackend = DEFAULT_WAVEFORM_BACKEND) -> "SavedCollection":
        """Save the recordings and their experimental metadata, without analysis.

        Args:
            path: Folder to create. Its parent folder must exist.
            waveform_backend: File format for the voltage and current. Choose one:

                - `"nwb"` (default): [Neurodata Without Borders](https://www.nwb.org),
                  a standard format that other software can open.
                - `"zarr"`: SanPy2's own format, which stores the samples as
                  [Zarr](https://zarr.dev) arrays.

        Returns:
            The saved collection, ready to use.

        Raises:
            FileExistsError: The folder already exists.
            ValueError: The format is unknown, or NWB was chosen for a recording
                without an acquisition time.
            RuntimeError: A recording could not be opened. Nothing is saved.

        Note:
            NWB requires the time each recording was acquired. Use `"zarr"` for
            recordings that do not have one. The choice affects only the voltage and
            current, not the experimental metadata or AnalysisRuns.
        """
        path = Path(path).resolve()
        if path.exists():
            raise FileExistsError(path)
        if waveform_backend not in ("zarr", "nwb"):
            raise ValueError("Expected zarr or nwb waveform backend")
        with TemporaryDirectory(dir=path.parent) as tmp:
            root = Path(tmp) / "collection"
            (root / "recordings").mkdir(parents=True)
            rows = []
            for index, entry in enumerate(self.entries):
                for group, recording in enumerate(self.open_groups(entry)):
                    target = save_group(root, index, group, recording, waveform_backend)
                    rows.append(collection_row(root, target, None).model_copy(update={"item_id": item_key(index, group)}))
            publish_collection(root, rows, visibility=self._visibility, layouts=self._layouts, presets=self._presets)
            root.rename(path)
        return SavedCollection.open(path)

    def read_recording(self, filename: str | Path, *, recording_index: int | None = None) -> Recording:
        """Open one recording, including its voltage and current.

        ```python
        recording = collection.read_recording("cell1.abf")
        ```

        Args:
            filename: File of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Returns:
            The recording, including any experimental metadata you have set.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, or recording_index is missing or
                too large.
            RuntimeError: The file could not be opened.
        """
        entry, group, recording = self._locate(filename, recording_index)
        return recording or self.open_groups(entry)[group]

    def update_metadata(self, filename: str | Path, *, recording_index: int | None = None,
                        **changes: str | bool | None) -> ExperimentalMetadata:
        """Set experimental metadata for one recording.

        ```python
        collection.update_metadata("cell1.abf", condition="control", cell_type="pyramidal")
        ```

        Args:
            filename: File of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.
            **changes: Fields of
                [ExperimentalMetadata][sanpy2.recording.ExperimentalMetadata] to set, such
                as condition. Use None to clear a field.

        Returns:
            All experimental metadata of the recording, including earlier changes.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, recording_index is missing or too
                large, ExperimentalMetadata has no such field, or the value is
                invalid.

        Note:
            The change is kept in memory until you save. Results from an analysis that
            has already run keep the experimental metadata they had.
        """
        entry, group, recording = self._locate(filename, recording_index)
        current = self._overrides.get((entry, group), {})
        if current.keys() != ExperimentalMetadata.model_fields.keys():
            # Some fields still come from the file. After clear_metadata() none do.
            current = (recording or self.open_groups(entry)[group]).metadata.model_dump()
        metadata = ExperimentalMetadata.model_validate({**current, **changes})
        self._overrides.setdefault((entry, group), {}).update(changes)
        return metadata

    def clear_metadata(self, filename: str | Path, *, recording_index: int | None = None) -> None:
        """Clear all experimental metadata of one recording.

        This includes values read from the original file, such as the animal and
        species in an NWB file. Every field becomes None, except accept, which
        returns to True.

        Args:
            filename: File of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, or recording_index is missing or
                too large.
        """
        entry, group, _ = self._locate(filename, recording_index)
        self._overrides[entry, group] = ExperimentalMetadata().model_dump()

    def _paths(self) -> list[Path]:
        """Return the full path of each file, which a filename is matched against."""
        return [self.root / entry for entry in self.entries]

    def _locate(self, filename: str | Path, recording_index: int | None) -> tuple[Path, int, Recording | None]:
        """Find the one recording that a filename and index refer to.

        A file is opened here only the first time, to count its recordings.

        Returns:
            Its file, its position in the file, and the recording if the file was
            opened.

        Raises:
            KeyError: The collection has no such file.
            ValueError: The filename or index does not choose one recording.
        """
        entry = self.entries[match_filename(filename, self._paths())]
        groups = None if entry in self._counts else self.open_groups(entry)
        group = choose_index(entry, self._counts[entry], recording_index)
        return entry, group, groups[group] if groups else None

    def _annotate(self, entry: Path, group: int, recording: Recording) -> Recording:
        changes = self._overrides.get((entry, group))
        return recording.update_metadata(**changes) if changes else recording

    def open_groups(self, entry: Path) -> tuple[Recording, ...]:
        """Load and infer epochs independently for each group in an asset."""
        if entry not in self.entries:
            raise ValueError(f"Path is not in the collection: {entry}")
        try:
            if self._remote is not None:
                cached = self._remote.download(PurePosixPath(entry), self.root)
                groups = cached.open_recordings()
            else:
                groups = self.registry.open_recordings(self.root / entry)
                if self.dandiset_metadata is not None:
                    groups = tuple(self._with_dandiset(group, entry) for group in groups)
            self._counts[entry] = len(groups)
            return tuple(self._annotate(entry, i, infer_epoch_roles(rec))
                         for i, rec in enumerate(groups))
        except Exception as exc:
            raise RuntimeError(f"Could not open collection entry {entry}: {exc}") from exc

    @classmethod
    def from_folder(cls, root: Path, *, max_depth: int = 0,
                    registry: LoaderRegistry | None = None) -> "RecordingCollection":
        """Create a collection from the ABF and NWB files in a folder.

        Args:
            root: Folder that contains the recordings.
            max_depth: How many levels of subfolders to search. The default, 0,
                searches only the folder itself.
            registry: File readers to use. The default reads ABF and NWB.

        Returns:
            The recordings found, in order of their path.

        Raises:
            FileNotFoundError: The folder does not exist.
            ValueError: The depth is negative.
        """
        if max_depth < 0:
            raise ValueError("Folder depth must be nonnegative")
        root = Path(root).resolve(strict=True)
        registry = registry if registry is not None else LoaderRegistry()
        entries = []

        def scan(folder: Path, depth: int) -> None:
            for path in folder.iterdir():
                if path.is_symlink():
                    continue
                if path.is_file() and registry.supports(path):
                    entries.append(path.relative_to(root))
                elif path.is_dir() and depth < max_depth:
                    scan(path, depth + 1)

        scan(root, 0)
        return cls(root, tuple(sorted(entries)), registry)

    @classmethod
    def from_local_dandiset(cls, root: Path) -> "RecordingCollection":
        """Catalog NWB files recursively in a local Dandiset directory.

        A released version with its assets.yaml restores each file's archive
        URL and asset ID, so recordings refer to DANDI instead of the local copy.

        Args:
            root: Directory containing the NWB files and any DANDI metadata.

        Returns:
            Catalog of local files sorted by relative path.

        Raises:
            ValueError: If dandiset.yaml or a released assets.yaml is invalid.
        """
        root = Path(root).resolve(strict=True)
        registry = LoaderRegistry({".nwb": NwbLoader()})
        entries = tuple(sorted(path.relative_to(root) for path in root.rglob("*")
                               if path.is_file() and not path.is_symlink() and registry.supports(path)))
        metadata_path = root / "dandiset.yaml"
        metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8")) if metadata_path.is_file() else {}
        if not isinstance(metadata, dict):
            raise ValueError("Dandiset metadata must be a mapping")
        identifier = metadata.get("identifier")
        if isinstance(identifier, dict):
            identifier = identifier.get("value")
        identifier = identifier.removeprefix("DANDI:") if isinstance(identifier, str) else None
        version = metadata.get("version")
        version = version if isinstance(version, str) else None
        manifest_path = root / "assets.yaml"
        manifest = parse_manifest(manifest_path.read_bytes()) if (
            identifier and is_release(version) and manifest_path.is_file()) else {}
        return cls(root, entries, registry, (identifier, version), _manifest=manifest)

    def _with_dandiset(self, recording: Recording, entry: Path) -> Recording:
        dandiset_id, version = self.dandiset_metadata
        published = self._manifest.get(PurePosixPath(entry))
        if published is not None:
            if (self.root / entry).stat().st_size == published.asset.size:
                url, data = published_source(dandiset_id, version, published.asset)
                return replace(recording, source=recording.source.model_copy(update={"locator": url, "dandi": data}))
            logger.warning("%s: size differs from the published asset, keeping the local source path", entry)
        data = DandiSource(dandiset_id=dandiset_id, version=version, asset_path=entry.as_posix())
        return replace(recording, source=recording.source.model_copy(update={"dandi": data}))


class SavedCollection(ColumnVisibility, CollectionLayouts):
    """A saved group of recordings, with their AnalysisRuns and experimental metadata.

    A saved collection is a folder on disk. There are two ways to make one:

    - [CollectionAnalyzer][sanpy2.analysis.batch.CollectionAnalyzer] saves the
      recordings and their AnalysisRuns.
    - RecordingCollection.save() saves the recordings without analysis.

    Open the folder and read its tables:

    ```python
    saved = SavedCollection.open("my-analysis")
    spikes = saved.get_pooled_tables().spikes
    ```

    Or open one recording by the name of its original file:

    ```python
    recording = saved.read_recording("cell1.abf")
    ```

    Note:
        Changes are written to disk immediately. The voltage and current are read
        only when you ask for a recording.
    """

    def __init__(self, root: Path, table_path: Path, rows: tuple[SavedRecordingRow, ...]) -> None:
        self._root = root
        props = json.loads((root / "sanpy2/schemas/collection.json").read_bytes())["properties"]
        self._visibility = {k: v["gui_visible_by_default"] for k, v in props.items()}
        if len({r.item_id for r in rows}) != len(rows) or any(not r.item_id for r in rows):
            raise ValueError("Missing or duplicate item ID")
        self._table_path = table_path
        self._rows: dict[str, SavedRecordingRow] = {}
        for row in rows:
            if row.recording_id in self._rows:
                raise ValueError(f"Duplicate recording ID {row.recording_id}")
            self._rows[row.recording_id] = row

    def reset_column_defaults(self) -> None:
        """Replace only the saved collection schema with current package defaults.

        This discards collection-specific column visibility overrides.

        Raises:
            OSError: The schema could not be written.
        """
        write_visibility(self._root, {})
        self._visibility.clear()

    @classmethod
    def open(cls, path: str | Path) -> Self:
        """Open a saved collection.

        Args:
            path: Folder of the collection, or the sanpy2.json file inside it.

        Returns:
            The collection. Recordings are not opened yet.

        Raises:
            FileNotFoundError: The folder is not a saved collection.
            ValueError: The collection is damaged or was made by an incompatible
                version of SanPy2.
        """
        root = Path(path).resolve()
        if root.name == "sanpy2.json":
            root = root.parent
        index = CollectionIndex.model_validate_json((root / "sanpy2.json").read_bytes())
        table_path = cls._csv_path(root, index.tables["collection"].path)
        return cls(root, table_path, _csv_read(table_path, SavedRecordingRow))

    @staticmethod
    def _csv_path(root: Path, path: str) -> Path:
        relative = Path(path)
        if relative.is_absolute():
            raise ValueError("Expected a relative collection table path")
        table_path = (root / relative).resolve()
        if not table_path.is_relative_to(root) or table_path.suffix != ".csv":
            raise ValueError("Expected a collection CSV inside the batch directory")
        return table_path

    def to_table(self) -> CollectionTable:
        """Return the cached scientific summary.

        Returns:
            One row per recording in collection order.
        """
        return CollectionTable(tuple(self._rows.values()), SavedRecordingRow, self._visibility)

    @property
    def filenames(self) -> list[str]:
        """The name of every original file in the collection.

        Each name is one you can use to choose a recording:

        ```python
        print(saved.filenames)
        recording = saved.read_recording("cell1.abf")
        ```

        A name is the file's own name, such as `"cell1.abf"`. If two folders have
        a file with this name, the folder is included, as in `"day1/cell1.abf"`.
        """
        return row_filenames(self._rows.values())

    def get_collection_df(self) -> pd.DataFrame:
        """List the recordings, their experimental metadata and their spike counts.

        Returns:
            A table with one row per recording.
        """
        return self.to_table().to_dataframe()

    def get_pooled_tables(self) -> PooledTables:
        """Read the results of every recording, as PooledTables.

        Each table covers one kind of result. For example, spikes has one row per
        spike and fi has one row per recording. Every row includes the recording's
        filename and experimental metadata, so you can group rows by any field of
        ExperimentalMetadata, such as condition:

        ```python
        spikes = saved.get_pooled_tables().spikes
        spikes.groupby("condition").threshold_mv.mean()
        ```

        Returns:
            The same tables as
            [AnalysisTables][sanpy2.native_analysis.tables.AnalysisTables], and
            epochs, which has one row for each epoch. They are empty if the
            collection has not been analyzed.

        Raises:
            ValueError: Some tables are missing or damaged.
        """
        index = self._read_index()
        frames = {}
        found = [f"pooled_{name}" in index.tables for name in POOL_MODELS]
        if any(found) and not all(found):
            raise ValueError("Incomplete native pool. Regenerate the collection.")
        for name, model in POOL_MODELS.items():
            link = index.tables.get(f"pooled_{name}")
            rows = () if link is None else _csv_read(self._csv_path(self._root, link.path), model)
            frames[name] = model_frame(model, rows)
        return PooledTables(**frames)

    def save_file_table(self, name: str, model: type[Model], rows: Mapping[str, Model]) -> None:
        """Add a table with one row per analyzed file and write it to disk now.

        Use this for values a script derives from existing tables. The table is
        saved like a built-in pooled table, so viewers can list and plot it.
        SanPy2 adds the shared columns, such as metadata, filename and IDs, and
        keeps them current after update_metadata.

        SanPy2 cannot recalculate the values. It removes a row when the
        analysis of its file is cleared or replaced, and removes the table with
        its last row. Call this after the final refresh, and again after
        analyzing any file again.

        A new table gets a NicePool layout that plots its first four numeric
        columns. Change it with update_nicepool_layout. Saving the same name
        again replaces the whole table and keeps its layout. If the layout uses
        a column that no longer exists, it is replaced and a warning is logged.

        Args:
            name: Table name in lowercase, such as "example". Built-in names such
                as "fi" are reserved.
            model: Subclass of sanpy2.schema.Model with only the new columns,
                each defined with sanpy2.schema.field_info.
            rows: One model instance per file, keyed by recording_id. Files may
                be left out. Use None for a missing value, never NaN.

        Raises:
            KeyError: Unknown recording ID.
            ValueError: Invalid name, model or row, no rows, or a file without
                analysis. Nothing is written.

        Example:
            Save one value per file::

                class ExampleRow(Model):
                    spikes_per_sweep: float | None = field_info(
                        "Mean spike count per sweep.", "Example", default=None)

                table = saved.get_pooled_tables().file.dropna(subset="spike_count")
                rows = {row.recording_id: ExampleRow(spikes_per_sweep=row.spike_count / row.sweep_count)
                        for row in table.itertuples()}
                saved.save_file_table("example", ExampleRow, rows)
        """
        index = self._read_index()
        write_file_table(self._root, name, model, rows, self._rows.values(), index.tables)
        _publish_index(self._root, index)

    def get_file_table(self, name: str, model: type[Model]) -> pd.DataFrame:
        """Read a table added with save_file_table.

        Args:
            name: Table name used when saving.
            model: Row model used when saving.

        Returns:
            One row per file, with the filename, the added columns and then the
            other shared columns.

        Raises:
            KeyError: No added table has this name. Read built-in tables with
                get_pooled_tables.
            ValueError: The saved CSV disagrees with the model.
        """
        tables = self._read_index().tables
        if not is_file_table(name, tables):
            raise KeyError(f"No added file table: {name}")
        joined = file_table_model(name, model)
        return model_frame(joined, _csv_read(self._root / f"sanpy2/pooled/{name}.csv", joined))

    def get_nicepool_presets(self, name: str) -> Presets:
        """Read additional saved workspaces without opening the pooled CSV.

        Args:
            name: Built-in or script-defined table name.

        Returns:
            Detached layouts in menu order.
        """
        self._layout_path(name)
        return read_presets(self._root, name)

    def update_nicepool_presets(self, name: str, presets: Presets) -> None:
        """Replace the saved presets without rewriting data or the initial layout.

        Args:
            name: Built-in or script-defined table name.
            presets: Ordered name-to-layout mapping. Pass an empty mapping to remove.

        Raises:
            ValueError: Unknown table or invalid preset.
        """
        self._layout_path(name)
        index = self._read_index()
        key = f"pooled_{name}"
        schema = self._root / f"sanpy2/schemas/{key}.json"
        columns = POOL_MODELS[name].model_fields if name in POOL_MODELS else json.loads(schema.read_bytes())["properties"]
        validate_presets(presets, columns)
        write_presets(self._root, name, presets)
        if key in index.tables:
            index.tables[key] = index.tables[key].model_copy(update={
                "nicepool_presets_path": preset_path(name) if presets else None})
            _publish_index(self._root, index)
        if not presets:
            (self._root / preset_path(name)).unlink(missing_ok=True)

    def refresh_nicepool_defaults(self, *, replace_layouts: tuple[str, ...] = ()) -> None:
        """Install missing presets and compressed copies, and restore table order without analysis.

        Args:
            replace_layouts: Explicit built-in initial layouts to reset. Existing
                named presets and script-defined tables are always preserved.

        Raises:
            ValueError: A requested layout is not a published built-in table.
        """
        index = self._read_index()
        tables = index.tables
        builtins = [name for name in POOL_MODELS if f"pooled_{name}" in tables]
        if set(replace_layouts) - set(builtins):
            raise ValueError("Only published built-in layouts can be reset")
        ordered = {key: link for key, link in tables.items() if not key.startswith("pooled_")}
        for name in builtins:
            key = f"pooled_{name}"
            link = tables[key]
            if name in replace_layouts:
                default = DefaultLayout(name)
                if name in ("file", "epochs", "spikes", "passive", "fi"):
                    for row in _csv_read(self._csv_path(self._root, link.path), POOL_MODELS[name]):
                        default.observe(row.model_dump())
                save_layout(self._root, layout_path(name), default.resolve())
            if not link.nicepool_presets_path:
                path = preset_path(name)
                if not (self._root / path).exists():
                    write_presets(self._root, name, default_presets(name))
                if (self._root / path).exists():
                    link = link.model_copy(update={"nicepool_presets_path": path})
            ordered[key] = link
        ordered.update({key: value for key, value in tables.items() if key not in ordered})
        for key in ordered:
            if key.startswith("pooled_"):
                ordered[key] = ordered[key].model_copy(update={
                    "gzip_path": compress_pool(self._root, key.removeprefix("pooled_"))})
        _write_schemas(self._root / "sanpy2/schemas", {"collection_index": CollectionIndex}, overwrite=True)
        _publish_index(self._root, index.model_copy(update={"tables": ordered}))

    def _layout_path(self, name: str) -> str:
        """Resolve built-in and added tables to their layout files.

        Args:
            name: Pooled table name without the pooled_ prefix.

        Returns:
            Path relative to the collection.

        Raises:
            ValueError: Unknown table.
        """
        if is_file_table(name, self._read_index().tables):
            return f"sanpy2/nicepool/{name}.json"
        return super()._layout_path(name)

    def _read_index(self) -> CollectionIndex:
        """Read the current table links from disk.

        Returns:
            Validated contents of sanpy2.json.

        Raises:
            ValueError: The file is invalid, including an unsafe table name.
        """
        return CollectionIndex.model_validate_json((self._root / "sanpy2.json").read_bytes())

    def get_batch_report_df(self) -> pd.DataFrame:
        """List what happened to each recording when the folder was analyzed.

        Use this to find recordings that failed, and why.

        Returns:
            A table with one row per recording, or an empty table if the collection
            was saved without analysis.
        """
        index = self._read_index()
        link = index.tables.get("batch_report")
        rows = () if link is None else _csv_read(self._csv_path(self._root, link.path), BatchReportRow)
        return model_frame(BatchReportRow, rows)

    def update_metadata(self, filename: str | Path, metadata: ExperimentalMetadata | None = None, *,
                        recording_index: int | None = None, **changes: str | bool | None) -> ExperimentalMetadata:
        """Set experimental metadata for one recording.

        ```python
        saved.update_metadata("cell1.abf", condition="control", cell_type="pyramidal")
        ```

        Args:
            filename: Original file of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list. You can also use a recording_id.
            metadata: A complete ExperimentalMetadata that replaces the existing
                one. Use this or changes, not both.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.
            **changes: Fields of
                [ExperimentalMetadata][sanpy2.recording.ExperimentalMetadata] to set, such
                as condition. Use None to clear a field.

        Returns:
            All experimental metadata of the recording.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, recording_index is missing or too
                large, ExperimentalMetadata has no such field, or the value is
                invalid.

        Note:
            The change is written to disk immediately, and every table is updated.
            Analysis results stay the same. To change many recordings, use
            RecordingCollection before saving, which is faster.
        """
        recording_id = self._recording_id(filename, recording_index)
        store = self.store(recording_id)
        edited = store.update_metadata(metadata, **changes)
        self._publish({**self._rows, recording_id: self._read_row(recording_id, self._rows[recording_id].run_id)})
        return edited

    def clear_analysis(self, filename: str | Path, *, recording_index: int | None = None) -> None:
        """Permanently delete the AnalysisRuns of one recording.

        The recording and its experimental metadata are kept. Its results are
        removed from every table. Nothing happens if it has no analysis.

        Args:
            filename: Original file of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list. You can also use a recording_id.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, or recording_index is missing or
                too large.
        """
        self._clear_analysis([self._recording_id(filename, recording_index)])

    def clear_all_analysis(self) -> None:
        """Permanently delete the AnalysisRuns of every recording.

        Use this before you analyze a saved collection again, for example with a
        different AnalysisSettings. The recordings and their experimental metadata are
        kept.

        ```python
        saved.clear_all_analysis()
        runs = {}
        for row in saved.to_table().rows:
            run = analyze(saved.read_recording(row.recording_id), settings)
            saved.store(row.recording_id).append_run(run)
            runs[row.recording_id] = run.run_id
        saved.refresh(selections=runs)
        ```

        Raises:
            ValueError: A saved recording is missing or damaged. Nothing is deleted.

        Note:
            The tables are written once, so this is much faster than calling
            clear_analysis for each recording.
        """
        self._clear_analysis(list(self._rows))

    def _clear_analysis(self, recording_ids: list[str]) -> None:
        """Remove results from the tables, then delete them from each recording."""
        stores = [self.store(recording_id) for recording_id in recording_ids]
        cleared = {recording_id: self._read_row(recording_id, None) for recording_id in recording_ids
                   if self._rows[recording_id].run_id is not None}
        if cleared:
            self._publish({**self._rows, **cleared})
        for store in stores:
            if store.run_ids():
                store.clear_analysis()

    def _recording_id(self, filename: str | Path, recording_index: int | None) -> str:
        """Find the ID of the one recording that a filename and index refer to.

        A recording_id is returned unchanged.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: The filename or index does not choose one recording.
        """
        if filename in self._rows:
            return str(filename)
        return find_row(self._rows.values(), filename, recording_index).recording_id

    def _read_row(self, recording_id: str, run_id: str | None) -> SavedRecordingRow:
        """Read the current summary of one recording from its store."""
        row = self._rows[recording_id]
        current = self.store(recording_id).read_metadata(run_id=run_id)
        return SavedRecordingRow.from_row(current, row.discovery_path).model_copy(update={"item_id": row.item_id})

    def store(self, filename: str | Path, *, recording_index: int | None = None) -> NativeStore:
        """Get the saved files of one recording, to work with them directly.

        Args:
            filename: Original file of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list. You can also use a recording_id.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Returns:
            The recording, as a [NativeStore][sanpy2.native.NativeStore].

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, recording_index is missing or too
                large, or the saved recording is missing or damaged.
        """
        recording_id = self._recording_id(filename, recording_index)
        row = self._rows[recording_id]
        link = (self._root / row.discovery_path).resolve()
        if not link.is_relative_to(self._root) or link.name != "sanpy2.json" or not link.is_file():
            raise ValueError("Invalid recording discovery path")
        store = NativeStore(link.parent)
        if store.read_metadata().recording_id != recording_id:
            raise ValueError("Linked store contains a different recording")
        return store

    def read_recording(self, filename: str | Path, *, recording_index: int | None = None) -> Recording:
        """Open one recording, including its voltage and current.

        Args:
            filename: Original file of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list. You can also use a recording_id.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Returns:
            The recording, including its experimental metadata.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, recording_index is missing or too
                large, or the saved files are missing or damaged.
        """
        return self.store(filename, recording_index=recording_index).read_recording()

    def read_run(self, filename: str | Path, *, recording_index: int | None = None) -> AnalysisRun | None:
        """Read the selected AnalysisRun of one recording.

        Args:
            filename: Original file of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list. You can also use a recording_id.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Returns:
            The [AnalysisRun][sanpy2.native_analysis.run.AnalysisRun], or None if the
            recording has not been analyzed. Its settings field holds the
            AnalysisSettings that were used.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, recording_index is missing or too
                large, or the saved files are missing or damaged.
        """
        recording_id = self._recording_id(filename, recording_index)
        run_id = self._rows[recording_id].run_id
        return None if run_id is None else self.store(recording_id).read_run(run_id)

    def refresh(self, *, selections: dict[str, str] | None = None) -> None:
        """Rebuild and atomically replace the summary without loading waveforms.

        Args:
            selections: Optional recording ID to run ID overrides. Appending
                a run alone never changes the selection.

        Raises:
            KeyError: Unknown recording or run.
            ValueError: A store disagrees with its collection entry.
        """
        selections = selections or {}
        unknown = selections.keys() - self._rows.keys()
        if unknown:
            raise KeyError(f"Unknown recording IDs: {sorted(unknown)}")
        self._publish({key: self._read_row(key, selections.get(key, row.run_id)) for key, row in self._rows.items()})

    def _publish(self, updated: dict[str, SavedRecordingRow]) -> None:
        """Rewrite the summary and pooled tables, then the index that links them.

        CSVs that are no longer linked are deleted last, so an interrupted call
        never leaves a link to a missing file. Call refresh() to complete it.
        Their paths come from the table names, never from the links on disk.

        Args:
            updated: Summary rows keyed by recording ID, in collection order.
        """
        with TemporaryDirectory(dir=self._root) as tmp:
            staged = Path(tmp) / "collection.csv"
            _csv_write(staged, SavedRecordingRow, updated.values())
            index = self._read_index()
            previous = set(index.tables)
            write_pools(self._root, list(updated.values()), index.tables)
            refresh_file_tables(self._root, updated.values(), index.tables)
            staged.replace(self._table_path)
            _publish_index(self._root, index)
        self._rows = updated
        for name in previous - index.tables.keys():
            (self._root / f"sanpy2/pooled/{name.removeprefix('pooled_')}.csv").unlink(missing_ok=True)
        linked = {link.gzip_path for link in index.tables.values()}
        for path in (self._root / "sanpy2/pooled").glob("*.csv.gz"):
            if path.relative_to(self._root).as_posix() not in linked:
                path.unlink()
