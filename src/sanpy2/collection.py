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

from uuid import uuid4

import pandas as pd
import yaml

from sanpy2._collection_writer import collection_row, publish_collection, save_group, write_pools, write_visibility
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
    """List original files and hold metadata edits in memory until save().

    Each file is read again whenever it is needed and is never changed. Set
    metadata with update_metadata, because an edited Recording is a separate
    copy. Holds no analysis.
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
    _selection_keys: dict[str, Path] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Allocate catalog-scoped keys independent of displayed row order."""
        object.__setattr__(self, "_selection_keys", {uuid4().hex: entry for entry in self.entries})

    @classmethod
    def from_paths(cls, paths: Iterable[str | Path], *, registry: LoaderRegistry | None = None) -> Self:
        """Catalog explicit local sources in selection order without reading files.

        Args:
            paths: Distinct paths, which may be staged later on demand.
            registry: Optional format adapters.

        Returns:
            A collection rooted at the common parent of the selected paths.

        Raises:
            ValueError: Selection is empty, duplicated, unsupported or spans drives.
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
        """Catalog a local folder, downloaded Dandiset, or versioned DANDI URL."""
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
                selection_key=key, filename=entry.name, source=entry.as_posix(), format=entry.suffix.lower().lstrip("."),
                dandiset_id=identifier, dandiset_version=version, **self._overrides.get((entry, 0), {}),
            )
            for key, entry in self._selection_keys.items()
        ), visibility=self._visibility)

    def to_table(self) -> CollectionTable:
        """Build one row per recording group by opening the catalog entries."""
        return CollectionTable(tuple(
            rec.to_row().model_copy(update={"item_id": item_key(i, g)})
            for i, entry in enumerate(self.entries) for g, rec in enumerate(self.open_groups(entry))
        ), visibility=self._visibility)

    def get_collection_df(self) -> pd.DataFrame:
        """Open the catalog entries and return one DataFrame row per recording."""
        return self.to_table().to_dataframe()

    def save(self, path: str | Path, *, waveform_backend: WaveformBackend = DEFAULT_WAVEFORM_BACKEND) -> "SavedCollection":
        """Save each recording without running detection or requiring analysis.

        Args:
            path: New collection directory under an existing parent.
            waveform_backend: Store signals in Zarr arrays or standard NWB files.

        Returns:
            Reopened collection with no selected analysis runs.

        Raises:
            FileExistsError: Destination already exists.
            ValueError: Invalid backend or incomplete NWB acquisition timing.
            RuntimeError: A source could not be opened. No collection is published.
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

    def open_selection(self, selection_key: str) -> tuple[Recording, ...]:
        """Resolve a catalog key and load the groups available for selection."""
        return self.open_groups(self._selection_keys[selection_key])

    def update_metadata(self, item_id: str, **changes: str | bool | None) -> ExperimentalMetadata:
        """Set metadata in memory. save() writes it. The source file never changes.

        Args:
            item_id: Collection key from get_collection_df(), including any group suffix.
            **changes: Experimental fields to replace. None clears a field.

        Returns:
            Validated metadata including earlier edits. Future opens, analysis and
            exports see the changes. Existing results remain independent snapshots.

        Raises:
            KeyError: The recording or group does not exist.
            ValueError: An annotation is invalid.
        """
        entry, group = self._locate(item_id)
        groups = self.open_groups(entry)
        if group >= len(groups):
            raise KeyError(item_id)
        metadata = groups[group].update_metadata(**changes).metadata
        self._overrides.setdefault((entry, group), {}).update(changes)
        return metadata

    def clear_metadata(self, item_id: str) -> None:
        """Reset all metadata in memory to defaults. save() writes it.

        Every field becomes None, including values the loader copies from the
        source file, except accept, which returns to True. The file is opened
        only to check a key with a group suffix.

        Args:
            item_id: Collection key from get_collection_df(), including any group suffix.

        Raises:
            KeyError: The recording or group does not exist.
        """
        entry, group = self._locate(item_id)
        if group and group >= len(self.open_groups(entry)):
            raise KeyError(item_id)
        self._overrides[entry, group] = ExperimentalMetadata().model_dump()

    def _locate(self, item_id: str) -> tuple[Path, int]:
        """Return the file and group index named by a collection key."""
        number, _, suffix = item_id.removeprefix("R").partition("G")
        try:
            index = int(number) - 1
            group = int(suffix or "1") - 1
            if index < 0 or group < 0 or item_key(index, group) != item_id:
                raise KeyError(item_id)
            return self.entries[index], group
        except (IndexError, ValueError):
            raise KeyError(item_id) from None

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
            return tuple(self._annotate(entry, i, infer_epoch_roles(rec))
                         for i, rec in enumerate(groups))
        except Exception as exc:
            raise RuntimeError(f"Could not open collection entry {entry}: {exc}") from exc

    @classmethod
    def from_folder(cls, root: Path, *, max_depth: int = 0,
                    registry: LoaderRegistry | None = None) -> "RecordingCollection":
        """Discover supported paths through the requested folder depth."""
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

    def open(self, entry: Path) -> Recording:
        """Open a discovered relative path without scanning other files."""
        if entry not in self.entries:
            raise ValueError(f"Path is not in the collection: {entry}")
        if self._remote is not None:
            recording = self._remote.open(PurePosixPath(entry), self.root)
        else:
            recording = self.registry.open(self.root / entry)
            if self.dandiset_metadata is not None:
                recording = self._with_dandiset(recording, entry)
        return self._annotate(entry, 0, recording)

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
    """Open a saved SanPy2 Zarr with its metadata and any analysis.

    Metadata and analysis edits are written to disk immediately. Only the
    summary table is held in memory. Waveforms are read on demand.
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
        """Read the batch index and summary CSV without opening any recording.

        Args:
            path: Batch directory or its sanpy2.json file.

        Returns:
            Collection keyed by persisted recording IDs.

        Raises:
            ValueError: Invalid index, table or duplicate recording ID.
            OSError: A required file cannot be read.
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

    def get_collection_df(self) -> pd.DataFrame:
        """Return the cached summary without reading any waveforms."""
        return self.to_table().to_dataframe()

    def get_pooled_tables(self) -> PooledTables:
        """Read enriched tables directly, without opening recordings or waveforms."""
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
        """Read the original batch report, or an empty table for a plain save."""
        index = self._read_index()
        link = index.tables.get("batch_report")
        rows = () if link is None else _csv_read(self._csv_path(self._root, link.path), BatchReportRow)
        return model_frame(BatchReportRow, rows)

    def update_metadata(self, recording_id: str, metadata: ExperimentalMetadata | None = None,
                        **changes: str | bool | None) -> ExperimentalMetadata:
        """Set metadata on disk now, then rewrite the summary and pooled tables.

        Args:
            recording_id: ID of a saved recording.
            metadata: Complete replacement, mutually exclusive with keyword edits.
            **changes: Fields to update. None clears an annotation.

        Returns:
            Validated annotations. Analysis runs and waveforms remain unchanged.
        """
        store = self.store(recording_id)
        edited = store.update_metadata(metadata, **changes)
        self._publish({**self._rows, recording_id: self._read_row(recording_id, self._rows[recording_id].run_id)})
        return edited

    def clear_analysis(self, recording_id: str) -> None:
        """Permanently delete all analysis of one recording on disk now.

        This removes every run, including spikes, QC, passive and FI, and its
        rows in the summary and pooled tables. Waveforms and metadata are
        unchanged. The batch report still describes the original batch.

        Args:
            recording_id: ID of a saved recording. Does nothing if it has no analysis.

        Raises:
            KeyError: Unknown recording ID.
        """
        store = self.store(recording_id)
        if self._rows[recording_id].run_id is not None:
            self._publish({**self._rows, recording_id: self._read_row(recording_id, None)})
        if store.run_ids():
            store.clear_analysis()

    def _read_row(self, recording_id: str, run_id: str | None) -> SavedRecordingRow:
        """Read the current summary of one recording from its store."""
        row = self._rows[recording_id]
        current = self.store(recording_id).read_metadata(run_id=run_id)
        return SavedRecordingRow.from_row(current, row.discovery_path).model_copy(update={"item_id": row.item_id})

    def store(self, recording_id: str) -> NativeStore:
        """Resolve a selected row to its independent store, including for edits.

        Args:
            recording_id: Persisted ID from the selected row.

        Returns:
            Native store verified against the selected recording.

        Raises:
            KeyError: Unknown recording ID.
            ValueError: Invalid link or mismatched recording.
        """
        row = self._rows[recording_id]
        link = (self._root / row.discovery_path).resolve()
        if not link.is_relative_to(self._root) or link.name != "sanpy2.json" or not link.is_file():
            raise ValueError("Invalid recording discovery path")
        store = NativeStore(link.parent)
        if store.read_metadata().recording_id != recording_id:
            raise ValueError("Linked store contains a different recording")
        return store

    def read_recording(self, recording_id: str) -> Recording:
        """Open the selected recording including waveform samples.

        Args:
            recording_id: Persisted ID from the selected row.

        Returns:
            Recording with current stored metadata.

        Raises:
            KeyError: Unknown recording ID.
            ValueError: Invalid recording link or data.
        """
        return self.store(recording_id).read_recording()

    def read_run(self, recording_id: str) -> AnalysisRun | None:
        """Load the explicitly selected analysis without reading waveform samples.

        Args:
            recording_id: Persisted ID from the selected row.

        Returns:
            Selected analysis or None when no run is selected.

        Raises:
            KeyError: Unknown recording or run.
            ValueError: Invalid recording link or results.
        """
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
