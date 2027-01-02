"""Save, read and refresh tables that a script adds to a collection."""

import json
import runpy
from pathlib import Path
from typing import Literal

import jsonschema
import numpy as np
import pandas as pd
from pyabf.abfWriter import writeABF1
import pytest

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.analysis.pooling import POOL_MODELS
from sanpy2.collection import RecordingCollection, SavedCollection
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.nicepool.layouts import file_table_layout, get_default_layout, layout_columns
from sanpy2.schema import Model, field_info


class ExampleRow(Model):
    """Cover every supported column type."""

    peak_mv: float | None = field_info("Peak voltage.", "Example", "mV", default=None)
    sweep_total: int | None = field_info("Sweeps used.", "Example", default=None)
    usable: bool | None = field_info("Script decision.", "Example", default=None)
    label: Literal["NA", "high"] | None = field_info("Script label.", "Example", default=None)


@pytest.fixture
def saved(tmp_path: Path) -> SavedCollection:
    """Analyze two quiet recordings, with metadata that is easy to misread as numbers."""
    for name in ("a", "b"):
        writeABF1(np.zeros((2, 1600)), str(tmp_path / f"{name}.abf"), 10_000, units="mV")
    catalog = RecordingCollection.from_folder(tmp_path)
    catalog.update_metadata("R000001", animal_id="007")
    root = tmp_path / "batch"
    list(CollectionAnalyzer().analyze(catalog, output_dir=root, waveform_backend="zarr"))
    return SavedCollection.open(root)


def _ids(saved: SavedCollection) -> list[str]:
    """Return recording IDs in collection order."""
    return [row.recording_id for row in saved.to_table().rows]


def _index(saved: SavedCollection) -> dict:
    """Return the raw collection index."""
    return json.loads((saved._root / "sanpy2.json").read_bytes())


def _files(saved: SavedCollection) -> dict[str, bytes]:
    """Return every file, to prove that nothing was written."""
    return {str(p): p.read_bytes() for p in saved._root.rglob("*") if p.is_file()}


def _save(saved: SavedCollection) -> None:
    """Add one full and one blank row, passed in reverse collection order."""
    first, second = _ids(saved)
    saved.save_file_table("example", ExampleRow, {
        second: ExampleRow(),
        first: ExampleRow(peak_mv=0.1 + 0.2, sweep_total=2, usable=True, label="NA"),
    })


def test_round_trip(saved: SavedCollection) -> None:
    """Reopen typed values, blanks and shared columns in collection order."""
    _save(saved)
    saved = SavedCollection.open(saved._root)
    table = saved.get_file_table("example", ExampleRow)
    assert table.item_id.tolist() == table.row_id.tolist() == ["R000001", "R000002"]
    assert table.recording_id.tolist() == _ids(saved)
    assert table.run_id.tolist() == [row.run_id for row in saved.to_table().rows]
    assert table.animal_id[0] == "007" and table.filename.tolist() == ["a.abf", "b.abf"]
    assert table.loc[0, list(ExampleRow.model_fields)].tolist() == [0.1 + 0.2, 2, True, "NA"]
    assert table.loc[1, list(ExampleRow.model_fields)].isna().all()
    assert table.dtypes.astype(str)[list(ExampleRow.model_fields)].tolist() == [
        "Float64", "Int64", "boolean", "string"]
    file = saved.get_pooled_tables().file
    shared = [key for key in table if key not in ExampleRow.model_fields]
    pd.testing.assert_frame_equal(table[shared], file[shared])


def test_saved_like_a_built_in_table(saved: SavedCollection) -> None:
    """Publish the links, display hints and layout that a viewer needs."""
    _save(saved)
    link = _index(saved)["tables"]["pooled_example"]
    built_in = _index(saved)["tables"]["pooled_fi"]
    assert link == {key: value.replace("fi", "example") if value else None for key, value in built_in.items()}
    jsonschema.validate(_index(saved), json.loads((saved._root / _index(saved)["schema_path"]).read_bytes()))
    field = json.loads((saved._root / link["schema_path"]).read_bytes())["properties"]["peak_mv"]
    assert (field["title"], field["units"], field["gui_axis_label"]) == ("Peak", "mV", "Peak (mV)")
    layout = saved.get_nicepool_layout("example")
    assert layout["layout"] == "1x2"
    assert [plot["yColumn"] for plot in layout["plots"][:2]] == ["peak_mv", "sweep_total"]


def test_metadata_edit(saved: SavedCollection) -> None:
    """Update shared columns only, keeping derived values exactly."""
    _save(saved)
    before = saved.get_file_table("example", ExampleRow)
    saved.update_metadata(_ids(saved)[0], animal_id="008", accept=False)
    after = saved.get_file_table("example", ExampleRow)
    assert after.animal_id[0] == "008" and after.accept.tolist() == [False, True]
    edited = ["animal_id", "accept"]
    pd.testing.assert_frame_equal(after.drop(columns=edited), before.drop(columns=edited))


