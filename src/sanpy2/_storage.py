"""Shared CSV encoding and schema snapshots for SanPy2 exports."""

import csv
import gzip
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

COMPRESS_BYTES = 1_000_000
"""Smallest pooled CSV worth a compressed copy. Smaller files already load quickly."""


def _csv_write(path: Path, model, rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(model.model_fields))
        writer.writeheader()
        for row in rows:
            values = row.model_dump()
            if any(value == "" for value in values.values()):
                raise ValueError("Empty result strings are reserved for CSV nulls")
            writer.writerow(values)


def _csv_read(path: Path, model) -> tuple:
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        headers = reader.fieldnames
        fields = model.model_fields
        # Check length too, since a set alone would hide duplicate headers.
        if headers is None or len(headers) != len(fields) or set(headers) != fields.keys():
            raise ValueError(f"Invalid result columns in {path.name}")
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Invalid result row width in {path.name}")
            rows.append(model.model_validate({key: None if value == "" else value
                                              for key, value in row.items()}))
        return tuple(rows)


def _write_schemas(schemas: Path, models: dict[str, type], *, overwrite: bool = False) -> None:
    """Write JSON row schemas, keeping existing files unless told to overwrite.

    Args:
        schemas: Destination directory.
        models: Row models keyed by schema name.
        overwrite: Replace existing files, for a table whose columns can change.
    """
    missing = {name: model for name, model in models.items()
               if overwrite or not (schemas / f"{name}.json").is_file()}
    if not missing:
        return
    schemas.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=schemas.parent) as tmp:
        for name, model in missing.items():
            staged = Path(tmp) / f"{name}.json"
            staged.write_text(json.dumps(model.model_json_schema(), indent=2, allow_nan=False), encoding="utf-8")
            staged.replace(schemas / staged.name)


def compress_pool(root: Path, name: str) -> str | None:
    """Write a gzip copy beside a large pooled CSV, for faster downloads.

    The same CSV always gives the same bytes, so an unchanged table needs no
    new upload.

    Args:
        root: Collection directory.
        name: Table name without the pooled_ prefix.

    Returns:
        Path of the copy relative to the collection, or None for a small table.
    """
    source = root / f"sanpy2/pooled/{name}.csv"
    if source.stat().st_size < COMPRESS_BYTES:
        return None
    target = source.with_name(f"{name}.csv.gz")
    with TemporaryDirectory(dir=source.parent) as tmp:
        staged = Path(tmp) / target.name
        with source.open("rb") as stream, staged.open("wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", compresslevel=6, fileobj=raw, mtime=0) as copy:
                shutil.copyfileobj(stream, copy)
        staged.replace(target)
    return target.relative_to(root).as_posix()
