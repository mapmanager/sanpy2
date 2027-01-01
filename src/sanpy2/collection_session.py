"""Browse local sources lazily while keeping analyses independent of waveform residency."""

from collections import OrderedDict
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

import numpy as np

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
            run = self.get_run(row.item_id)
            if run is None:
                continue
            fragment = Fragment(row, run, self._items[row.item_id].epochs)
            data.extend(result.model_dump(mode="json") for result in fragment.rows(name))
        layout = self.collection.get_nicepool_layout(name, rows=data)
        presets = preset_list(self.collection.get_nicepool_presets(name))
        return PooledTable(data, model.model_json_schema(), layout, presets)

    def required_entry(self, item_id: str) -> Path | None:
        """Return the entry to stage relative to the collection root, or None on cache hit.

        Args:
            item_id: Stable catalog key.

        Raises:
            KeyError: Unknown catalog item.
        """
        index, _ = self._locations[item_id]
        return None if item_id in self._live else self.collection.entries[index]

    def get_run(self, item_id: str) -> AnalysisRun | None:
        """Return a snapshot without ingestion, or None for an unopened group.

        Raises:
            KeyError: Unknown catalog item.
        """
        if item_id not in self._locations:
            raise KeyError(item_id)
        if item_id in self._live:
            return self._live[item_id].run
        item = self._items.get(item_id)
        return item.run if item else None

    def open_recording(self, item_id: str) -> AnalysisSession:
        """Borrow a recording and its current analysis, loading on cache miss.

        Args:
            item_id: Stable catalog key, independent of display order.

        Returns:
            The resident analysis session. Its recording supplies sweep data.

        Raises:
            KeyError: Unknown catalog item.
            RuntimeError: The selected source could not be ingested.
            ValueError: The source changed since first ingestion.
        """
        entry = self.required_entry(item_id)
        if entry is None:
            self._live.move_to_end(item_id)
            return self._live[item_id]

        index, selected = self._locations[item_id]
        groups = self.collection.open_groups(entry)
        keys = [item_key(index, i) for i in range(len(groups))]
        first = item_id not in self._items
        if not groups or (not first and keys != self._groups[index]):
            raise ValueError("Recording groups changed")
        if first:
            # The loader already materialized sibling groups. Reuse them up to
            # the cache limit, keeping the selected group most recent.
            sessions = [AnalysisSession(recording) for recording in groups]
            items = [
                _Item(r.to_row(), _signature(r), {s.sweep_id: s.epochs for s in r.sweeps}, r.metadata)
                for r in groups
            ]
            for i, key in enumerate(keys):
                self._locations[key] = (index, i)
                self._items[key] = items[i]
                self._live[key] = sessions[i]
            self._groups[index] = keys
            self._live.move_to_end(item_id)
        else:
            recording = groups[selected]
            item = self._items[item_id]
            if _signature(recording) != item.signature:
                raise ValueError(f"Recording inputs changed for {item_id}")
            # Loaders allocate fresh UUIDs and ingestion times on every read.
            run = item.run
            assert run is not None
            recording = replace(recording, recording_id=run.recording_id,
                                source=run.provenance.source, metadata=item.metadata)
            self._live[item_id] = AnalysisSession(recording, run=run)
            item.run = None
        self.set_cache_limit(self._limit)
        return self._live[item_id]
