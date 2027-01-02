"""Project recording-local results into flat, independently plottable collection tables."""

from dataclasses import dataclass
from typing import Any, Iterable, Iterator

import pandas as pd
from pydantic import ConfigDict, create_model

from sanpy2.native_analysis.run import AnalysisRun, SweepResult
from sanpy2.native_analysis.tables import ROW_MODELS, iter_rows
from sanpy2.epochs import Epoch, EpochTable
from sanpy2.recording import ExperimentalMetadata, RecordingRow, SavedRecordingRow
from sanpy2.schema import Model, field_info
from sanpy2.tables import model_frame


def item_key(index: int, group: int = 0) -> str:
    """Use catalog position before sorting or filtering, including multi-group sources."""
    return f"R{index + 1:06d}" + (f"G{group + 1}" if group else "")


def _pool_axes(schema: dict[str, Any]) -> None:
    """Give each pooled column a standalone axis, keeping trace overlays unchanged."""
    for field in schema["properties"].values():
        units = field.get("units")
        if units and units != "ratio":
            field["gui_axis_label"] = f"{field['title']} ({units})"
        elif not field.get("gui_axis_label"):
            field["gui_axis_label"] = field["title"]


class _PoolRow(Model):
    """Base of every pooled row. It has no columns, so that _model can order them all."""

    model_config = ConfigDict(json_schema_extra=_pool_axes)


class PoolIdentity(ExperimentalMetadata):
    """Shared plotting and selection columns for every pooled row."""

    row_id: str = field_info("Unique row within this pool.", "Identity", gui_visible_by_default=False)
    item_id: str = field_info("Key that joins the tables of one collection. It can change when files are added.", "Identity", gui_axis_label="Recording")
    recording_id: str = field_info("Original recording ID.", "Identity", gui_visible_by_default=False)
    run_id: str = field_info("Selected analysis run.", "Identity", gui_visible_by_default=False)


_SUMMARY_FIELDS = {"filename", "format", "electrode_id", "sweep_count", "detection_coverage"}


def _model(name: str, result: type[Model]) -> type[Model]:
    """Build a pooled row, with the columns that are specific to the table near the start.

    The filename comes first, then the columns of the result, the other file
    columns, the experimental metadata and the internal IDs. Source field
    definitions are reused so display hints and nullability stay in sync.
    """
    summary = {k: v for k, v in RecordingRow.model_fields.items() if k in _SUMMARY_FIELDS}
    own = dict(result.model_fields)
    if result is Epoch:
        own = {"sweep_id": SweepResult.model_fields["sweep_id"], **own}
    metadata = ExperimentalMetadata.model_fields
    ids = {k: own.get(k, v) for k, v in PoolIdentity.model_fields.items() if k not in metadata}
    fields = {"filename": summary["filename"]}
    fields.update((k, v) for k, v in own.items() if k not in ids)
    for group in (summary, metadata, ids):
        for key, field in group.items():
            fields.setdefault(key, field)
    return create_model(name, __base__=_PoolRow, **{k: (v.annotation, v) for k, v in fields.items()})


_RESULTS = {**ROW_MODELS, "epochs": Epoch}
POOL_MODELS = {
    name: _model(f"Pooled{_RESULTS[name].__name__}", _RESULTS[name])
    for name in ("file", "sweeps", "epochs", "spikes", "passive", "fi_steps", "fi", "qc", "issues")
}


@dataclass(frozen=True)
class Fragment:
    """Keep immutable measurements separate from the editable recording summary."""

    row: RecordingRow | SavedRecordingRow
    run: AnalysisRun
    epochs: dict[int, EpochTable]

    def rows(self, name: str) -> Iterator[Model]:
        """Join current annotations only when exporting or displaying this recording."""
        common = self.row.model_dump(include=set(PoolIdentity.model_fields) | _SUMMARY_FIELDS)
        if name == "epochs":
            values = (dict(epoch.model_dump(), sweep_id=i)
                      for i, table in self.epochs.items() for epoch in table.epochs)
        else:
            values = (result.model_dump() for result in iter_rows(self.run, name))
        for value in values:
            key = self.row.item_id
            if value.get("sweep_id") is not None:
                key += f":S{value['sweep_id']}"
            if name == "issues":
                key += f":{value['owner']}:E{value['epoch_id']}:P{value['spike_id']}:I{value['issue_id']}"
            elif name == "spikes":
                key += f":P{value['spike_id']}"
            elif name in ("passive", "epochs"):
                key += f":E{value['epoch_id']}"
            yield POOL_MODELS[name].model_validate({**common, **value, "row_id": key})


@dataclass(frozen=True)
class PooledTable:
    """One JSON-ready snapshot of pooled rows, their schema and NicePool layout."""

    data: list[dict[str, Any]]
    schema: dict[str, Any]
    layout: dict[str, Any]
    presets: list[dict[str, Any]]


@dataclass(frozen=True)
class PooledTables:
    """Independent snapshots. Request fresh tables after changing annotations or runs."""

    file: pd.DataFrame
    sweeps: pd.DataFrame
    spikes: pd.DataFrame
    passive: pd.DataFrame
    epochs: pd.DataFrame
    qc: pd.DataFrame
    fi_steps: pd.DataFrame
    fi: pd.DataFrame
    issues: pd.DataFrame

    @classmethod
    def from_fragments(cls, fragments: Iterable[Fragment]) -> "PooledTables":
        """Combine selected runs in catalog order, preserving empty table schemas."""
        items = tuple(fragments)
        return cls(**{name: model_frame(model, [r for f in items for r in f.rows(name)])
                      for name, model in POOL_MODELS.items()})
