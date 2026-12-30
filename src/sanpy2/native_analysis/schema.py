"""Native feature groups shared by settings, results and diagnostics."""

from typing import Any

from sanpy2.schema import field_info

_CATEGORIES = {
    "filter": "Filter", "detection": "Detection", "onset": "Onset", "peak": "Peak",
    "upstroke": "Upstroke", "downstroke": "Downstroke", "widths": "Widths",
    "trough": "Trough", "fast_ahp": "Fast AHP", "passive": "Passive", "qc": "QC",
}


def feature_info(description: str, group: str, *args: Any, **kwargs: Any) -> Any:
    """Attach a stable group key alongside the display category.

    Args:
        description: Meaning of the field.
        group: Machine-readable feature family.
        *args: Units and optional axis label.
        **kwargs: Additional field options.

    Returns:
        Field definition with native schema metadata.
    """
    field = field_info(description, _CATEGORIES[group], *args, **kwargs)
    field.json_schema_extra["feature_group"] = group
    return field
