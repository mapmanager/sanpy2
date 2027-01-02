"""Exercise public ingest, analysis, collection discovery, and native persistence."""

import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest
from pyabf.abfWriter import writeABF1
from pynwb import NWBHDF5IO

from sanpy2.collection import LoaderRegistry, RecordingCollection
from sanpy2.loading import load_recording, load_recordings
from sanpy2.native import NativeStore


def test_load_recording_infers_epochs_by_default(write_test_nwb, tmp_path: Path) -> None:
    """Load an NWB by path and allow inspecting the pre-inference epochs."""
    path = tmp_path / "single.nwb"
    write_test_nwb(path, (0, 100), pulse=True)
    recording = load_recording(str(path))
    raw = load_recording(path, infer_epochs=False)
    for sweep in recording.sweeps:
        assert sweep.epochs.epoch_at(.003).role == "stim"
    assert raw.sweeps[0].epochs.epoch_at(.003).role == "unknown"
    np.testing.assert_array_equal(recording.sweeps[1].current.values, raw.sweeps[1].current.values)


def test_load_recording_requires_selection_for_multiple_groups(write_test_nwb, tmp_path: Path) -> None:
    """Require explicit group selection and keep group order consistent."""
    path = tmp_path / "multi.nwb"
    write_test_nwb(path, multi=True)
    with pytest.raises(ValueError, match="2 recording groups"):
        load_recording(path)
    all_groups = load_recordings(path)
    assert [len(group.sweeps[0].voltage.values) for group in all_groups] == [100, 200]
    for index, group in enumerate(all_groups):
        selected = load_recording(path, recording_index=index)
        assert selected.sweeps[0].nwb_source == group.sweeps[0].nwb_source
    for index in (-1, 2):
        with pytest.raises(ValueError, match="out of range"):
            load_recording(path, recording_index=index)


def test_load_recording_dispatches_abf(tmp_path: Path) -> None:
    """Open ABF through the same API, with one group."""
    path = tmp_path / "sample.abf"
    writeABF1(np.zeros((2, 1600)), str(path), 10_000, units="mV")
    assert len(load_recording(path).sweeps) == 2
    assert len(load_recordings(path)) == 1


def test_open_nwb_collection(write_test_nwb, tmp_path: Path) -> None:
    """Discover a local NWB asset and retain separate normalized traces."""
    folder = tmp_path / "sub-demo"
    folder.mkdir()
    target = folder / "sample.nwb"
    write_test_nwb(target)
    (tmp_path / "dandiset.yaml").write_text("identifier: 'DANDI:000001'\nversion: draft\n")
    collection = RecordingCollection.from_source(tmp_path)
    assert collection.entries == (Path("sub-demo/sample.nwb"),)
    assert RecordingCollection.from_folder(tmp_path).entries == ()
    assert RecordingCollection.from_folder(tmp_path, max_depth=1).entries == collection.entries
    recording = collection.open(collection.entries[0])
    assert recording.source.locator == str(target.resolve())
    assert recording.source.dandi.dandiset_id == "000001"
    assert recording.source.dandi.version == "draft"
    assert recording.source.dandi.asset_path == "sub-demo/sample.nwb"
    assert [len(s.voltage.values) for s in recording.sweeps] == [100, 200]
    np.testing.assert_allclose(recording.sweeps[0].voltage.values, -69)
    np.testing.assert_allclose(recording.sweeps[0].current.values, 50)


@pytest.mark.parametrize(("levels", "inferred"), [((0., 200.), True), ((0., 200e-12), False)])
def test_nwb_current_calibration(write_test_nwb, tmp_path: Path, levels, inferred: bool) -> None:
    """Repair pA mislabeled as amperes and retain valid SI commands."""
    path = tmp_path / "sample.nwb"
    write_test_nwb(path, levels, conversion=1.)
    recording = LoaderRegistry().open(path)
    store = NativeStore(tmp_path / "sample.zarr")
    store.create(recording)
    for sweep, restored, expected in zip(recording.sweeps, store.read_recording().sweeps, (0., 200.)):
        np.testing.assert_allclose(sweep.current.values, expected)
        calibration = sweep.nwb_source.current_calibration
        assert calibration.inferred_raw_pa is inferred
        assert calibration.declared_conversion == 1.
        assert calibration.scale_to_pa == (1. if inferred else 1e12)
        assert restored.nwb_source.current_calibration == calibration


