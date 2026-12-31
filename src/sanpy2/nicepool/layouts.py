"""Keep NicePool's versioned JSON independent of the scientific models."""

import json
from collections.abc import Iterable
from copy import deepcopy
from importlib.resources import files
from itertools import cycle
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

Layout = dict[str, Any]
_DEFAULTS = files(__package__).joinpath("defaults")
_NAMES = {p.name[:-5] for p in _DEFAULTS.iterdir() if p.name.endswith(".json")}


# Reuse the scatter workspace styling for native measurements.
_AXES = {
    "sweeps": [("sweep_id", "spike_count")],
    "passive": [("baseline_mv", "input_resistance_mohm"), ("baseline_mv", "tau_s"),
                ("input_resistance_mohm", "tau_s"), ("tau_s", "tau_fit_rmse_mv")],
    "qc": [("sweep_id", y) for y in ("pre_rms_mv", "post_rms_mv", "delta_vm_mv", "delta_rms_mv")],
    "fi_steps": [("delta_current_pa", y) for y in ("frequency_hz", "first_spike_latency_s",
                                                   "first_last_frequency_ratio", "first_second_frequency_ratio")],
    "fi": [("sweep_count", y) for y in ("observed_rheobase_pa", "fi_slope_hz_per_pa",
                                        "max_frequency_hz", "fi_r_squared")],
    "issues": [("sweep_id", "sweep_id")],
}


def layout_path(name: str) -> str:
    """Return a collection-relative path for a known pool."""
    if name not in _NAMES and name not in _AXES:
        raise ValueError(f"Unknown NicePool table: {name}")
    return f"sanpy2/nicepool/{name}.json"


def get_default_layout(name: str) -> Layout:
    """Return an independent, editable NicePool workspace for one pool.

    Args:
        name: Pooled table name.

    Returns:
        Complete JSON-compatible state before protocol-specific fallbacks.
    """
    layout_path(name)
    axes = _AXES.get(name)
    template = name
    if axes:
        template = "file" if name in ("fi", "issues") else "spikes"
    state = json.loads(_DEFAULTS.joinpath(f"{template}.json").read_bytes())
    for plot in state["plots"]:
        plot["showHover"] = False
        plot["showLegend"] = False
    if name == "file":
        for plot, (kind, x, y) in zip(state["plots"], (
            ("scatter", "sweep_count", "spike_count"),
            ("histogram", "spike_count", "spike_count"),
            ("histogram", "sweep_count", "sweep_count"),
            ("scatter", "detection_success_count", "spike_count"),
        ), strict=True):
            plot.update(plotType=kind, xColumn=x, yColumn=y, groupColumn=None, colorColumn=None)
    if axes:
        # NicePool validates four slots even when the layout shows only one.
        state["layout"] = {1: "1x1", 2: "1x2", 4: "2x2"}[len(axes)]
        for plot, (x, y) in zip(state["plots"], cycle(axes)):
            plot.update(xColumn=x, yColumn=y)
            if name == "issues":
                plot["groupColumn"] = "owner"
            if name == "passive":
                plot["preFilters"] = {"role": "seal_test"}
    return state


def file_table_layout(columns: list[str]) -> Layout:
    """Plot the first four numeric columns of a table added by a script.

    Args:
        columns: Numeric columns in table order. Without any, plot sweep_count.

    Returns:
        Complete JSON-compatible state in the style of the FI table.
    """
    state = get_default_layout("fi")
    shown = columns[:4] or ["sweep_count"]
    state["layout"] = {1: "1x1", 2: "1x2"}.get(len(shown), "2x2")
    for plot, column in zip(state["plots"], cycle(shown)):
        plot["yColumn"] = column
    return state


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


class DefaultLayout:
    """Resolve optional axes while streaming rows, without a second CSV pass."""

    def __init__(self, name: str) -> None:
        self.state = get_default_layout(name)
        self.filter_seal = name == "passive"
        self.pending = []
        for plot in self.state["plots"]:
            x = plot["xColumn"] if plot["plotType"] == "scatter" else None
            y = plot["yColumn"]
            alternate = _ALTERNATES.get((x, y))
            if alternate:
                self.pending.append((plot, x, y, alternate))

    def observe(self, row: dict[str, Any]) -> None:
        """Keep the preferred axes whenever at least one row can be plotted."""
        if self.filter_seal and row["role"] == "seal_test":
            self.filter_seal = False
        if self.pending:
            self.pending = [item for item in self.pending if not all(
                row.get(k) is not None and isfinite(row[k]) for k in item[1:3] if k)]

    def resolve(self) -> Layout:
        """Apply fallbacks only to panels lacking measurements."""
        if self.filter_seal:
            for plot in self.state["plots"]:
                plot["preFilters"] = {}
        for plot, _, _, (x, y) in self.pending:
            if x:
                plot["xColumn"] = x
            plot["yColumn"] = y
        return self.state
