"""Exercise native saved collection behavior."""

import csv
import json
from pathlib import Path

import jsonschema
import numpy as np
from pyabf.abfWriter import writeABF1
import pytest
import zarr

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.settings import AnalysisSettings
from sanpy2.collection import RecordingCollection, SavedCollection
from sanpy2.native import NativeStore


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def batch(tmp_path: Path) -> Path:
    source = tmp_path / "input"
    source.mkdir()
    for name in ("a", "b"):
        writeABF1(np.zeros((2, 1600)), str(source / f"{name}.abf"), 10_000, units="mV")
    (source / "broken.abf").write_bytes(b"bad input")
    root = tmp_path / "batch"
    items = list(CollectionAnalyzer().analyze(RecordingCollection.from_folder(source), settings=AnalysisSettings(), output_dir=root, waveform_backend="zarr"))
    assert [item.error is None for item in items] == [True, True, False]
    return root


def test_discovery_without_python_loader(batch: Path) -> None:
    """Follow only published paths, as a static client would."""
    index = _json(batch / "sanpy2.json")
    jsonschema.validate(index, _json(batch / index["schema_path"]))
    for name, table in index["tables"].items():
        schema = _json(batch / table["schema_path"])
        with (batch / table["path"]).open(newline="") as f:
            reader = csv.DictReader(f)
            assert reader.fieldnames == list(schema["properties"])
            rows = list(reader)
        if name.startswith("pooled_"):
            assert "item_id" in reader.fieldnames
            assert len({r["row_id"] for r in rows}) == len(rows)
            continue
        if name == "batch_report":
            assert [row["batch_status"] for row in rows] == ["saved", "saved", "failed"]
            continue
        assert len(rows) == 2
        assert "selection_key" not in schema["properties"]
        assert SavedCollection.open(batch).to_table().column_schema == schema["properties"]
        for key in ("recording_id", "discovery_path", "run_id"):
            assert schema["properties"][key]["gui_visible_by_default"] is False
            assert rows[0][key]
        link = batch / rows[0]["discovery_path"]
        root = link.parent
        recording = _json(link)
        jsonschema.validate(recording, _json(root / recording["schema_path"]))
        assert rows[0]["recording_id"] == recording["recording_id"]
        schemas = recording["schema_paths"]
        for key, value in _json(root / recording["attributes_path"])["attributes"].items():
            jsonschema.validate(value, _json(root / schemas[key]))
        for sweep in recording["sweeps"]:
            for key, value in _json(root / sweep["attributes_path"])["attributes"].items():
                jsonschema.validate(value, _json(root / schemas[key]))
            assert set(sweep["arrays"]) >= {"voltage_time_s", "voltage_mv"}
            for array in sweep["arrays"].values():
                assert _json(root / array["path"] / "zarr.json")["shape"] == [1600]
        run, = recording["runs"]
        assert run["run_id"] == rows[0]["run_id"]
        attributes = _json(root / run["attributes_path"])["attributes"]
        jsonschema.validate(attributes, _json(root / run["schema_paths"]["run_attributes"]))
        for result in run["tables"].values():
            assert (root / result["path"]).is_file()
            assert (root / result["schema_path"]).is_file()


