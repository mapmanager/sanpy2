"""Verify collection analysis across real worker processes and bad inputs."""

import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest
from pyabf.abfWriter import writeABF1

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.collection import RecordingCollection


def test_batch_processes_match_serial_and_isolate_bad_files(tmp_path: Path) -> None:
    """Keep order and successful results in the presence of a broken recording."""
    writeABF1(np.zeros((2, 1600)), str(tmp_path / "a.abf"), 10_000, units="mV")
    (tmp_path / "b.abf").write_bytes(b"invalid")
    writeABF1(np.zeros((2, 1600)), str(tmp_path / "c.abf"), 10_000, units="mV")
    collection = RecordingCollection.from_folder(tmp_path)
    analyzer = CollectionAnalyzer()
    serial = list(analyzer.analyze(collection))
    assert [item.entry.name for item in serial] == ["a.abf", "b.abf", "c.abf"]
    assert serial[0].source.locator == str((tmp_path / "a.abf").resolve())
    assert serial[1].run is None and serial[1].error
    assert serial[2].run.file.detection_success_count == 2
    with pytest.raises(ValueError, match="at least one"):
        list(analyzer.analyze(collection, workers=0))

    script = Path(__file__).resolve().parents[1] / "scripts/analyze/analyze_collection.py"
    response = subprocess.run(
        [sys.executable, str(script), str(tmp_path), "--workers", "2", "--no-passive"],
        check=True, capture_output=True, text=True,
    )
    parallel = [json.loads(row) for row in response.stdout.splitlines()]
    assert [row["entry"] for row in parallel] == ["a.abf", "b.abf", "c.abf"]
    assert [r["detection_coverage"] for r in parallel] == ["complete", "not_run", "complete"]
    assert parallel[1]["error"] == serial[1].error
    for index in (0, 2):
        assert parallel[index]["summary"]["detection_success_count"] == serial[index].run.file.detection_success_count
        assert parallel[index]["summary"]["spike_count"] == serial[index].run.file.spike_count


def test_runtime_report_and_zero_spikes(tmp_path: Path) -> None:
    """Zero is a measured result. Unreadable files have no measurements."""
    from sanpy2.analysis.batch import get_batch_report_df
    from sanpy2.collection import SavedCollection

    writeABF1(np.zeros((2, 1600)), str(tmp_path / "a.abf"), 10_000, units="mV")
    (tmp_path / "b.abf").write_bytes(b"invalid")
    collection = RecordingCollection.from_folder(tmp_path)
    report = get_batch_report_df(CollectionAnalyzer().analyze(collection))
    assert list(report.batch_status) == ["analyzed", "failed"]
    assert report.spike_count[0] == 0 and report.spike_count.isna()[1]
    assert report.output_path.isna().all()
    target = tmp_path / "out"
    published = get_batch_report_df(CollectionAnalyzer().analyze(collection, output_dir=target, waveform_backend="zarr"))
    saved = SavedCollection.open(target)
    assert saved.get_batch_report_df().equals(published)
    row, = saved.to_table().rows
    assert row.spike_count == 0 and row.detection_success_count == 2 and row.detection_failure_count == 0
    run = saved.read_run(row.recording_id)
    assert all(s.detection_status == "ok" and s.spike_count == 0 and s.spikes == () for s in run.sweeps)
    assert saved.get_pooled_tables().spikes.empty


def test_native_pool_round_trip(tmp_path: Path) -> None:
    """Keep repeated sweep IDs separate and preserve native rows on refresh."""
    from pandas.testing import assert_frame_equal
    from sanpy2.analysis.batch import BatchResults
    from sanpy2.collection import SavedCollection
    from sanpy2.native_analysis.run import AnalysisRun
    from sanpy2.native_analysis.settings import AnalysisSettings, QcSettings

    for name in ("a", "b"):
        writeABF1(np.zeros((2, 1600)), str(tmp_path / f"{name}.abf"), 10_000, units="mV")
    catalog = RecordingCollection.from_folder(tmp_path)
    analyzer = CollectionAnalyzer()
    target = tmp_path / "out"
    items = list(analyzer.analyze(catalog, output_dir=target, waveform_backend="zarr"))
    assert all(isinstance(item.run, AnalysisRun) for item in items)
    assert all(item.run.settings == AnalysisSettings.all_steps() for item in items)
    results = BatchResults(items)
    saved = SavedCollection.open(target)
    saved.refresh()
    memory = results.get_pooled_tables()
    disk = saved.get_pooled_tables()
    assert len(memory.file) == 2 and memory.file.cell_id.isna().all()
    assert len(memory.sweeps) == len(memory.qc) == 4
    assert memory.sweeps.sweep_id.nunique() == 2
    assert not memory.issues.empty
    for name, frame in vars(memory).items():
        assert frame.row_id.is_unique
        assert_frame_equal(frame, getattr(disk, name))
        layout = saved.get_nicepool_layout(name)
        assert len(layout["plots"]) == 4
        for plot in layout["plots"]:
            assert plot["showHover"] is False
            assert {plot["xColumn"], plot["yColumn"]} <= set(frame)
    results.update_metadata("R000001", cell_id="curated")
    assert results.get_pooled_tables("R000001").qc.cell_id.tolist() == ["curated"] * 2
    qc = analyzer.collect(catalog, settings=AnalysisSettings(detection=None, qc=QcSettings()))
    report = qc.get_batch_report_df()
    assert report.batch_status.eq("analyzed").all()
    assert report.detection_coverage.eq("not_run").all()
    assert report.spike_count.isna().all()
    assert report.detection_success_count.eq(0).all()
    assert report.detection_failure_count.eq(0).all()
    assert qc.get_pooled_tables().sweeps.detection_status.eq("not_requested").all()
    assert qc.get_pooled_tables().fi_steps.empty


def test_cg562_launcher_reuses_export(tmp_path: Path) -> None:
    """Reopening the demo should work without access to the source folder."""
    from runpy import run_path

    script = Path(__file__).resolve().parents[1] / "scripts/native_analysis/browse_cg562.py"
    launcher = run_path(str(script))
    assert launcher["BROWSER"] == script.parents[3] / "sanpy2-web"
    export = launcher["export_collection"]
    source = tmp_path / "input"
    source.mkdir()
    target = tmp_path / "demo"
    for i in range(3):
        writeABF1(np.zeros((2, 1600)), str(source / f"{i}.abf"), 10_000, units="mV")
    export(source, target)
    before = (target / "sanpy2/collection.csv").read_bytes()
    export(tmp_path / "unavailable", target)
    assert (target / "sanpy2/collection.csv").read_bytes() == before

    # A stale export must never be replaced, even when source files are available.
    summary = target / "sanpy2/collection.csv"
    layout = target / "sanpy2/nicepool/issues.json"
    layout_before = layout.read_bytes()
    summary.write_bytes(b"obsolete," + before)
    with pytest.raises(RuntimeError, match="Move the folder aside"):
        export(source, target)
    assert summary.read_bytes() == b"obsolete," + before
    assert layout.read_bytes() == layout_before
