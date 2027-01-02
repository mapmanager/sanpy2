"""Exercise browser discovery and selected-run access with real local stores."""

import json
from pathlib import Path
from types import SimpleNamespace

import jsonschema
import numpy as np
from pyabf.abfWriter import writeABF1
import pytest
import zarr

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.analysis.pooling import POOL_MODELS
from sanpy2.collection import RecordingCollection, SavedCollection
from sanpy2.native_analysis.analyzer import analyze


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_nwb_waveforms(tmp_path: Path) -> None:
    """Read standalone NWB samples while keeping edits and results independent."""
    from shutil import copyfile

    source = tmp_path / "inputs"
    source.mkdir()
    fixture = Path(__file__).parent / "data/abf/20191009_0005.abf"
    copyfile(fixture, source / fixture.name)
    batch = tmp_path / "batch"
    with pytest.warns(UserWarning, match="timezone"):
        item, = CollectionAnalyzer().analyze(
            RecordingCollection.from_folder(source), output_dir=batch,
        )
    assert item.error is None
    collection = SavedCollection.open(batch)
    row, = collection.to_table().rows
    store = collection.store(row.recording_id)
    index = _json(store.path / "sanpy2.json")
    jsonschema.validate(index, _json(store.path / index["schema_path"]))
    assert index["waveform_backend"] == "nwb"
    assert all(not sweep["arrays"] for sweep in index["sweeps"])
    path = store.path / index["nwb_path"]
    original = path.read_bytes()
    store.update_metadata(animal_id="007", condition="baseline")
    collection.refresh()
    assert path.read_bytes() == original
    assert collection.read_run(row.recording_id) == item.run
    recording = collection.read_recording(row.recording_id)
    assert recording.metadata.animal_id == "007"
    assert recording.source == item.source
    assert recording.sweeps[0].nwb_source is None
    assert recording.sweeps[0].epochs.epochs
    zarr.open_group(store.path, mode="r+").attrs["nwb_identifier"] = "other"
    with pytest.raises(ValueError, match="identifier"):
        store.read_recording()


def test_plain_save_failure_is_atomic(tmp_path: Path) -> None:
    """A failed plain export leaves no incomplete catalog."""
    (tmp_path / "bad.abf").write_bytes(b"broken")
    target = tmp_path / "out"
    with pytest.raises(RuntimeError, match="bad.abf"):
        RecordingCollection.from_folder(tmp_path).save(target)
    assert not target.exists()


def test_runner_layouts(tmp_path: Path) -> None:
    """Keep manuscript edits isolated across runners, refreshes and reopen."""
    from sanpy2.nicepool import get_default_layout

    writeABF1(np.zeros((2, 1600)), str(tmp_path / "quiet.abf"), 10_000, units="mV")
    catalog = RecordingCollection.from_folder(tmp_path)
    state = catalog.get_nicepool_layout("spikes")
    state["plots"][0]["preFilters"] = {"sweep_id": 1}
    assert catalog.get_nicepool_layout("spikes") == get_default_layout("spikes")
    catalog.update_nicepool_layout("spikes", state)
    state["plots"][0]["pointSize"] = 14
    root = tmp_path / "batch"
    item, = CollectionAnalyzer().analyze(catalog, output_dir=root, waveform_backend="zarr")
    assert item.error is None
    saved = SavedCollection.open(root)
    tables = _json(root / "sanpy2.json")["tables"]
    for name in ("file", "sweeps", "spikes", "epochs", "passive"):
        link = tables[f"pooled_{name}"]
        assert _json(root / link["nicepool_state_path"]) == saved.get_nicepool_layout(name)
    assert saved.get_nicepool_layout("spikes") == catalog.get_nicepool_layout("spikes") != state
    assert saved.get_nicepool_layout("sweeps")["plots"][0]["yColumn"] == "spike_count"
    saved.update_nicepool_layout("spikes", state)
    saved.refresh()
    assert SavedCollection.open(root).get_nicepool_layout("spikes") == state
    with pytest.raises(ValueError):
        saved.update_nicepool_layout("../bad", state)
    with pytest.raises(ValueError):
        catalog.update_nicepool_layout("file", {})