def test_nwb_ambiguous_current_units(write_test_nwb, tmp_path: Path) -> None:
    """Reject default-metadata commands when both pA and nA fit the bound."""
    path = tmp_path / "sample.nwb"
    write_test_nwb(path, (0., 10.), conversion=1.)
    with pytest.raises(ValueError, match="cannot infer stimulus units"):
        LoaderRegistry().open(path)


def test_remote_dandiset_lists_pages_and_caches_selected_nwb(write_test_nwb, tmp_path: Path, monkeypatch) -> None:
    """Exercise paginated discovery, lazy download, cache reuse, and provenance."""
    from io import BytesIO
    from pathlib import PurePosixPath

    from sanpy2.loaders import dandi

    local = tmp_path / "sample.nwb"
    write_test_nwb(local)
    content = local.read_bytes()
    asset_id = "00000000-0000-0000-0000-000000000001"
    web = "https://dandiarchive.org/dandiset/001261/0.250917.2023"
    listing = "https://api.dandiarchive.org/api/dandisets/001261/versions/0.250917.2023/assets/"
    asset_path = "sub-example/sample.nwb"
    download = f"{listing}{asset_id}/download/"
    page = {"results": [{"asset_id": asset_id, "path": asset_path, "size": len(content)}], "next": None}
    requests = []

    def open_url(url: str, timeout: int) -> BytesIO:
        assert timeout > 0
        requests.append(url)
        payload = {
            listing: json.dumps({"results": [{"path": "dataset_description.json"}], "next": "?page=2"}).encode(),
            f"{listing}?page=2": json.dumps(page).encode(),
            download: content,
        }
        return BytesIO(payload[url])

    monkeypatch.setattr(dandi, "urlopen", open_url)
    catalog = dandi.RemoteDandiset.from_url(web)
    assert requests == [listing, f"{listing}?page=2"]
    assert [asset.path.as_posix() for asset in catalog.assets] == [asset_path]
    cache = tmp_path / "cache"
    collection = RecordingCollection.from_source(web, cache_root=cache)
    row, = collection.metadata_table().rows
    assert download not in requests
    assert row.dandiset_id == "001261"
    cached = catalog.download(PurePosixPath(asset_path), cache)
    assert not cached.cache_hit
    assert cached.local_path == cache.resolve() / "001261" / "0.250917.2023" / f"{asset_id}.nwb"
    recording = cached.open()
    reused = catalog.download(PurePosixPath(asset_path), cache)
    assert reused.cache_hit and reused.local_path == cached.local_path
    again, = collection.open_selection(row.selection_key)
    assert requests.count(download) == 1
    assert recording.source.locator == download
    assert recording.source.dandi.asset_id == asset_id
    assert recording.source.dandi.version == "0.250917.2023"
    np.testing.assert_equal(again.sweeps[0].voltage.values, recording.sweeps[0].voltage.values)
    np.testing.assert_equal(recording.sweeps[0].voltage.values, LoaderRegistry().open(local).sweeps[0].voltage.values)


def test_failed_remote_download_leaves_no_cached_file(tmp_path: Path, monkeypatch) -> None:
    """Reject truncated downloads and remove the staged file."""
    from io import BytesIO
    from pathlib import PurePosixPath
    from uuid import UUID

    from sanpy2.loaders import dandi

    path = PurePosixPath("sub-test/file.nwb")
    asset = dandi.DandiAsset(UUID(int=1), path, 12)
    catalog = dandi.RemoteDandiset("001261", "0.250917.2023", (asset,))
    monkeypatch.setattr(dandi, "urlopen", lambda *args, **kwargs: BytesIO(b"short"))
    with pytest.raises(OSError, match="byte count"):
        catalog.open(path, tmp_path)
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


def test_inspect_local_dandiset_script(write_test_nwb, tmp_path: Path) -> None:
    """Run the local catalog and selected-asset CLI against a generated NWB."""
    nwb = tmp_path / "sample.nwb"
    write_test_nwb(nwb)
    script = Path(__file__).resolve().parents[1] / "scripts/dandi/inspect_dandiset.py"
    listed = subprocess.run([sys.executable, str(script), str(tmp_path)],
                            check=True, capture_output=True, text=True)
    assert listed.stdout.splitlines() == ["sample.nwb"]
    opened = subprocess.run([sys.executable, str(script), str(tmp_path), nwb.name],
                            check=True, capture_output=True, text=True)
    assert "Sweeps: 2" in opened.stdout


