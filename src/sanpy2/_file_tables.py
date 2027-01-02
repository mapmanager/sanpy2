"""Store tables that a script adds to a saved collection, one row per analyzed file.

SanPy2 calculates its own pooled tables and can rebuild them at any time. An
added table holds values that only the script knows how to calculate, so SanPy2
stores them, keeps the shared columns current and drops rows that are out of date.

On disk an added table looks like a built-in one: a CSV in sanpy2/pooled, a
JSON schema in sanpy2/schemas and a NicePool layout, linked from sanpy2.json.
SavedCollection.save_file_table and get_file_table are the public API.
"""

import csv
import json
import logging
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from sanpy2._storage import _write_schemas, compress_pool
from sanpy2.analysis.pooling import _SUMMARY_FIELDS, POOL_MODELS, PoolIdentity, _model
from sanpy2.discovery import TableLink
from sanpy2.nicepool.layouts import file_table_layout, layout_columns, save_layout
from sanpy2.nicepool.presets import preset_path, read_presets, validate_presets
from sanpy2.recording import SavedRecordingRow
from sanpy2.schema import Model
from sanpy2.tables import model_frame

logger = logging.getLogger(__name__)

SHARED_COLUMNS = frozenset(PoolIdentity.model_fields) | _SUMMARY_FIELDS
"""Columns SanPy2 fills in for every pooled row. A script cannot define these."""


def is_file_table(name: str, tables: Mapping[str, TableLink]) -> bool:
    """Tell an added table apart from a built-in or missing one.

    Args:
        name: Table name without the pooled_ prefix.
        tables: Links from the collection index.

    Returns:
        True when the collection has an added table with this name.
    """
    return name not in POOL_MODELS and f"pooled_{name}" in tables


def file_table_model(name: str, model: type[Model]) -> type[Model]:
    """Combine the shared columns with the columns defined by a script.

    Args:
        name: Table name without the pooled_ prefix.
        model: Defines only the new columns.

    Returns:
        Row model for the complete table. The filename comes first, then the
        new columns, then the other shared columns.

    Raises:
        ValueError: Invalid or built-in name, or a column that is already
            shared or not defined with field_info.
    """
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise ValueError(f"Use lowercase letters, digits and underscores in a table name: {name!r}")
    if name in POOL_MODELS:
        raise ValueError(f"{name} is a built-in table")
    if not isinstance(model, type) or not issubclass(model, Model) or not model.model_fields:
        raise ValueError("Define the new columns in a subclass of sanpy2.schema.Model")
    used = SHARED_COLUMNS & model.model_fields.keys()
    if used:
        raise ValueError(f"Columns already used by SanPy2: {sorted(used)}")
    for key, field in model.model_fields.items():
        extra = field.json_schema_extra
        if not isinstance(extra, dict) or "gui_category" not in extra:
            raise ValueError(f"Define column {key} with sanpy2.schema.field_info")
    return _model(f"Pooled{model.__name__}", model)