def test_native_workspace_contract() -> None:
    """Keep four valid NicePool slots even in a single visible panel."""
    from sanpy2.nicepool.layouts import get_default_layout

    assert all(p["preFilters"] == {"role": "seal_test"} for p in get_default_layout("passive")["plots"])
    assert all(p["groupColumn"] == "item_id" for p in get_default_layout("fi")["plots"])
    assert get_default_layout("fi_steps")["plots"][3]["yColumn"] == "first_second_frequency_ratio"
    layout = get_default_layout("sweeps")
    assert layout["layout"] == "1x1"
    layout["plots"].pop()
    with pytest.raises(ValueError, match="four plots"):
        RecordingCollection.from_folder(Path(__file__).parent / "data/abf").update_nicepool_layout("sweeps", layout)


def test_passive_default_filter() -> None:
    """Keep stimulus-only datasets visible and prefer seal tests when present."""
    from sanpy2.nicepool.layouts import DefaultLayout

    for roles in (["stim"], ["stim", "seal_test"]):
        layout = DefaultLayout("passive")
        for role in roles:
            layout.observe({"role": role})
        expected = {"role": "seal_test"} if "seal_test" in roles else {}
        assert all(plot["preFilters"] == expected for plot in layout.resolve()["plots"])


@pytest.mark.parametrize("name", ["fi", "file", "spikes"])
def test_default_groups(name: str) -> None:
    """Group by metadata that separates the rows, skipping blank and constant columns."""
    from sanpy2.nicepool.layouts import DefaultLayout, get_default_layout

    layout = DefaultLayout(name)
    for species, sex in (("mouse", "F"), ("macaque", "M"), (None, "M")):
        layout.observe({"cell_type": None, "genotype": "", "condition": "same", "species": species, "sex": sex})
    plots = layout.resolve()["plots"]
    colors = [plot["colorColumn"] for plot in plots]
    means = [plot["showMean"] for plot in plots]
    if name == "file":
        # A plot without its own group keeps separating recordings.
        assert colors == ["species", "sex", "item_id", None]
        assert means == [True, True, False, False]
    else:
        assert colors == ["species"] * 4
        assert means == [name == "fi"] * 4
        assert all(plot["showLegend"] == (name == "spikes") for plot in plots)
    if name != "spikes":
        assert [plot["groupColumn"] for plot in plots] == colors

    layout = DefaultLayout(name)
    layout.observe({"cell_type": "only"})
    assert layout.resolve() == get_default_layout(name)


def test_reset_groups(tmp_path: Path) -> None:
    """Resetting a saved layout finds the same groups as the original export."""
    for name in ("a", "b"):
        writeABF1(np.zeros((2, 1600)), str(tmp_path / f"{name}.abf"), 10_000, units="mV")
    catalog = RecordingCollection.from_folder(tmp_path)
    catalog.update_metadata("a.abf", cell_type="Ch+")
    catalog.update_metadata("b.abf", cell_type="Ch-")
    root = tmp_path / "batch"
    assert all(item.error is None for item in CollectionAnalyzer().analyze(
        catalog, output_dir=root, waveform_backend="zarr"))
    saved = SavedCollection.open(root)
    layouts = {name: saved.get_nicepool_layout(name) for name in ("file", "fi", "epochs")}
    assert layouts["file"]["plots"][0]["groupColumn"] == "cell_type"
    assert layouts["epochs"]["layout"] == "1x2"
    for name in layouts:
        saved.update_nicepool_layout(name, saved.get_nicepool_layout("sweeps"))
    saved.refresh_nicepool_defaults(replace_layouts=tuple(layouts))
    assert {name: saved.get_nicepool_layout(name) for name in layouts} == layouts


