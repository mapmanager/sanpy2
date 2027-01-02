"""Browse local sources lazily while keeping analyses independent of waveform residency."""

from collections import OrderedDict
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

import numpy as np

from sanpy2._filenames import choose_index, match_filename
from sanpy2.analysis.pooling import POOL_MODELS, Fragment, PooledTable, item_key
from sanpy2.nicepool.presets import preset_list
from sanpy2.epochs import EpochTable
from sanpy2.collection import CollectionTable, RecordingCollection
from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.recording import ExperimentalMetadata, Recording, RecordingRow


def _signature(recording: Recording) -> bytes:
    """Identify loaded analysis inputs without reading the file again or keeping arrays."""
    digest = sha256(recording.source.model_dump_json(exclude={"ingested_at", "sanpy2_git_commit"}).encode())
    for sweep in recording.sweeps:
        digest.update(str(sweep.sweep_id).encode())
        digest.update(sweep.epochs.model_dump_json().encode())
        if sweep.nwb_source is not None:
            digest.update(sweep.nwb_source.model_dump_json().encode())
        for trace in (sweep.voltage, sweep.current):
            if trace is None:
                digest.update(b"absent")
                continue
            digest.update(len(trace.values).to_bytes(8))
            digest.update(np.ascontiguousarray(trace.time_s))
            digest.update(np.ascontiguousarray(trace.values))
    return digest.digest()


@dataclass
class _Item:
    """Keep epoch annotations and analysis summaries independent of waveforms."""

    row: RecordingRow
    signature: bytes
    epochs: dict[int, EpochTable]
    metadata: ExperimentalMetadata
    run: AnalysisRun | None = None


