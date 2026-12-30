"""Convert typed rows to DataFrames using their column schemas."""

from collections.abc import Sequence

import pandas as pd
from pydantic import BaseModel


def model_frame(model: type[BaseModel], rows: Sequence[BaseModel]) -> pd.DataFrame:
    """Preserve schema column order and nullable scalar types."""
    schema = model.model_json_schema()
    series = {}
    dtypes = {"integer": "Int64", "number": "Float64", "boolean": "boolean", "string": "string"}
    for key in model.model_fields:
        field = schema["properties"][key]
        alternatives = field.get("anyOf", [field])
        value = next(item for item in alternatives if item.get("type") != "null")
        if "$ref" in value:
            value = schema["$defs"][value["$ref"].rsplit("/", 1)[-1]]
        series[key] = pd.array([getattr(row, key) for row in rows], dtype=dtypes[value["type"]])
    return pd.DataFrame(series)