def write_file_table(root: Path, name: str, model: type[Model], values: Mapping[str, Model],
                     rows: Iterable[SavedRecordingRow], tables: dict[str, TableLink]) -> None:
    """Write the CSV, schema and first layout of an added table, then add its link.

    All rows are checked before any file is written. An existing layout is
    kept unless it uses a column that the table no longer has.

    Args:
        root: Collection directory.
        name: Table name without the pooled_ prefix.
        model: Defines only the new columns.
        values: One model instance per file, keyed by recording ID.
        rows: Current collection summary, which sets the row order.
        tables: Links from the collection index, updated in place.

    Raises:
        KeyError: Unknown recording ID.
        ValueError: Invalid name, model or row, a file without analysis, or a
            column that is not a single number, boolean or text type.
    """
    joined = file_table_model(name, model)
    if not values:
        raise ValueError(f"No rows for table {name}")
    current = {row.recording_id: row for row in rows}
    unknown = values.keys() - current.keys()
    if unknown:
        raise KeyError(f"Unknown recording IDs: {sorted(unknown)}")
    results = []
    for recording_id, row in current.items():
        if recording_id not in values:
            continue
        value = values[recording_id]
        if not isinstance(value, model):
            raise ValueError(f"Expected a {model.__name__} for {row.filename}")
        if row.run_id is None:
            raise ValueError(f"{row.filename} has no analysis")
        result = value.model_dump()
        if "" in result.values():
            raise ValueError("Use None instead of an empty string")
        results.append(joined.model_validate({**_shared_values(row), **result}))
    try:
        frame = model_frame(joined, results)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Each column must hold a single number, boolean or text type") from error

    presets = read_presets(root, name)
    validate_presets(presets, joined.model_fields)
    link = TableLink(nicepool_presets_path=preset_path(name) if presets else None,
                     path=f"sanpy2/pooled/{name}.csv", schema_path=f"sanpy2/schemas/pooled_{name}.json",
                     nicepool_state_path=f"sanpy2/nicepool/{name}.json")
    _write_schemas(root / "sanpy2/schemas", {f"pooled_{name}": joined}, overwrite=True)
    _write_records(root / link.path, list(joined.model_fields),
                   [result.model_dump(mode="json") for result in results])
    link = link.model_copy(update={"gzip_path": compress_pool(root, name)})
    layout = root / link.nicepool_state_path
    missing = layout_columns(json.loads(layout.read_bytes())) - joined.model_fields.keys() if layout.exists() else set()
    if missing:
        logger.warning("Replacing the NicePool layout of table %s, which uses missing columns: %s", name, sorted(missing))
    if missing or not layout.exists():
        numeric = list(frame[list(model.model_fields)].select_dtypes("number"))
        save_layout(root, link.nicepool_state_path, file_table_layout(numeric))
    tables[f"pooled_{name}"] = link


def refresh_file_tables(root: Path, rows: Iterable[SavedRecordingRow], tables: dict[str, TableLink]) -> None:
    """Bring every added table up to date after metadata or analysis changes.

    Shared columns are copied from the current summary. A row is dropped when
    the analysis it was derived from is no longer selected, because SanPy2
    cannot recalculate it. The link is removed with the last row, and the
    caller deletes the CSV after publishing the index. The layout stays, so
    saving the table again shows the same plots.

    Args:
        root: Collection directory.
        rows: Current collection summary.
        tables: Links from the collection index, updated in place.
    """
    current = {row.recording_id: row for row in rows}
    names = [key.removeprefix("pooled_") for key in tables if key.startswith("pooled_")]
    for name in names:
        if not is_file_table(name, tables):
            continue
        path = root / f"sanpy2/pooled/{name}.csv"
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            columns = list(reader.fieldnames or ())
            records = [{**record, **_shared_values(current[record["recording_id"]])} for record in reader
                       if current[record["recording_id"]].run_id == record["run_id"]]
        if records:
            _write_records(path, columns, records)
            key = f"pooled_{name}"
            tables[key] = tables[key].model_copy(update={"gzip_path": compress_pool(root, name)})
        else:
            del tables[f"pooled_{name}"]


def _shared_values(row: SavedRecordingRow) -> dict[str, Any]:
    """Return the shared columns of one file.

    Args:
        row: Current summary of the file.

    Returns:
        CSV-ready values. The row ID is the item ID, which is unique per file.
    """
    return {**row.model_dump(mode="json", include=set(SHARED_COLUMNS)), "row_id": row.item_id}


def _write_records(path: Path, columns: list[str], records: list[dict[str, Any]]) -> None:
    """Replace a CSV without exposing a partial write.

    Args:
        path: Destination, whose folder is created when missing.
        columns: Header in column order.
        records: One dictionary per row. None becomes a blank cell.
    """
    path.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        with staged.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(records)
        staged.replace(path)