def test_cleared_analysis(saved: SavedCollection) -> None:
    """Drop outdated rows, remove an empty table and restore it with its layout."""
    _save(saved)
    first, second = _ids(saved)
    layout = saved.get_nicepool_layout("example")
    layout["plots"][0]["pointSize"] = 14
    saved.update_nicepool_layout("example", layout)

    saved.clear_analysis(first)
    assert saved.get_file_table("example", ExampleRow).recording_id.tolist() == [second]
    saved.clear_analysis(second)
    assert not any(name.startswith("pooled_") for name in _index(saved)["tables"])
    assert not list((saved._root / "sanpy2/pooled").glob("*.csv"))
    with pytest.raises(KeyError):
        saved.get_file_table("example", ExampleRow)

    run = analyze(saved.read_recording(first))
    saved.store(first).append_run(run)
    saved.refresh(selections={first: run.run_id})
    saved.save_file_table("example", ExampleRow, {first: ExampleRow(peak_mv=1)})
    assert saved.get_file_table("example", ExampleRow).peak_mv.tolist() == [1]
    assert saved.get_nicepool_layout("example") == layout


def test_interrupted_clear(saved: SavedCollection, monkeypatch) -> None:
    """Keep every linked file when clearing the last analysis fails, then recover."""
    _save(saved)
    first, second = _ids(saved)
    saved.clear_analysis(first)

    def fail(*args) -> None:
        """Stop where a full disk or a closed program could."""
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr("sanpy2.collection._publish_index", fail)
        with pytest.raises(OSError, match="disk full"):
            saved.clear_analysis(second)
    saved = SavedCollection.open(saved._root)
    assert len(saved.get_pooled_tables().file) == len(saved.get_file_table("example", ExampleRow)) == 1

    saved.refresh()
    assert saved.get_pooled_tables().file.empty
    assert not any(name.startswith("pooled_") for name in _index(saved)["tables"])
    assert not list((saved._root / "sanpy2/pooled").glob("*.csv"))


def test_last_row_removed(saved: SavedCollection) -> None:
    """Read built-in tables after the added table is removed on its own."""
    first, _ = _ids(saved)
    saved.save_file_table("example", ExampleRow, {first: ExampleRow()})
    saved.clear_analysis(first)
    assert "pooled_example" not in _index(saved)["tables"]
    assert len(saved.get_pooled_tables().file) == 1


def test_replaced_analysis(saved: SavedCollection) -> None:
    """Keep a row until a different run is selected."""
    _save(saved)
    first, second = _ids(saved)
    run = analyze(saved.read_recording(first))
    saved.store(first).append_run(run)
    saved.refresh()
    assert saved.get_file_table("example", ExampleRow).recording_id.tolist() == [first, second]
    saved.refresh(selections={first: run.run_id})
    assert saved.get_file_table("example", ExampleRow).recording_id.tolist() == [second]


def test_replace_table(saved: SavedCollection, caplog) -> None:
    """Replace rows and columns together, keeping other tables and a usable layout."""
    class OtherRow(Model):
        """Use different columns."""

        score: float = field_info("Score.", "Example")

    first, second = _ids(saved)
    _save(saved)
    saved.save_file_table("other", OtherRow, {first: OtherRow(score=1)})
    layout = saved.get_nicepool_layout("example")
    layout["plots"][3]["pointSize"] = 14
    saved.update_nicepool_layout("example", layout)
    _save(saved)
    assert saved.get_nicepool_layout("example") == layout and not caplog.records
    saved.save_file_table("example", OtherRow, {second: OtherRow(score=2)})
    table = saved.get_file_table("example", OtherRow)
    assert table.score.tolist() == [2] and "peak_mv" not in table
    with pytest.raises(ValueError, match="Invalid result columns"):
        saved.get_file_table("example", ExampleRow)
    assert saved.get_nicepool_layout("example") == file_table_layout(["score"])
    assert "missing columns: ['peak_mv', 'sweep_total']" in caplog.text
    assert saved.get_file_table("other", OtherRow).score.tolist() == [1]


def test_layout_names(saved: SavedCollection) -> None:
    """Accept a layout only for a table that exists."""
    with pytest.raises(ValueError, match="Unknown NicePool table"):
        saved.get_nicepool_layout("example")
    _save(saved)
    layout = saved.get_nicepool_layout("example")
    for name in ("missing", "../bad"):
        with pytest.raises(ValueError, match="Unknown NicePool table"):
            saved.update_nicepool_layout(name, layout)
    with pytest.raises(ValueError, match="four plots"):
        saved.update_nicepool_layout("example", {})


