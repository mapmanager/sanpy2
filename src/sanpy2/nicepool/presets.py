"""Validate and store ordered NicePool version-one workspaces."""

import json
from pathlib import Path
from typing import Iterable

from sanpy2.nicepool.layouts import Layout, layout_columns, save_layout, validate_layout

Presets = dict[str, Layout]


def validate_presets(presets: Presets, columns: Iterable[str]) -> None:
    """Check names, layout envelopes and column references before any write."""
    available = set(columns) - {"row_id"}
    for title, state in presets.items():
        if not isinstance(title, str) or not title.strip() or title != title.strip() or title == "Default":
            raise ValueError("Use a nonblank, trimmed preset name other than Default")
        validate_layout(state)
        missing = layout_columns(state) - available
        if missing:
            raise ValueError(f"Preset {title!r} uses missing columns: {sorted(missing)}")
    json.dumps(presets, allow_nan=False)


def preset_list(presets: Presets) -> list[Layout]:
    """Use the same ordered NicePool documents for live sessions and exports."""
    return [{"schemaVersion": 1, "name": title, "state": state} for title, state in presets.items()]


def preset_path(name: str) -> str:
    """Return the sidecar location for an already validated pool name."""
    return f"sanpy2/nicepool/{name}.presets.json"


def read_presets(root: Path, name: str) -> Presets:
    """Reject duplicate names instead of silently replacing a layout."""
    path = root / preset_path(name)
    if not path.exists():
        return {}
    result = {}
    for item in json.loads(path.read_bytes()):
        if item["schemaVersion"] != 1 or item["name"] in result:
            raise ValueError(f"Invalid or duplicate NicePool preset in {path.name}")
        result[item["name"]] = item["state"]
    return result


def write_presets(root: Path, name: str, presets: Presets) -> None:
    """Store additional workspaces for one validated table."""
    if presets:
        save_layout(root, preset_path(name), preset_list(presets))