def test_refresh_and_reopen(batch: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Preserve arbitrary edits, ID-based lookup and explicit selection after moving."""
    batch = batch.rename(batch.parent / "relocated")
    with monkeypatch.context() as patch:
        patch.setattr(NativeStore, "_root", lambda *args: pytest.fail("Catalog opened a recording"))
        collection = SavedCollection.open(batch / "sanpy2.json")
        df = collection.to_table().to_dataframe().sort_values("filename", ascending=False)
    key = df.iloc[0].recording_id
    recording = collection.read_recording(key)
    assert recording.source.locator.endswith("b.abf")
    old = collection.read_run(key)
    store = collection.store(key)
    edited = recording.update_metadata(animal_id="001", user_1="a,b", user_2="left", user_3="007")
    store.update_metadata(edited.metadata)
    with pytest.raises(ValueError, match="individual"):
        store.update_metadata(edited.metadata, user_2="right")
    store.update_metadata(condition="control")
    new = analyze(recording)
    store.append_run(new)
    assert [r["run_id"] for r in _json(store.path / "sanpy2.json")["runs"]] == [old.run_id, new.run_id]
    assert collection.to_table().rows[1].condition is None
    with monkeypatch.context() as patch:
        patch.setattr(zarr.Array, "__getitem__", lambda *args: pytest.fail("Refresh read samples"))
        collection.refresh()
        assert collection.read_run(key) == old
        assert collection.to_table().rows[1].condition == "control"
        collection.refresh(selections={key: new.run_id})
    reopened = SavedCollection.open(batch)
    row = reopened.to_table().rows[1]
    assert (row.animal_id, row.user_1, row.user_2, row.user_3) == ("001", "a,b", "left", "007")
    assert reopened.read_run(key) == new
    assert len(reopened.to_table().rows) == 2
    before = (batch / "sanpy2/collection.csv").read_bytes()
    with pytest.raises(KeyError):
        reopened.refresh(selections={"unknown": new.run_id})
    assert (batch / "sanpy2/collection.csv").read_bytes() == before


def test_saved_navigation(batch: Path) -> None:
    """Reject malformed links without fetching samples or relying on row order."""
    schema = _json(batch / "sanpy2/schemas/collection.json")
    path = batch / "sanpy2/collection.csv"
    with path.open(newline="") as stream:
        first, second = csv.DictReader(stream)
    assert schema["properties"]["source"]["gui_visible_by_default"] is False
    for key in ("recording_id", "run_id", "discovery_path"):
        assert key in schema["required"]
        for invalid in (("", "  ") if key == "run_id" else (None, "", "  ")):
            with pytest.raises(jsonschema.ValidationError):
                jsonschema.validate(invalid, schema["properties"][key])

    def replace_first(**changes: str) -> None:
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(first))
            writer.writeheader()
            writer.writerows([first | changes, second])

    for link in ("../outside/sanpy2.json", "/absolute/sanpy2.json", "https://example.org/sanpy2.json"):
        replace_first(discovery_path=link)
        with pytest.raises(ValueError, match="discovery_path"):
            SavedCollection.open(batch)
    replace_first(run_id="")
    with pytest.raises(ValueError, match="selected run"):
        SavedCollection.open(batch)
    replace_first(recording_id=second["recording_id"])
    with pytest.raises(ValueError, match="Duplicate"):
        SavedCollection.open(batch)
    replace_first(discovery_path=second["discovery_path"])
    with pytest.raises(ValueError, match="different recording"):
        SavedCollection.open(batch).store(first["recording_id"])


@pytest.mark.parametrize("backend", ["zarr", "nwb"])
def test_save_without_detection(tmp_path: Path, backend: str, monkeypatch) -> None:
    """Save, annotate and reopen without running detection, then select a later run."""
    from shutil import copyfile

    source = tmp_path / "input"
    source.mkdir()
    fixture = Path(__file__).resolve().parent / "data/abf/20191009_0005.abf"
    copyfile(fixture, source / fixture.name)
    live = RecordingCollection.from_folder(source)
    assert live.get_collection_df().spike_count.isna().all()
    path = tmp_path / "collection"
    with monkeypatch.context() as patch:
        patch.setattr("sanpy2.analysis.batch.analyze", lambda *a, **kw: pytest.fail("Unexpected detection"))
        saved = live.save(path, waveform_backend=backend)
    assert saved.get_batch_report_df().empty
    row, = saved.to_table().rows
    key = row.recording_id
    assert row.run_id is row.spike_count is row.detection_success_count is None
    assert saved.read_run(key) is None and saved.store(key).run_ids() == ()
    assert saved.get_collection_df().run_id.isna().all()
    saved.update_metadata(key, animal_id="004", treatment="vehicle")
    assert saved.get_collection_df().iloc[0].animal_id == "004"
    reopened = SavedCollection.open(path)
    recording = reopened.read_recording(key)
    assert recording.metadata.treatment == "vehicle"
    assert reopened.to_table().rows[0].animal_id == "004"
    run = analyze(recording)
    reopened.store(key).append_run(run)
    reopened.refresh(selections={key: run.run_id})
    assert SavedCollection.open(path).read_run(key) == run
    with pytest.raises(FileExistsError):
        live.save(path)


def test_pool_refresh_and_visibility(batch: Path) -> None:
    """Saved annotations and display preferences survive a waveform-free reopen."""
    saved = SavedCollection.open(batch)
    saved.set_column_visible("animal_id", False)
    first = saved.to_table().rows[0]
    saved.update_metadata(first.recording_id, animal_id="001")
    reopened = SavedCollection.open(batch)
    assert reopened.to_table().column_schema["animal_id"]["gui_visible_by_default"] is False
    pools = reopened.get_pooled_tables()
    assert pools.file.item_id.tolist() == ["R000001", "R000002"]
    assert pools.sweeps.loc[pools.sweeps.item_id == first.item_id, "animal_id"].eq("001").all()
    assert pools.spikes.empty and "threshold_mv" in pools.spikes
    assert pools.epochs.row_id.is_unique
    with pytest.raises(ValueError):
        saved.set_column_visible("bad_column", True)


def test_runtime_fragments(tmp_path: Path, monkeypatch) -> None:
    """One failed sweep leaves a valid zero total and a diagnostic after saving."""
    from sanpy2.analysis.batch import BatchResults

    for name in ("a", "b"):
        writeABF1(np.zeros((2, 1600)), str(tmp_path / f"{name}.abf"), 10_000, units="mV")
    catalog = RecordingCollection.from_folder(tmp_path)
    catalog.set_column_visible("condition", False)

    from unittest.mock import Mock

    detect = Mock(side_effect=[(), ValueError("test failure")] * 2)
    monkeypatch.setattr("sanpy2.native_analysis.analyzer.detect_spikes", detect)
    analyzer = CollectionAnalyzer()
    target = tmp_path / "saved"
    items = list(analyzer.analyze(catalog, settings=AnalysisSettings(), output_dir=target, waveform_backend="zarr"))
    results = BatchResults(items)
    saved = SavedCollection.open(target)
    assert saved.to_table().column_schema["condition"]["gui_visible_by_default"] is False
    assert results.get_batch_report_df().detection_coverage.tolist() == ["partial"] * 2
    pools = saved.get_pooled_tables()
    assert pools.file.spike_count.tolist() == [0, 0]
    assert pools.sweeps.spike_count.isna().sum() == 2
    assert pools.issues.description.tolist() == ["test failure"] * 2
    results.update_metadata("R000002", treatment="Drug")
    changed = results.get_pooled_tables("R000002")
    assert changed.sweeps.treatment.tolist() == ["Drug"] * 2
    assert results.get_collection_df().treatment.isna().tolist() == [True, False]
    with pytest.raises(ValueError):
        results.replace_run("R000002", items[0].run)
    new = items[1].run.model_copy(update={"run_id": "00000000-0000-4000-8000-000000000001"})
    results.replace_run("R000002", new)
    assert results.get_pooled_tables().file.run_id.tolist() == [items[0].run.run_id, "00000000-0000-4000-8000-000000000001"]
    disabled = analyzer.collect(catalog, settings=AnalysisSettings())
    assert disabled.get_pooled_tables().passive.empty


def test_catalog_presentation(batch: Path) -> None:
    """Check live and saved defaults without changing annotations or CSV layout."""
    from sanpy2.recording import ExperimentalMetadata, RecordingRow

    expected = ["Filename", "Sweeps", "Spikes", "Animal ID", "Age", "Sex", "Cell type"]
    saved = SavedCollection.open(batch)
    for columns in (RecordingRow.collection_schema({})["properties"], saved.to_table().column_schema):
        shown = [field for field in columns.values() if field["gui_visible_by_default"]]
        assert [field["title"] for field in sorted(shown, key=lambda f: f["gui_order"])] == expected
    assert all(f["gui_visible_by_default"] for f in ExperimentalMetadata.model_json_schema()["properties"].values())
    table = batch / "sanpy2/collection.csv"
    before = table.read_bytes()
    saved.set_column_visible("genotype", True)
    assert saved.to_table().column_schema["genotype"]["gui_visible_by_default"]
    saved.reset_column_defaults()
    assert table.read_bytes() == before
    assert not saved.to_table().column_schema["genotype"]["gui_visible_by_default"]
    assert saved.to_table().column_schema == _json(batch / "sanpy2/schemas/collection.json")["properties"]


def test_reordered_csv_columns(batch: Path) -> None:
    """Reordering headers with their values preserves catalog rows and native results."""
    saved = SavedCollection.open(batch)
    rows = saved.to_table().rows
    key = rows[0].recording_id
    run = saved.read_run(key)
    assert run is not None
    tables = saved.store(key).path / "sanpy2" / "analysis" / "runs" / run.run_id / "tables"
    for path in (batch / "sanpy2/collection.csv", tables / "file.csv"):
        with path.open(newline="") as stream:
            data = list(csv.reader(stream))
        with path.open("w", newline="") as stream:
            csv.writer(stream).writerows(row[::-1] for row in data)

    reopened = SavedCollection.open(batch)
    assert reopened.to_table().rows == rows
    assert reopened.read_run(key) == run


def test_invalid_csv_headers(batch: Path) -> None:
    """Reject absent, missing, unexpected and duplicate collection headers."""
    path = batch / "sanpy2/collection.csv"
    with path.open(newline="") as stream:
        fields = next(csv.reader(stream))
    for headers in ([], fields[:-1], [*fields[:-1], "unknown"], [*fields, fields[0]]):
        with path.open("w", newline="") as stream:
            if headers:
                csv.writer(stream).writerow(headers)
        with pytest.raises(ValueError, match="Invalid result columns"):
            SavedCollection.open(batch)