def test_rejects_rows(saved: SavedCollection) -> None:
    """Write nothing when any row is invalid."""
    class TextRow(Model):
        """Allow free text."""

        text: str | None = field_info("Text.", "Example", default=None)

    first, second = _ids(saved)
    saved.clear_analysis(second)
    before = _files(saved)
    for rows, error, match in (
        ({}, ValueError, "No rows"),
        ({"unknown": TextRow()}, KeyError, "Unknown recording"),
        ({first: TextRow(), second: TextRow()}, ValueError, "b.abf has no analysis"),
        ({first: ExampleRow()}, ValueError, "Expected a TextRow"),
        ({first: TextRow(text="")}, ValueError, "Use None"),
    ):
        with pytest.raises(error, match=match):
            saved.save_file_table("text", TextRow, rows)
    with pytest.raises(ValueError, match="finite"):
        ExampleRow(peak_mv=float("nan"))
    assert _files(saved) == before


def test_rejects_names_and_models(saved: SavedCollection) -> None:
    """Protect built-in tables and shared columns, and require display metadata."""
    class Clash(Model):
        """Reuse a metadata column."""

        age: float | None = field_info("Age.", "Example", default=None)

    class Plain(Model):
        """Omit the display metadata."""

        value: float | None = None

    class Nested(Model):
        """Use a value that does not fit in one cell."""

        value: list[int] = field_info("Values.", "Example", default=[])

    class Mixed(Model):
        """Use more than one type in a column."""

        value: int | str = field_info("Value.", "Example", default="high")

    first, _ = _ids(saved)
    before = _files(saved)
    for name in (*POOL_MODELS, "Example", "", "../bad", "a b", "1a"):
        with pytest.raises(ValueError, match="built-in|lowercase"):
            saved.save_file_table(name, ExampleRow, {first: ExampleRow()})
    for model, match in ((Clash, "already used.*age"), (Plain, "field_info"), (Nested, "single"),
                         (Mixed, "single"), (Model, "subclass")):
        with pytest.raises(ValueError, match=match):
            saved.save_file_table("example", model, {first: model()})
    with pytest.raises(ValueError, match="subclass"):
        saved.save_file_table("example", dict, {first: {}})
    assert _files(saved) == before


def test_read_errors(saved: SavedCollection) -> None:
    """Refuse built-in and missing names, and a CSV that disagrees with its model."""
    _save(saved)
    for name in ("fi", "missing"):
        with pytest.raises(KeyError, match="No added file table"):
            saved.get_file_table(name, ExampleRow)
    path = saved._root / "sanpy2/pooled/example.csv"
    path.write_text(path.read_text().replace("peak_mv", "other", 1))
    with pytest.raises(ValueError, match="Invalid result columns"):
        saved.get_file_table("example", ExampleRow)


def test_file_table_layout() -> None:
    """Size the workspace by column count, always with four valid slots."""
    for count, size in ((0, "1x1"), (1, "1x1"), (2, "1x2"), (3, "2x2"), (6, "2x2")):
        columns = [f"c{i}" for i in range(count)]
        layout = file_table_layout(columns)
        assert layout["layout"] == size and len(layout["plots"]) == 4
        assert {plot["yColumn"] for plot in layout["plots"]} == set(columns[:4] or ["sweep_count"])
    assert get_default_layout("fi")["plots"][0]["yColumn"] == "observed_rheobase_pa"


def test_layout_columns() -> None:
    """Collect columns from axes, groups, colors and filters of all four plots."""
    layout = file_table_layout(["score"])
    layout["plots"][3].update(xColumn="x", groupColumn="group", colorColumn=None, preFilters={"role": "stim"})
    assert {"score", "x", "group", "role"} <= layout_columns(layout)
    assert None not in layout_columns(layout)


def test_edited_links_never_delete_other_files(saved: SavedCollection) -> None:
    """Delete by table name only, and refuse a name that leaves the folder."""
    _save(saved)
    outside = saved._root.parent / "outside.csv"
    outside.write_text("recording_id,run_id\n")
    path = saved._root / "sanpy2.json"
    index = _index(saved)
    for table in ("pooled_fi", "pooled_example"):
        index["tables"][table]["path"] = "../outside.csv"
    path.write_text(json.dumps(index))
    for recording_id in _ids(saved):
        saved.clear_analysis(recording_id)
    assert outside.exists()
    assert not list((saved._root / "sanpy2/pooled").glob("*.csv"))

    index["tables"]["pooled_../../../outside"] = index["tables"]["pooled_fi"]
    path.write_text(json.dumps(index))
    before = _files(saved)
    for action in (saved.refresh, saved.get_pooled_tables, lambda: SavedCollection.open(saved._root)):
        with pytest.raises(ValueError, match="pattern"):
            action()
    assert outside.exists() and _files(saved) == before