def test_collection_catalog_and_selection(write_test_nwb, tmp_path: Path, monkeypatch) -> None:
    """Catalog without reading files and use selection keys independently of row order."""
    path = tmp_path / "two.nwb"
    write_test_nwb(path, multi=True)
    writeABF1(np.zeros((2, 1600)), str(tmp_path / "one.abf"), 10_000, units="mV")
    collection = RecordingCollection.from_source(tmp_path)
    with monkeypatch.context() as patch:
        def reject_open(*args, **kwargs):
            pytest.fail("Catalog metadata opened a waveform file")

        patch.setattr(LoaderRegistry, "open_recordings", reject_open)
        table = collection.metadata_table()
        assert table.column_schema["selection_key"]["gui_visible_by_default"] is False
        frame = table.to_dataframe().sort_values("source", ascending=False)
        assert frame["sweep_count"].isna().all()
        assert "2 entries" in str(collection)
    groups = collection.open_selection(frame.iloc[0]["selection_key"])
    assert len(groups) == 2
    assert len(tuple(collection)) == 3
    assert len(collection.to_table().rows) == 3
    assert groups[0].to_row().sweep_count == 1
    assert "electrode" in str(groups[0])


def test_collection_browser_opens_only_on_request(write_test_nwb, tmp_path: Path, monkeypatch) -> None:
    """Select a visible row, open its asset, and require an electrode choice."""
    widgets = pytest.importorskip("ipywidgets")
    from sanpy2.gui import collection_browser as browser

    write_test_nwb(tmp_path / "multi.nwb", multi=True)
    collection = RecordingCollection.from_source(tmp_path)
    opened = []
    plotted = []
    open_selection = RecordingCollection.open_selection

    def open_group(self, key):
        opened.append(key)
        return open_selection(self, key)

    def viewer(recording):
        plotted.append(recording)
        return widgets.Label(str(recording))

    monkeypatch.setattr(RecordingCollection, "open_selection", open_group)
    monkeypatch.setattr(browser, "sweep_browser", viewer)
    _, grid, button, _, groups, _ = browser.collection_browser(collection).children
    headers = [cell.value for cell in grid.children if isinstance(cell, widgets.HTML)]
    assert not any("Selection Key" in value for value in headers)
    row_button, = (cell for cell in grid.children if isinstance(cell, widgets.Button))
    row_button.click()
    assert not opened
    button.click()
    assert opened == [collection.metadata_table().rows[0].selection_key]
    assert not plotted
    groups.children[0].value = 1
    assert len(plotted[0].sweeps[0].voltage.values) == 200


def test_nwb_response_trims_nan_padding(write_test_nwb, tmp_path: Path, caplog) -> None:
    """Keep measured response samples and the original NWB stimulus and span."""
    path = tmp_path / "padded.nwb"
    write_test_nwb(path, missing_at=slice(30, None))
    recording, = RecordingCollection.from_source(tmp_path)
    sweep = recording.sweeps[0]
    np.testing.assert_allclose(sweep.voltage.values, np.full(30, -69.))
    assert sweep.voltage.time_s.size == 30
    assert sweep.current.values.size == 100
    assert sweep.nwb_source.response_sample_count == 100
    assert len(recording.sweeps[1].voltage.values) == 200
    assert "padded.nwb: sweep 0, series 'response0'" in caplog.text
    from sanpy2.native_analysis.analyzer import AnalysisSession
    from sanpy2.native_analysis.settings import PassiveSettings as NativePassive

    assert sweep.loader_issue.code == "truncated_voltage_response"
    assert recording.sweeps[1].loader_issue is None
    session = AnalysisSession(recording)
    assert session.analyze_qc().get_sweep(0).qc is None
    session.analyze_passive(NativePassive(role="seal_test"))
    session.analyze_spikes()
    run = session.analyze_passive(NativePassive(role="stim"))
    excluded = run.get_sweep(0)
    assert run.file.detection_excluded_count == 1
    assert recording.to_row(run=run).detection_coverage == "complete"
    assert excluded.detection_status == "excluded"
    assert excluded.spikes is excluded.seal_test is excluded.stim_passive is None
    assert len(excluded.issues) == 1 and excluded.issues[0].feature_group == "loader"
    assert run.get_sweep(1).detection_status != "excluded"
    store = NativeStore(tmp_path / "padded.zarr")
    store.create(recording, waveform_backend="zarr")
    store.append_run(run)
    assert store.read_recording().sweeps[0].loader_issue == sweep.loader_issue
    assert store.read_run(run.run_id).get_sweep(0) == excluded
    assert "trimmed 70 trailing NaN voltage samples" in caplog.text
    assert "kept 30 of 100 response samples" in caplog.text


