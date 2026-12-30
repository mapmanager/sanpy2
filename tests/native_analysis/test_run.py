"""Exercise recording analysis, scalar table ownership and run-aware plotting."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.native_analysis.settings import AnalysisSettings, FiSettings, PassiveSettings, QcSettings
from sanpy2.native_analysis.tables import SpikeRow
from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace


def _recording(*sweeps: Sweep) -> Recording:
    return Recording(SourceProvenance(locator="/example.abf", format="abf", loader_version="test"), sweeps)


def _quiet(sweep_id: int, length: int = 100) -> Sweep:
    return Sweep(sweep_id, Trace(np.arange(length) / 10000, np.zeros(length)))


def test_recording_and_snapshots() -> None:
    recording = load_recording(Path(__file__).parents[1] / "data/abf/2021_07_20_0010.abf")
    run = analyze(recording)
    assert run.provenance.source == recording.source
    assert run.provenance.analyzer == "native"
    assert run.provenance.detection.sanpy2_version
    assert run.file.spike_count == 106
    assert recording.to_row(run=run).spike_count == 106
    assert AnalysisRun.model_validate_json(run.model_dump_json()) == run
    for sweep in recording.sweeps:
        result = run.get_sweep(sweep.sweep_id)
        expected = detect_spikes(sweep.voltage, current=sweep.current)
        for spike, raw in zip(result.spikes, expected, strict=True):
            assert spike.model_dump(exclude={"epoch_id", "epoch_role"}) == raw.model_dump()
            epoch = sweep.epochs.epoch_at(raw.threshold_s)
            assert (spike.epoch_id, spike.epoch_role) == (epoch.epoch_id, epoch.role)
    tables = run.to_tables()
    assert len(tables.file) == 1 and len(tables.sweeps) == len(recording.sweeps)
    assert len(tables.spikes) == run.file.spike_count
    assert "issues" not in tables.spikes
    assert "plots" in SpikeRow.model_json_schema()["properties"]["fast_ahp_hw50_s"]
    assert set(tables.spikes.run_id) == {run.run_id}
    assert set(tables.spikes.recording_id) == {recording.recording_id}
    assert not tables.issues.empty
    for row in tables.issues.itertuples():
        spike = run.get_sweep(row.sweep_id).spikes[row.spike_id]
        assert spike.epoch_id == row.epoch_id
        assert spike.issues[row.issue_id].code == row.code
    tables.spikes.loc[0, "peak_mv"] = -999
    assert run.to_tables().spikes.loc[0, "peak_mv"] != -999


def test_silent_failed_and_partial() -> None:
    short, quiet = _quiet(17, 4), _quiet(2)
    settings = AnalysisSettings(detection=DetectionParameters(filter_method="butterworth"))
    recording = _recording(short, quiet)
    run = analyze(recording, settings)
    assert run.settings == settings
    assert run.get_sweep(17).spike_count is None
    assert run.get_sweep(2).spike_count == 0
    assert run.file.spike_count == 0
    assert recording.to_row(run=run).detection_coverage == "partial"
    tables = run.to_tables()
    assert tables.spikes.empty and str(tables.spikes.spike_id.dtype) == "Int64"
    assert tables.issues.code.tolist() == ["detection_failed"]
    assert tables.issues.spike_id.isna().all()
    assert tables.issues.sweep_id.tolist() == [17]
    with pytest.raises(KeyError):
        run.get_sweep(0)
    assert analyze(_recording(short), settings).file.spike_count is None
    assert analyze(_recording(quiet)).to_tables().issues.empty


def test_fi_requires_detection() -> None:
    settings = AnalysisSettings(seal_test=PassiveSettings(role="seal_test"), qc=QcSettings(), fi=FiSettings())
    assert analyze(_recording(_quiet(1)), settings).fi.observed_rheobase_pa is None
    with pytest.raises(ValueError, match="FI requires"):
        AnalysisSettings(detection=None, fi=FiSettings())
    with pytest.raises(ValueError, match="increase"):
        FiSettings(current_range_pa=(10, -10))


@pytest.mark.parametrize("backend", ["matplotlib", "plotly"])
def test_plot_run(backend: str) -> None:
    pytest.importorskip(backend)
    if backend == "matplotlib":
        import matplotlib.pyplot as plt
        from sanpy2.native_analysis.plotting.matplotlib import plot_run
    else:
        from sanpy2.native_analysis.plotting.plotly import plot_run
    recording = _recording(_quiet(17))
    run = analyze(recording)
    for sid in (None, 17):
        fig = plot_run(recording, run, sid)
        if backend == "matplotlib":
            plt.close(fig)
        else:
            assert fig.data
    with pytest.raises(ValueError, match="match"):
        plot_run(replace(recording, recording_id="other"), run)
    with pytest.raises(KeyError):
        plot_run(recording, run, 0)


def test_standard_analysis_requests() -> None:
    """Keep direct analysis spike-only and both batch configurations explicit."""
    spikes = AnalysisSettings()
    assert spikes.detection == DetectionParameters()
    assert spikes.qc is spikes.fi is spikes.seal_test is spikes.stim_passive is None
    assert AnalysisSettings.all_steps(passive=False) == AnalysisSettings(qc=QcSettings(), fi=FiSettings())
    assert AnalysisSettings.all_steps() == AnalysisSettings(
        qc=QcSettings(), fi=FiSettings(),
        seal_test=PassiveSettings(role="seal_test"), stim_passive=PassiveSettings(role="stim"),
    )
