"""Convert typed rows and saved CSVs to DataFrames using their column schemas."""

import csv
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel

_DTYPES = {"integer": "Int64", "number": "Float64", "boolean": "boolean", "string": "string"}
_PARSERS = {"Int64": int, "Float64": float, "boolean": {"True": True, "False": False}.__getitem__, "string": str}


def column_dtypes(schema: dict[str, Any]) -> dict[str, str]:
    """Choose a nullable pandas dtype for each column of a row schema.

    Args:
        schema: JSON schema of one row.

    Returns:
        Dtypes in schema column order.

    Raises:
        ValueError: A column is not a single scalar type, optionally null.
    """
    dtypes = {}
    for key, field in schema["properties"].items():
        values = [item for item in field.get("anyOf", [field]) if item.get("type") != "null"]
        value = values[0] if len(values) == 1 else {}
        if "$ref" in value:
            value = schema["$defs"][value["$ref"].rsplit("/", 1)[-1]]
        if value.get("type") not in _DTYPES:
            raise ValueError(f"Column {key} must be a single number, boolean or text type")
        dtypes[key] = _DTYPES[value["type"]]
    return dtypes


def model_frame(model: type[BaseModel], rows: Sequence[BaseModel]) -> pd.DataFrame:
    """Preserve schema column order and nullable scalar types."""
    dtypes = column_dtypes(model.model_json_schema())
    return pd.DataFrame({key: pd.array([getattr(row, key) for row in rows], dtype=dtypes[key])
                         for key in model.model_fields})


def read_csv_frame(path: Path, schema: dict[str, Any]) -> pd.DataFrame:
    """Read a SanPy2 CSV using its saved schema, without needing the Python model.

    Args:
        path: CSV written by SanPy2, where only a blank cell means null.
        schema: JSON schema of one row.

    Returns:
        Typed columns in schema order.

    Raises:
        ValueError: The CSV columns or values disagree with the schema.
    """
    dtypes = column_dtypes(schema)
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader, None) != list(dtypes):
            raise ValueError(f"Invalid result columns in {path.name}")
        rows = list(reader)
    if any(len(row) != len(dtypes) for row in rows):
        raise ValueError(f"Invalid result row width in {path.name}")
    series = {}
    for i, (key, dtype) in enumerate(dtypes.items()):
        try:
            values = [None if row[i] == "" else _PARSERS[dtype](row[i]) for row in rows]
        except (KeyError, ValueError) as error:
            raise ValueError(f"Invalid value in column {key} of {path.name}") from error
        series[key] = pd.array(values, dtype=dtype)
    return pd.DataFrame(series)