def test_compressed_copies(tmp_path: Path, monkeypatch) -> None:
    """Keep gzip copies of large tables identical, repeatable and removed when unused."""
    import gzip

    from sanpy2 import _storage

    writeABF1(np.zeros((2, 1600)), str(tmp_path / "a.abf"), 10_000, units="mV")
    root = tmp_path / "batch"
    item, = CollectionAnalyzer().analyze(RecordingCollection.from_folder(tmp_path), output_dir=root,
                                         waveform_backend="zarr")
    assert item.error is None
    pooled = root / "sanpy2/pooled"
    saved = SavedCollection.open(root)
    assert not list(pooled.glob("*.gz"))

    def links() -> dict[str, str]:
        tables = _json(root / "sanpy2.json")["tables"]
        return {name: link["gzip_path"] for name, link in tables.items() if link["gzip_path"]}

    def check() -> None:
        assert links() == {f"pooled_{name}": f"sanpy2/pooled/{name}.csv.gz" for name in POOL_MODELS}
        for path in links().values():
            assert gzip.decompress((root / path).read_bytes()) == (root / path.removesuffix(".gz")).read_bytes()

    # Add copies to an existing collection, then keep them current after an edit.
    monkeypatch.setattr(_storage, "COMPRESS_BYTES", 1)
    saved.refresh_nicepool_defaults()
    check()
    before = {path.name: path.read_bytes() for path in pooled.glob("*.gz")}
    saved.refresh()
    assert {path.name: path.read_bytes() for path in pooled.glob("*.gz")} == before
    saved.update_metadata(next(iter(saved._rows)), animal_id="changed")
    check()
    assert (pooled / "file.csv.gz").read_bytes() != before["file.csv.gz"]

    monkeypatch.setattr(_storage, "COMPRESS_BYTES", 10**9)
    saved.refresh()
    assert not links() and not list(pooled.glob("*.gz"))


def test_clear_analysis(tmp_path: Path) -> None:
    """Delete one recording's results, then the last, and analyze again."""
    for name in ("a", "b"):
        writeABF1(np.zeros((2, 1600)), str(tmp_path / f"{name}.abf"), 10_000, units="mV")
    catalog = RecordingCollection.from_folder(tmp_path)
    catalog.update_metadata("a.abf", animal_id="001", accept=False)
    root = tmp_path / "batch"
    list(CollectionAnalyzer().analyze(catalog, output_dir=root, waveform_backend="zarr"))
    saved = SavedCollection.open(root)
    assert saved.get_collection_df().accept.tolist() == [False, True]
    assert saved.get_pooled_tables().sweeps.accept.tolist() == [False, False, True, True]
    first, second = (row.recording_id for row in saved.to_table().rows)
    layout = saved.get_nicepool_layout("sweeps")

    saved.clear_analysis(first)
    saved = SavedCollection.open(root)
    row = saved.to_table().rows[0]
    assert row.run_id is row.spike_count is None and row.detection_coverage == "not_run"
    assert row.animal_id == "001" and row.accept is False
    assert saved.store(first).run_ids() == ()
    assert not any(p.is_dir() for p in (saved.store(first).path / "sanpy2/analysis/runs").iterdir())
    assert saved.get_pooled_tables().file.item_id.tolist() == ["R000002"]
    assert len(saved.read_recording(first).sweeps) == 2

    saved.clear_analysis(second)
    assert saved.get_pooled_tables().file.empty
    assert not any("pooled" in name for name in _json(root / "sanpy2.json")["tables"])
    assert not list((root / "sanpy2/pooled").glob("*.csv"))

    before = (root / "sanpy2.json").stat().st_mtime_ns
    saved.clear_analysis(second)
    assert (root / "sanpy2.json").stat().st_mtime_ns == before
    with pytest.raises(KeyError):
        saved.clear_analysis("unknown")

    run = analyze(saved.read_recording(second))
    saved.store(second).append_run(run)
    saved.refresh(selections={second: run.run_id})
    assert SavedCollection.open(root).get_pooled_tables().file.item_id.tolist() == ["R000002"]
    assert saved.get_nicepool_layout("sweeps") == layout


