"""Shared validation policy and display hints for SanPy2 data models."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.fields import FieldInfo


DetectionStatus = Literal["ok", "failed", "excluded", "not_requested"]
DetectionCoverage = Literal["complete", "partial", "failed", "not_run"]


def field_info(description: str, gui_category: str, units: str | None = None,
               gui_axis_label: str | None = None, *, gui_visible_by_default: bool = True, **kwargs: Any) -> Any:
    """Define a Pydantic field with shared schema presentation metadata.

    Category, axis label and initial visibility are presentation hints.
    They never control scientific calculations, validation, persistence or
    export. Always include hidden fields in a full export.

    Args:
        description: Meaning of the field.
        gui_category: Group related fields in a control panel or column chooser.
            This describes fields, not experimental groups of recordings.
        units: Physical units, if applicable.
        gui_axis_label: Suggested plot axis text including units when applicable.
            A shared voltage trace can use a common label instead.
        gui_visible_by_default: Show the column when a viewer first opens. Users
            may reveal hidden identifiers or change their selection.
        **kwargs: Pydantic field options.

    Returns:
        Pydantic field definition.
    """
    return Field(description=description, json_schema_extra={
        "units": units, "gui_category": gui_category, "gui_axis_label": gui_axis_label, "gui_visible_by_default": gui_visible_by_default
    }, **kwargs)


def _field_title(name: str, field: FieldInfo) -> str:
    """Use sentence case and scientific typography unless the model specifies a title."""
    extra = field.json_schema_extra
    units = extra.get("units") if isinstance(extra, dict) else None
    if units and units not in {"ratio", "sample", "samples"}:
        suffix = units.lower().replace("/", "_per_").replace("ω", "ohm")
        name = name.removesuffix("_" + suffix)
    words = name.split("_")
    symbols = {"dvdt": "dV/dt", "vm": "Vm", "std": "SD"}
    for i, word in enumerate(words):
        if word in {"id", "fi", "qc", "ahp", "isi", "rms", "rmse", "nwb", "abf", "dandi", "url"} or (
            word.startswith("hw") and word[2:].isdigit()
        ):
            words[i] = word.upper()
        else:
            words[i] = symbols.get(word, word.capitalize() if i == 0 else word)
    return " ".join(words)


class Model(BaseModel):
    """Validate immutable metadata and exclude non-finite JSON numbers."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False, extra="forbid", field_title_generator=_field_title)
