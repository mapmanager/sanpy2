"""Keep NicePool's versioned JSON independent of the scientific models."""

import json
from collections.abc import Iterable
from copy import deepcopy
from importlib.resources import files
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

Layout = dict[str, Any]
_PACKAGE = files(__package__)
_STYLES = json.loads(_PACKAGE.joinpath("defaults/plots.json").read_bytes())
_DEFINITIONS = json.loads(_PACKAGE.joinpath("presets.json").read_bytes())


def layout_path(name: str) -> str:
    """Resolve a collection-relative path for a built-in table."""
    if name not in _DEFINITIONS:
        raise ValueError(f"Unknown NicePool table: {name}")
    return f"sanpy2/nicepool/{name}.json"


def _workspace(plots: list[list[str]], **options: Any) -> Layout:
    """Expand plot types and axes into four independent NicePool slots."""
    layout = {1: "1x1", 2: "1x2", 3: "2x2", 4: "2x2"}[len(plots)]
    slots = []
    for kind, x, *ys in plots:
        # Histograms use only X, but NicePool validates both columns.
        slots.append({**_STYLES["shared"], **_STYLES[kind], **options,
                      "plotType": kind, "xColumn": x, "yColumn": ys[0] if ys else x})
    return {"schemaVersion": 1, "layout": layout, "activePlotIndex": 0,
            "plots": [deepcopy(slots[i % len(slots)]) for i in range(4)]}


def get_default_layout(name: str) -> Layout:
    """Return an independent initial workspace before data-specific adjustments."""
    layout_path(name)
    return _workspace(**_DEFINITIONS[name]["Default"])


def default_presets(name: str) -> dict[str, Layout]:
    """Return additional independent workspaces in menu order."""
    return {title: _workspace(**spec) for title, spec in _DEFINITIONS.get(name, {}).items()
            if title != "Default"}


def file_table_layout(columns: list[str]) -> Layout:
    """Show up to four numeric script columns grouped by recording."""
    return _workspace([["swarm", "sweep_count", y] for y in columns[:4] or ["sweep_count"]])


def validate_layout(layout: Layout) -> None:
    """Reject incomplete NicePool workspace envelopes before saving."""
    if (not isinstance(layout, dict) or layout.get("schemaVersion") != 1
            or not isinstance(layout.get("layout"), str)
            or not isinstance(layout.get("plots"), list) or len(layout["plots"]) != 4
            or not all(isinstance(p, dict) for p in layout["plots"])):
        raise ValueError("Expected NicePool workspace state version 1 with four plots")


def layout_columns(layout: Layout) -> set[str]:
    """Return every column a layout uses, including in hidden plots and filters.

    Args:
        layout: Complete NicePool state.

    Returns:
        Column names that NicePool requires in the table.
    """
    columns = set()
    for plot in layout["plots"]:
        columns.update(plot.get(key) for key in ("xColumn", "yColumn", "groupColumn", "colorColumn"))
        columns.update(plot.get("preFilters") or ())
    return columns - {None}