class CollectionSession:
    """Coordinate live analyses with a bounded least-recently-used recording cache.

    Borrow a session with open_recording for each operation. Keeping a borrowed
    session after eviction pins its arrays and subsequent edits to it are detached.

    Metadata edits made on the collection before a recording is first opened are
    included. After that, edit through the session returned by open_recording.
    Later edits on the collection do not reach this object.
    """

    def __init__(self, collection: RecordingCollection, *, cache_limit: int = 2) -> None:
        """Start with one placeholder per source and no ingested waveforms.

        Args:
            collection: Sources in stable catalog order.
            cache_limit: Maximum number of resident recording groups.

        Raises:
            ValueError: The cache limit is below one.
        """
        self.collection = collection
        self._live: OrderedDict[str, AnalysisSession] = OrderedDict()
        self._items: dict[str, _Item] = {}
        self._files = {name: i for i, name in enumerate(collection.filenames)}
        self._groups = [[item_key(i)] for i in range(len(collection.entries))]
        self._locations = {keys[0]: (i, 0) for i, keys in enumerate(self._groups)}
        self.set_cache_limit(cache_limit)

    def set_cache_limit(self, limit: int) -> None:
        """Apply a new recording limit immediately, retaining evicted analyses.

        Raises:
            ValueError: The limit is below one.
        """
        if limit < 1:
            raise ValueError("Cache limit must be positive")
        self._limit = limit
        while len(self._live) > limit:
            key, session = self._live.popitem(last=False)
            item = self._items[key]
            item.metadata = session.recording.metadata
            item.run = session.run
            item.row = session.recording.to_row(run=session.run)

    def catalog(self) -> CollectionTable:
        """Return current summaries and unopened source rows without loading files."""
        table = self.collection.metadata_table()
        rows = []
        for source, keys in zip(table.rows, self._groups, strict=True):
            for key in keys:
                if key in self._live:
                    session = self._live[key]
                    row = session.recording.to_row(run=session.run)
                elif key in self._items:
                    row = self._items[key].row
                else:
                    row = source
                rows.append(row.model_copy(update={"item_id": key}))
        return CollectionTable(tuple(rows), visibility=table.visibility)

    @property
    def pooled_table_names(self) -> tuple[str, ...]:
        """List all native pools, including those with no measurements yet."""
        return tuple(POOL_MODELS)

    def get_pooled_table(self, name: str) -> PooledTable:
        """Build one table from opened groups without loading or touching the LRU.

        Args:
            name: Table key from pooled_table_names.

        Returns:
            A detached snapshot in catalog order, including evicted groups.

        Raises:
            KeyError: Unknown table name.
        """
        model = POOL_MODELS[name]
        data = []
        for row in self.catalog().rows:
            run = self._run(row.item_id)
            if run is None:
                continue
            fragment = Fragment(row, run, self._items[row.item_id].epochs)
            data.extend(result.model_dump(mode="json") for result in fragment.rows(name))
        layout = self.collection.get_nicepool_layout(name, rows=data)
        presets = preset_list(self.collection.get_nicepool_presets(name))
        return PooledTable(data, model.model_json_schema(), layout, presets)

    @property
    def filenames(self) -> list[str]:
        """The name of every file, in the order of the collection.

        Each name is one you can use to choose a recording.
        """
        return list(self._files)

    def locate(self, item_id: str) -> tuple[str, int]:
        """Find the recording that a row of catalog() or a pooled table belongs to.

        Use this to open the recording of a row that someone selected on screen:

        ```python
        filename, index = session.locate(row.item_id)
        analysis = session.open_recording(filename, recording_index=index)
        ```

        Args:
            item_id: The item_id of the row.

        Returns:
            Its filename and recording_index.

        Raises:
            KeyError: No row has this item_id.
        """
        file, index = self._locations[item_id]
        return self.filenames[file], index

    def _file(self, filename: str | Path) -> int:
        """Return the position of a file in the collection."""
        file = self._files.get(str(filename))
        if file is None:
            file = match_filename(filename, (self.collection.root / entry for entry in self.collection.entries))
        return file

    def _opened_key(self, filename: str | Path, recording_index: int | None) -> str | None:
        """Return the item ID of a recording, or None if its file was never opened."""
        keys = self._groups[self._file(filename)]
        if keys[0] not in self._items:
            return None
        return keys[choose_index(filename, len(keys), recording_index)]

    def required_entry(self, filename: str | Path, *, recording_index: int | None = None) -> Path | None:
        """Return the file that open_recording() will read.

        Use this when the file has to be fetched first, as in a web browser.

        Args:
            filename: File of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Returns:
            Path of the file relative to the collection root, or None if the
            recording is already in memory.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, or recording_index is missing or
                too large.
        """
        if self._opened_key(filename, recording_index) in self._live:
            return None
        return self.collection.entries[self._file(filename)]

    def get_run(self, filename: str | Path, *, recording_index: int | None = None) -> AnalysisRun | None:
        """Return the analysis of one recording without opening its file.

        Args:
            filename: File of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Returns:
            The analysis, or None if the recording was never opened.

        Raises:
            KeyError: The collection has no such recording.
            ValueError: Several recordings match, or recording_index is missing or
                too large.
        """
        key = self._opened_key(filename, recording_index)
        return None if key is None else self._run(key)

    def _run(self, key: str) -> AnalysisRun | None:
        """Return the analysis of one table row, or None if it was never opened."""
        if key in self._live:
            return self._live[key].run
        item = self._items.get(key)
        return item.run if item else None

    def open_recording(self, filename: str | Path, *, recording_index: int | None = None) -> AnalysisSession:
        """Open one recording with its current analysis.

        The file is read only if the recording is not in memory.

        Args:
            filename: File of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Returns:
            The recording and its analysis, as an
            [AnalysisSession][sanpy2.native_analysis.analyzer.AnalysisSession].

        Raises:
            KeyError: The collection has no such recording.
            RuntimeError: The file could not be opened.
            ValueError: Several recordings match, recording_index is missing or too
                large, or the file changed since it was first opened.
        """
        key = self._opened_key(filename, recording_index)
        if key in self._live:
            self._live.move_to_end(key)
            return self._live[key]

        file = self._file(filename)
        groups = self.collection.open_groups(self.collection.entries[file])
        keys = [item_key(file, i) for i in range(len(groups))]
        if not groups or (key is not None and keys != self._groups[file]):
            raise ValueError("Recording groups changed")
        if key is None:
            key = keys[choose_index(filename, len(groups), recording_index)]
            # The loader already materialized sibling groups. Reuse them up to
            # the cache limit, keeping the selected group most recent.
            for i, recording in enumerate(groups):
                self._locations[keys[i]] = (file, i)
                self._items[keys[i]] = _Item(
                    recording.to_row(), _signature(recording),
                    {s.sweep_id: s.epochs for s in recording.sweeps}, recording.metadata)
                self._live[keys[i]] = AnalysisSession(recording)
            self._groups[file] = keys
            self._live.move_to_end(key)
        else:
            recording = groups[keys.index(key)]
            item = self._items[key]
            if _signature(recording) != item.signature:
                raise ValueError(f"Recording inputs changed for {filename}")
            # Loaders allocate fresh UUIDs and ingestion times on every read.
            run = item.run
            assert run is not None
            recording = replace(recording, recording_id=run.recording_id,
                                source=run.provenance.source, metadata=item.metadata)
            self._live[key] = AnalysisSession(recording, run=run)
            item.run = None
        self.set_cache_limit(self._limit)
        return self._live[key]