def test_clear_all_analysis(tmp_path: Path, monkeypatch) -> None:
    """Delete every result with one table update, then analyze again."""
    for name in ("a", "b"):
        writeABF1(np.zeros((2, 1600)), str(tmp_path / f"{name}.abf"), 10_000, units="mV")
    catalog = RecordingCollection.from_folder(tmp_path)
    catalog.update_metadata("a.abf", animal_id="001")
    root = tmp_path / "batch"
    list(CollectionAnalyzer().analyze(catalog, output_dir=root, waveform_backend="zarr"))
    saved = SavedCollection.open(root)
    ids = [row.recording_id for row in saved.to_table().rows]

    def waveforms() -> dict[Path, tuple[bytes, int]]:
        """Read every saved voltage and current chunk, and when it was written."""
        return {path: (path.read_bytes(), path.stat().st_mtime_ns)
                for path in (root / "recordings").rglob("c/*") if path.is_file()
                and "runs" not in path.parts}

    before = waveforms()
    assert before
    # A run that was saved but never selected, as after an interrupted script.
    saved.store(ids[0]).append_run(analyze(saved.read_recording(ids[0])))
    publish, calls = SavedCollection._publish, []
    monkeypatch.setattr(SavedCollection, "_publish",
                        lambda self, *args, **kwargs: (calls.append(1), publish(self, *args, **kwargs))[1])

    saved.clear_all_analysis()
    assert len(calls) == 1
    saved.clear_all_analysis()
    assert len(calls) == 1
    saved = SavedCollection.open(root)
    rows = saved.to_table().rows
    assert [row.run_id for row in rows] == [None, None] and rows[0].animal_id == "001"
    assert all(saved.store(key).run_ids() == () for key in ids)
    assert saved.get_pooled_tables().file.empty

    runs = {}
    for key in ids:
        run = analyze(saved.read_recording(key))
        saved.store(key).append_run(run)
        runs[key] = run.run_id
    saved.refresh(selections=runs)
    assert [row.run_id for row in SavedCollection.open(root).to_table().rows] == list(runs.values())
    assert waveforms() == before


def test_clear_all_analysis_damaged(tmp_path: Path) -> None:
    """Delete nothing when one recording is missing."""
    for name in ("a", "b"):
        writeABF1(np.zeros((2, 1600)), str(tmp_path / f"{name}.abf"), 10_000, units="mV")
    root = tmp_path / "batch"
    list(CollectionAnalyzer().analyze(RecordingCollection.from_folder(tmp_path), output_dir=root,
                                      waveform_backend="zarr"))
    saved = SavedCollection.open(root)
    first, second = saved.to_table().rows
    (root / second.discovery_path).unlink()
    with pytest.raises(ValueError, match="discovery path"):
        saved.clear_all_analysis()
    assert saved.store(first.recording_id).run_ids() == (first.run_id,)


def test_clear_outdated_analysis(tmp_path: Path) -> None:
    """Clear a run whose results version can no longer be read."""
    writeABF1(np.zeros((2, 1600)), str(tmp_path / "a.abf"), 10_000, units="mV")
    root = tmp_path / "batch"
    list(CollectionAnalyzer().analyze(RecordingCollection.from_folder(tmp_path), output_dir=root,
                                      waveform_backend="zarr"))
    saved = SavedCollection.open(root)
    row, = saved.to_table().rows
    store = saved.store(row.recording_id)
    run = zarr.open_group(store.path / "sanpy2/analysis/runs" / row.run_id, mode="r+")
    run.attrs["results_schema_version"] = 1
    with pytest.raises(ValueError, match="Unsupported"):
        store.read_run(row.run_id)
    saved.clear_analysis(row.recording_id)
    assert store.run_ids() == ()


def test_failed_run_deletion(tmp_path: Path, monkeypatch) -> None:
    """Hide runs whose files cannot be deleted, keeping waveforms and metadata."""
    writeABF1(np.zeros((2, 1600)), str(tmp_path / "a.abf"), 10_000, units="mV")
    catalog = RecordingCollection.from_folder(tmp_path)
    catalog.update_metadata("a.abf", animal_id="001")
    root = tmp_path / "batch"
    list(CollectionAnalyzer().analyze(catalog, output_dir=root, waveform_backend="zarr"))
    saved = SavedCollection.open(root)
    key = saved.to_table().rows[0].recording_id

    def fail(*args, **kwargs) -> None:
        """Refuse to delete."""
        raise OSError("locked")

    with monkeypatch.context() as patch:
        # Replace only this module's reference, so temporary folders still work.
        patch.setattr("sanpy2.native.shutil", SimpleNamespace(rmtree=fail))
        with pytest.raises(OSError, match="locked"):
            saved.clear_analysis(key)
    saved = SavedCollection.open(root)
    assert saved.store(key).run_ids() == () and saved.get_pooled_tables().file.empty
    recording = saved.read_recording(key)
    assert len(recording.sweeps) == 2 and recording.metadata.animal_id == "001"
    run = analyze(recording)
    saved.store(key).append_run(run)
    saved.refresh(selections={key: run.run_id})
    assert saved.read_run(key) == run


