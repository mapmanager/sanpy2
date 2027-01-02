"""Publish self-contained recording stores and their derived collection index."""

import csv
import json
from collections.abc import Iterator
from contextlib import ExitStack
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory

from sanpy2.native_analysis.run import AnalysisRun
from sanpy2._storage import _csv_write, _write_schemas, compress_pool
from sanpy2.analysis.pooling import Fragment, POOL_MODELS
from sanpy2.discovery import BatchReportRow, CollectionIndex, TableLink, WaveformBackend, _publish_index
from sanpy2.nicepool.layouts import DefaultLayout, Layout, default_presets, layout_path, save_layout
from sanpy2.nicepool.presets import Presets, preset_path, write_presets
from sanpy2.native import NativeStore
from sanpy2.recording import Recording, SavedRecordingRow


def save_group(root: Path, entry_index: int, group_index: int, recording: Recording,
               backend: WaveformBackend, run: AnalysisRun | None = None) -> Path:
    """Publish the complete recording and optional analysis together."""
    path = root / "recordings" / f"entry-{entry_index:06d}-group-{group_index:03d}.zarr"
    with TemporaryDirectory(dir=root, prefix=".staging-") as staging:
        store = NativeStore(Path(staging) / path.name)
        store.create(recording, waveform_backend=backend)
        if run is not None:
            store.append_run(run)
        store.path.rename(path)
    return path


def collection_row(root: Path, path: Path, run_id: str | None) -> SavedRecordingRow:
    """Derive one summary from persisted metadata without reading samples."""
    row = NativeStore(path).read_metadata(run_id=run_id)
    return SavedRecordingRow.from_row(row, (path.relative_to(root) / "sanpy2.json").as_posix())


def table_link(name: str) -> TableLink:
    """Resolve both links from the collection index."""
    return TableLink(path=f"sanpy2/{name}.csv", schema_path=f"sanpy2/schemas/{name}.json")


def publish_collection(root: Path, rows: list[SavedRecordingRow], *, visibility: dict[str, bool], layouts: dict[str, Layout],
                       presets: dict[str, Presets], batch: bool = False) -> None:
    """Publish discovery last. Only an analysis batch has an execution report."""
    schemas = {"collection": SavedRecordingRow, "collection_index": CollectionIndex}
    tables = {"collection": table_link("collection")}
    if batch:
        schemas["batch_report"] = BatchReportRow
        tables["batch_report"] = table_link("batch_report")
    _write_schemas(root / "sanpy2/schemas", schemas)
    _csv_write(root / tables["collection"].path, SavedRecordingRow, rows)
    write_visibility(root, visibility)
    for name, state in layouts.items():
        save_layout(root, layout_path(name), state)
    for name in POOL_MODELS:
        write_presets(root, name, presets[name] if name in presets else default_presets(name))
    write_pools(root, rows, tables)
    _publish_index(root, CollectionIndex(tables=tables))


def _fragments(root: Path, rows: list[SavedRecordingRow]) -> Iterator[Fragment]:
    """Load only selected results and epoch annotations."""
    for row in rows:
        if row.run_id is None:
            continue
        link = (root / row.discovery_path).resolve()
        if not link.is_relative_to(root.resolve()) or link.name != "sanpy2.json":
            raise ValueError("Invalid recording discovery path")
        store = NativeStore(link.parent)
        run = store.read_run(row.run_id)
        yield Fragment(row, run, store.read_epochs())


def write_pools(root: Path, rows: list[SavedRecordingRow], tables: dict[str, TableLink]) -> None:
    """Stream one selected run at a time into staged CSVs without loading waveforms.

    Remove the links when no recording has a selected run. The caller deletes
    the CSVs after publishing the index.
    """
    fragments = _fragments(root, rows)
    first = next(fragments, None)
    if first is None:
        for name in POOL_MODELS:
            tables.pop(f"pooled_{name}", None)
        return
    defaults = {name: DefaultLayout(name) for name in POOL_MODELS
                if not (root / layout_path(name)).exists()}
    folder = root / "sanpy2/pooled"
    folder.mkdir(exist_ok=True)
    _write_schemas(root / "sanpy2/schemas", {f"pooled_{k}": v for k, v in POOL_MODELS.items()},
                   overwrite=True)  # Viewers take the column order from the schema.
    with TemporaryDirectory(dir=folder) as tmp:
        with ExitStack() as stack:
            writers = {}
            for name, model in POOL_MODELS.items():
                path = Path(tmp) / f"{name}.csv"
                stream = stack.enter_context(path.open("w", newline="", encoding="utf-8"))
                writers[name] = csv.DictWriter(stream, fieldnames=list(model.model_fields))
                writers[name].writeheader()
                tables[f"pooled_{name}"] = TableLink(path=f"sanpy2/pooled/{path.name}",
                                                     schema_path=f"sanpy2/schemas/pooled_{name}.json",
                                                     nicepool_state_path=layout_path(name),
                                                     nicepool_presets_path=preset_path(name)
                                                     if (root / preset_path(name)).exists() else None)
            for fragment in chain((first,), fragments):
                for name, writer in writers.items():
                    for result in fragment.rows(name):
                        values = result.model_dump(mode="json")
                        if name in defaults:
                            defaults[name].observe(values)
                        writer.writerow(values)
        for name, default in defaults.items():
            save_layout(root, layout_path(name), default.resolve())
        for path in Path(tmp).iterdir():
            path.replace(folder / path.name)
    for name in POOL_MODELS:
        key = f"pooled_{name}"
        tables[key] = tables[key].model_copy(update={"gzip_path": compress_pool(root, name)})


def write_visibility(root: Path, visibility: dict[str, bool]) -> None:
    """Publish presentation preferences without modifying the shared model."""
    schema = SavedRecordingRow.collection_schema(visibility)
    with TemporaryDirectory(dir=root) as tmp:
        path = Path(tmp) / "collection.json"
        path.write_text(json.dumps(schema, indent=2), encoding="utf-8")
        path.replace(root / "sanpy2/schemas/collection.json")
