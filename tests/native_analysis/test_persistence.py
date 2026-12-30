"""Exercise interactive spike reruns and independent v15 row reconstruction."""

from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pytest
import zarr

from sanpy2.epochs import EpochRole
from sanpy2.native import NativeStore
from sanpy2.native_analysis.analyzer import AnalysisSession, analyze, analyze_spikes
from sanpy2.native_analysis.issues import AnalysisIssue, IssueCode
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.settings import AnalysisSettings
from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace


@pytest.fixture
def recording() -> Recording:
    """Include partial widths, a short sweep and a quiet sweep in source order."""
    source = SourceProvenance(locator="/example.abf", format="abf", loader_version="test")
    return Recording(source, (
        Sweep(17, Trace(np.arange(5) / 1000, np.array([-60., -60., -10., 40., 0.]))),
        Sweep(3, Trace(np.arange(100) / 10000, np.zeros(100))),
    ))


def test_session_reruns(recording, tmp_path: Path) -> None:
    store = NativeStore(tmp_path / "recording")
    store.create(recording, waveform_backend="zarr")
    session = AnalysisSession(recording)
    empty = session.run
    assert empty == analyze(recording, AnalysisSettings(detection=None)).model_copy(update={"run_id": empty.run_id})
    assert empty.get_sweep(3).detection_status == "not_requested"
    assert empty.file.spike_count is None and empty.file.detection_failure_count == 0
    assert recording.to_row(run=empty).detection_coverage == "not_run"
    first = session.analyze_spikes()
    assert first.get_sweep(3).spikes == ()
    assert first.file.spike_count == 1
    assert first.get_sweep(17).spikes[0].hw50_rising_s is not None
    assert first.get_sweep(17).spikes[0].hw50_s is None
    assert set(first.to_tables().issues.owner) == {"spike"}
    second = session.analyze_spikes(DetectionParameters(filter_method="butterworth"))
    assert session.run is second
    assert second.get_sweep(17).detection_status == "failed"
    assert second.get_sweep(17).spikes is None
    assert second.file.spike_count == 0
    assert set(second.to_tables().issues.owner) == {"sweep"}
    for run in (empty, first, second):
        store.append_run(run)
        assert store.read_metadata(run_id=run.run_id) == recording.to_row(run=run)
        assert store.read_run(run.run_id) == run
    resumed = AnalysisSession(store.read_recording(), store.read_run(second.run_id))
    third = resumed.analyze_spikes()
    assert third.sweeps == first.sweeps
    assert third.provenance.detection.started_at >= first.provenance.detection.started_at
    store.append_run(third)
    assert len(set(store.run_ids())) == 4
    assert store.read_run(first.run_id) == first
    with pytest.raises(FileExistsError):
        store.append_run(first)
    with pytest.raises(ValueError, match="match"):
        analyze_spikes(replace(recording, recording_id="different"), run=first)
    index = json.loads((store.path / "sanpy2.json").read_text())
    for entry in index["runs"]:
        assert entry["results_schema_version"] == 15
        assert set(entry["tables"]) == {"file", "sweeps", "issues", "spikes", "passive", "qc", "fi", "fi_steps"}
        for link in entry["tables"].values():
            assert (store.path / link["path"]).is_file()
            assert (store.path / link["schema_path"]).is_file()


def test_reject_wrong_onset_role(recording, tmp_path: Path) -> None:
    """A valid epoch ID alone cannot establish the saved spike's role."""
    store = NativeStore(tmp_path / "recording")
    store.create(recording, waveform_backend="zarr")
    run = analyze_spikes(recording)
    sweep, quiet = run.sweeps
    spike = sweep.spikes[0].model_copy(update={"epoch_role": EpochRole.STIM})
    wrong = sweep.model_copy(update={"spikes": (spike,)})
    with pytest.raises(ValueError, match="invalid onset epoch"):
        store.append_run(run.model_copy(update={"sweeps": (wrong, quiet)}))


def test_independent_sweep_issue_survives_repeat(recording, tmp_path) -> None:
    first = analyze(recording)
    issue = AnalysisIssue(feature="example", feature_group="qc", code=IssueCode.WINDOW_EDGE,
                          severity="warning", description="Retain this unrelated warning")
    prior = first.sweeps[0].model_copy(update={"issues": (issue,)})
    base = first.model_copy(update={"sweeps": (prior, first.sweeps[1]), "issues": (issue,)})
    rerun = analyze_spikes(recording, DetectionParameters(min_peak_mv=100), run=base)
    assert rerun.sweeps[0].issues == (issue,)
    assert rerun.file.spike_count == 0
    assert base.file.spike_count == 1
    assert rerun.issues == (issue,)
    store = NativeStore(tmp_path / "issues")
    store.create(recording, waveform_backend="zarr")
    store.append_run(rerun)
    assert store.read_run(rerun.run_id) == rerun


def test_bad_owner_and_old_schema(recording, tmp_path: Path) -> None:
    store = NativeStore(tmp_path / "recording")
    store.create(recording, waveform_backend="zarr")
    run = analyze(recording)
    store.append_run(run)
    path = store.path / "sanpy2/analysis/runs" / run.run_id
    table = path / "tables/issues.csv"
    table.write_text(table.read_text().replace(",spike,", ",sweep,"))
    with pytest.raises(ValueError, match="owner"):
        store.read_run(run.run_id)
    zarr.open_group(str(path), mode="r+").attrs["results_schema_version"] = 8
    with pytest.raises(ValueError, match="Unsupported results schema"):
        store.read_metadata(run_id=run.run_id)
    assert store.read_recording().recording_id == recording.recording_id


def test_interactive_access(recording: Recording, tmp_path: Path, monkeypatch) -> None:
    """Read single-sweep rows and schemas with the same identities as native export."""
    from sanpy2.collection import CollectionTable

    assert recording.get_sweep(17) is recording.sweeps[0]
    with pytest.raises(KeyError):
        recording.get_sweep(0)
    run = AnalysisSession(recording).analyze_spikes()
    table = CollectionTable.from_recording(recording, run=run)
    assert table.rows[0].item_id == "R000001"
    assert table.rows[0].run_id == run.run_id
    assert CollectionTable.from_recording(recording).rows[0].run_id is None
    store = NativeStore(tmp_path / "native")
    store.create(recording, waveform_backend="zarr")
    store.append_run(run)
    index = json.loads((store.path / "sanpy2.json").read_text())
    links = index["runs"][0]["tables"]
    for name, link in links.items():
        assert run.get_schema(name) == json.loads((store.path / link["schema_path"]).read_text())
        if name not in ("file", "fi"):
            assert run.get_rows(name, sweep_id=17) == [r for r in run.get_rows(name) if r.sweep_id == 17]
    assert run.get_rows("spikes", sweep_id=3) == []
    with pytest.raises(KeyError):
        run.get_rows("spikes", sweep_id=0)
    with pytest.raises(KeyError):
        run.get_rows("unknown")
    with pytest.raises(ValueError, match="recording-wide"):
        run.get_rows("file", sweep_id=17)

    def unexpected_read(*args, **kwargs):
        pytest.fail("Metadata access read waveform samples")

    monkeypatch.setattr(zarr.Array, "__getitem__", unexpected_read)
    metadata = store.read_recording_metadata()
    assert metadata.acquisition == recording.acquisition
    assert metadata.source == recording.source
    assert metadata.experimental_metadata == recording.metadata