@pytest.mark.parametrize("missing_at", [0, 20, slice(1, None), slice(None)])
def test_nwb_response_rejects_non_padding_nan(write_test_nwb, tmp_path: Path, missing_at) -> None:
    """Keep reporting invalid samples when no usable contiguous prefix exists."""
    path = tmp_path / "broken.nwb"
    write_test_nwb(path, missing_at=missing_at)
    with pytest.raises(ValueError, match="non-finite values"):
        load_recording(path)


@pytest.mark.parametrize("workers", [1, 2])
def test_batch_saves_each_nwb_group_and_reports_source_failure(write_test_nwb, tmp_path: Path, workers: int) -> None:
    """Reopen every published batch_report entry after a mixed batch."""
    import csv

    write_test_nwb(tmp_path / "a.nwb", multi=True)
    (tmp_path / "b.nwb").write_bytes(b"unreadable")
    output = tmp_path / "batch"
    script = Path(__file__).resolve().parents[1] / "scripts/analyze/analyze_collection.py"
    args = [sys.executable, str(script), str(tmp_path), "--workers", str(workers),
            "--output-dir", str(output)]
    subprocess.run(args, check=True, capture_output=True, text=True)
    batch_report = output / "sanpy2/batch_report.csv"
    with batch_report.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [(row["entry"], row["group_index"], row["batch_status"]) for row in rows] == [
        ("a.nwb", "0", "saved"), ("a.nwb", "1", "saved"), ("b.nwb", "", "failed"),
    ]
    for row, count in zip(rows[:2], (100, 200), strict=True):
        store = NativeStore(output / row["output_path"])
        recording = store.read_recording()
        assert len(recording.sweeps[0].voltage.values) == count
        assert store.read_run(row["run_id"]).file.recording_id == recording.recording_id
    assert rows[-1]["error"] and not rows[-1]["output_path"]
    assert not list(output.glob(".staging-*"))
    existing_batch_report = batch_report.read_bytes()
    repeated = subprocess.run(args, capture_output=True, text=True)
    assert repeated.returncode != 0
    assert batch_report.read_bytes() == existing_batch_report


@pytest.mark.parametrize("conversion", [1.0, 1e-12])
def test_derivative_scientific_provenance(write_test_nwb, tmp_path, conversion):
    """Compare the original and derivative physical traces and flag only inferred scales."""
    from sanpy2.exporters.dandiset import DandisetExportConfig, export_dandiset

    source = tmp_path / "input"
    source.mkdir()
    path = source / "sample.nwb"
    write_test_nwb(path, (0., 200.), conversion=conversion)
    catalog = RecordingCollection.from_folder(source)
    catalog.update_metadata("R000001", animal_id="001", sex="M", age="P5W")
    config = DandisetExportConfig(name="Test", description="Example", license="spdx:CC0-1.0",
                                   species="Mus musculus")
    report = export_dandiset(catalog, tmp_path / "out", config, validate=False)
    assert report.metadata_validation_passed is None
    assert ("inferred raw" in (report.output_dir / "dandiset.yaml").read_text()) == (conversion == 1)
    with NWBHDF5IO(path, "r") as original, NWBHDF5IO(report.assets[0], "r") as exported:
        before, after = original.read(), exported.read()
        assert before.identifier != after.identifier and before.identifier in after.notes
        assert ("inferred raw" in after.notes) == (conversion == 1)
        assert before.session_start_time == after.session_start_time
        for name, series in before.acquisition.items():
            result = after.acquisition[name]
            assert (series.starting_time, series.rate) == (result.starting_time, result.rate)
            np.testing.assert_allclose(series.data[:] * series.conversion + series.offset,
                                       result.data[:] * result.conversion + result.offset)
        for name, series in before.stimulus.items():
            result = after.stimulus[name]
            assert result.conversion == 1e-12
            np.testing.assert_allclose(series.data[:], result.data[:])