def test_failed_cleanup(saved: SavedCollection, monkeypatch) -> None:
    """Keep memory and disk in agreement when an old CSV cannot be deleted."""
    first, second = _ids(saved)
    saved.save_file_table("example", ExampleRow, {first: ExampleRow()})

    def fail(*args, **kwargs) -> None:
        """Refuse to delete."""
        raise OSError("locked")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", fail)
        with pytest.raises(OSError, match="locked"):
            saved.clear_analysis(first)
    assert saved.to_table().rows == SavedCollection.open(saved._root).to_table().rows
    assert saved.to_table().rows[0].run_id is None
    assert saved.get_pooled_tables().file.recording_id.tolist() == [second]
    saved.clear_analysis(first)
    assert saved.store(first).run_ids() == ()
    saved.save_file_table("example", ExampleRow, {second: ExampleRow()})
    assert saved.get_file_table("example", ExampleRow).recording_id.tolist() == [second]


def test_example_script(saved: SavedCollection, monkeypatch, capsys) -> None:
    """Run the documented public API example."""
    script = Path(__file__).parents[1] / "scripts/analyze/add_file_table.py"
    monkeypatch.setattr("sys.argv", [str(script), str(saved._root)])
    module = runpy.run_path(str(script), run_name="__main__")
    assert "a.abf" in capsys.readouterr().out
    assert saved.get_file_table("example", module["ExampleRow"]).spikes_per_sweep.tolist() == [0, 0]


def test_named_presets(saved: SavedCollection) -> None:
    """Keep added-table and built-in presets through edits and re-publication."""
    _save(saved)
    for name in ("example", "spikes"):
        state = saved.get_nicepool_layout(name)
        saved.update_nicepool_presets(name, {"B": state, "A": state})
        saved.update_metadata(_ids(saved)[0], condition="changed")
        _save(saved)
        saved.refresh()
        saved.refresh_nicepool_defaults()
        reopened = SavedCollection.open(saved._root)
        presets = reopened.get_nicepool_presets(name)
        assert list(presets) == ["B", "A"]
        assert presets["B"] == state
        link = _index(saved)["tables"][f"pooled_{name}"]["nicepool_presets_path"]
        path = saved._root / link
        before = path.read_bytes()
        for label in ("", "Default", " leading"):
            with pytest.raises(ValueError):
                saved.update_nicepool_presets(name, {label: state})
        state["plots"][0]["yColumn"] = "missing"
        with pytest.raises(ValueError, match="missing columns"):
            saved.update_nicepool_presets(name, {"Invalid": state})
        assert path.read_bytes() == before
        path.write_text(json.dumps(json.loads(before) * 2))
        with pytest.raises(ValueError, match="duplicate"):
            saved.get_nicepool_presets(name)
        saved.update_nicepool_presets(name, {})
        saved.refresh()
        assert not path.exists()
        assert _index(saved)["tables"][f"pooled_{name}"]["nicepool_presets_path"] is None


def test_visual_refresh(saved: SavedCollection) -> None:
    """Upgrade presentation only, with opt-in replacement of initial layouts."""
    _save(saved)
    root = saved._root
    layout = saved.get_nicepool_layout("spikes")
    layout["plots"][0]["pointSize"] = 13
    saved.update_nicepool_layout("spikes", layout)
    saved.update_nicepool_presets("spikes", {})
    index = _index(saved)
    index["tables"] = dict(reversed(index["tables"].items()))
    (root / "sanpy2.json").write_text(json.dumps(index))
    csvs = {p: p.read_bytes() for p in root.rglob("*.csv")}
    saved.refresh_nicepool_defaults()
    assert saved.get_nicepool_layout("spikes") == layout
    assert len(saved.get_nicepool_presets("spikes")) == 6
    names = [key[7:] for key in _index(saved)["tables"] if key.startswith("pooled_")]
    assert names == [*POOL_MODELS, "example"]
    saved.refresh_nicepool_defaults(replace_layouts=("file", "spikes", "passive"))
    assert saved.get_nicepool_layout("spikes") == get_default_layout("spikes")
    assert csvs == {p: p.read_bytes() for p in root.rglob("*.csv")}


def test_rewritten_pools_refresh_their_schemas(saved: SavedCollection) -> None:
    """Keep the column order of a schema and its CSV equal in an older collection."""
    path = saved._root / "sanpy2/schemas/pooled_issues.json"
    current = json.loads(path.read_bytes())
    older = {**current, "properties": dict(reversed(current["properties"].items()))}
    path.write_text(json.dumps(older), encoding="utf-8")
    saved.update_metadata(_ids(saved)[0], animal_id="008")
    header = (saved._root / "sanpy2/pooled/issues.csv").read_text(encoding="utf-8").splitlines()[0]
    assert list(json.loads(path.read_bytes())["properties"]) == header.split(",") == list(current["properties"])