def test_accept_never_filters(tmp_path: Path) -> None:
    """Load, analyze, save and pool recordings that the user did not accept."""
    source = Path(__file__).parent / "data/abf/2021_07_20_0010.abf"
    catalog = RecordingCollection.from_paths([source])
    results = []
    for accept in (True, False):
        catalog.update_metadata(source.name, accept=accept)
        assert catalog.read_recording(source.name).metadata.accept is accept
        assert catalog.to_table().rows[0].accept is accept
        root = tmp_path / str(accept)
        list(CollectionAnalyzer().analyze(catalog, output_dir=root, waveform_backend="zarr"))
        saved = SavedCollection.open(root)
        row, = saved.to_table().rows
        assert row.accept is accept and saved.read_run(row.recording_id) is not None
        tables = saved.get_pooled_tables()
        results.append((row.spike_count, {name: len(getattr(tables, name)) for name in POOL_MODELS}))
    assert results[0] == results[1]
    assert results[0][0] > 0 and results[0][1]["passive"] > 0


def test_default_workspaces() -> None:
    """Check the full menu against the actual measurement columns."""
    from sanpy2.nicepool.layouts import layout_columns

    catalog = RecordingCollection.from_folder(Path(__file__).parent / "data/abf")
    assert tuple(POOL_MODELS) == ("file", "sweeps", "epochs", "spikes", "passive", "fi_steps", "fi", "qc", "issues")
    for name, model in POOL_MODELS.items():
        initial = catalog.get_nicepool_layout(name)
        presets = catalog.get_nicepool_presets(name)
        assert len(presets) == {"spikes": 6, "passive": 2, "fi_steps": 2}.get(name, 0)
        for state in [initial, *presets.values()]:
            assert layout_columns(state) <= model.model_fields.keys()
            assert all(not p["showLegend"] for p in state["plots"])
            if name == "spikes":
                assert "spike_id" not in layout_columns(state)
    assert [p["plotType"] for p in catalog.get_nicepool_layout("file")["plots"]] == [
        "swarm", "swarm", "swarm", "histogram"]


def test_preset_export(tmp_path: Path) -> None:
    """Keep live and saved presets independent of mutations to caller data."""
    from sanpy2.collection_session import CollectionSession

    writeABF1(np.zeros((2, 1600)), str(tmp_path / "quiet.abf"), 10_000, units="mV")
    catalog = RecordingCollection.from_folder(tmp_path)
    presets = catalog.get_nicepool_presets("passive")
    catalog.update_nicepool_presets("passive", {"Custom": presets["Sag"]})
    presets["Sag"]["plots"].clear()
    live = CollectionSession(catalog).get_pooled_table("passive")
    root = tmp_path / "batch"
    item, = CollectionAnalyzer().analyze(catalog, output_dir=root, waveform_backend="zarr")
    assert item.error is None
    link = _json(root / "sanpy2.json")["tables"]["pooled_passive"]
    assert _json(root / link["nicepool_presets_path"]) == live.presets
    assert live.presets[0]["name"] == "Custom"
    assert len(live.presets[0]["state"]["plots"]) == 4


def test_independent_plot_templates() -> None:
    """Keep plot types and hidden slots independent across exports."""
    from sanpy2.nicepool.layouts import file_table_layout, get_default_layout

    assert all(plot["plotType"] == "swarm" for plot in get_default_layout("fi")["plots"])
    issues = get_default_layout("issues")
    issues["plots"][0]["preFilters"]["owner"] = "test"
    assert issues["plots"][1]["preFilters"] == {}
    assert get_default_layout("issues")["plots"][0]["preFilters"] == {}
    custom = file_table_layout(["a", "b", "c"])
    assert custom["layout"] == "2x2"
    assert [plot["yColumn"] for plot in custom["plots"]] == ["a", "b", "c", "a"]


def test_pooled_column_order() -> None:
    """Show what is specific to a table before the metadata that all tables share."""
    from sanpy2.recording import ExperimentalMetadata

    metadata = list(ExperimentalMetadata.model_fields)
    ids = ["row_id", "item_id", "recording_id", "run_id"]
    for model in POOL_MODELS.values():
        columns = list(model.model_fields)
        assert columns[0] == "filename"
        assert columns[-len(metadata) - len(ids):] == metadata + ids
    assert list(POOL_MODELS["issues"].model_fields)[1:4] == ["code", "feature", "description"]
    assert list(POOL_MODELS["epochs"].model_fields)[1:3] == ["sweep_id", "epoch_id"]
