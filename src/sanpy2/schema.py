"""Shared validation policy and display hints for SanPy2 data models."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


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


class Model(BaseModel):
    """Validate immutable metadata and exclude non-finite JSON numbers."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False, extra="forbid")