def save_layout(root: Path, relative: str, layout: Layout | list[Layout]) -> None:
    """Replace one JSON document without exposing a partial write.

    Args:
        root: Collection directory.
        relative: Layout path inside the collection, such as from layout_path.
        layout: Complete NicePool state.
    """
    path = root / relative
    path.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        staged.write_text(json.dumps(layout, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        staged.replace(path)


class CollectionLayouts:
    """Share the same editing API before analysis and after opening an export."""

    _layouts: dict[str, Layout]
    _root: Path | None = None

    def _layout_path(self, name: str) -> str:
        """Resolve a table name to its layout file, rejecting unknown tables.

        Args:
            name: Pooled table name without the pooled_ prefix.

        Returns:
            Path relative to the collection.

        Raises:
            ValueError: Unknown table.
        """
        return layout_path(name)

    def get_nicepool_layout(self, name: str, *, rows: Iterable[dict[str, Any]] | None = None) -> Layout:
        """Return a detached layout, preserving explicit overrides.

        Args:
            name: Pooled table name.
            rows: Optional measurements for the same default axis and filter
                choices used during native export.

        Returns:
            Saved, customized or default workspace state.
        """
        relative = self._layout_path(name)
        if self._root is not None:
            path = self._root / relative
            if path.exists():
                return json.loads(path.read_bytes())
        elif name in self._layouts:
            return deepcopy(self._layouts[name])
        if rows is not None:
            default = DefaultLayout(name)
            for row in rows:
                default.observe(row)
            return default.resolve()
        return get_default_layout(name)

    def update_nicepool_layout(self, name: str, layout: Layout) -> None:
        """Set an explicit workspace for future exports or persist it immediately on disk.

        Args:
            name: Pooled table name without the pooled_ prefix.
            layout: Complete NicePool state, including any manuscript-specific filters.

        Raises:
            ValueError: Unknown pool or invalid workspace envelope.
        """
        relative = self._layout_path(name)
        validate_layout(layout)
        if self._root is not None:
            save_layout(self._root, relative, layout)
        else:
            self._layouts[name] = json.loads(json.dumps(layout, allow_nan=False))


# Alternate axes when no row contains both requested measurements.
_ALTERNATES = {
    ("start_s", "command_level_pa"): ("start_s", "stop_s"),
    ("sweep_id", "command_level_pa"): ("sweep_id", "epoch_id"),
}

# Metadata that can separate recordings, in order of preference.
_GROUPS = ("cell_type", "genotype", "condition", "treatment", "species", "sex")


class DefaultLayout:
    """Resolve optional axes and groups while streaming rows, without a second CSV pass.

    Plots of fi and spikes share the first metadata column that separates the
    rows into at least two groups. Each file plot takes the next such column.
    Without one, plots keep separating individual recordings.
    """

    def __init__(self, name: str) -> None:
        self.state = get_default_layout(name)
        self.name = name
        self.filter_seal = name == "passive"
        self.ungrouped: dict[str, set[Any]] = (
            {column: set() for column in _GROUPS} if name in ("file", "fi", "spikes") else {})
        self.groups: set[str] = set()
        self.pending = []
        for plot in self.state["plots"]:
            x = plot["xColumn"] if plot["plotType"] == "scatter" else None
            y = plot["yColumn"]
            alternate = _ALTERNATES.get((x, y))
            if alternate:
                self.pending.append((plot, x, y, alternate))

    def observe(self, row: dict[str, Any]) -> None:
        """Note which groups occur and which preferred axes can be plotted."""
        for column, seen in list(self.ungrouped.items()):
            value = row.get(column)
            if value not in (None, ""):
                seen.add(value)
            if len(seen) > 1:
                self.groups.add(column)
                del self.ungrouped[column]
        if self.filter_seal and row["role"] == "seal_test":
            self.filter_seal = False
        if self.pending:
            self.pending = [item for item in self.pending if not all(
                row.get(k) is not None and isfinite(row[k]) for k in item[1:3] if k)]

    def resolve(self) -> Layout:
        """Apply groups found in the rows and fallbacks for panels lacking measurements."""
        self._apply_groups()
        if self.filter_seal:
            for plot in self.state["plots"]:
                plot["preFilters"] = {}
        for plot, _, _, (x, y) in self.pending:
            if x:
                plot["xColumn"] = x
            plot["yColumn"] = y
        return self.state

    def _apply_groups(self) -> None:
        """Separate swarms with means, or color and label scattered spikes."""
        groups = [column for column in _GROUPS if column in self.groups]
        plots = [plot for plot in self.state["plots"] if plot["plotType"] != "histogram"]
        for index, plot in enumerate(plots if groups else []):
            if self.name == "file" and index >= len(groups):
                break
            column = groups[index if self.name == "file" else 0]
            if plot["plotType"] == "swarm":
                plot.update(groupColumn=column, colorColumn=column, showMean=True)
            else:
                # Spikes are not independent, so their mean would favor active recordings.
                plot.update(colorColumn=column, showLegend=True, legendPosition="top")
