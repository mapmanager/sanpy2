"""Check raw QC statistics, independent reruns, issue reference and displays."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from sanpy2.epochs import Epoch, EpochTable
from sanpy2.native import NativeStore
from sanpy2.native_analysis.analyzer import AnalysisSession, analyze, analyze_qc
from sanpy2.native_analysis.issues import IssueCode, issue_table
from sanpy2.native_analysis.presets import write_preset_table
from sanpy2.native_analysis.reference import write_reference
from sanpy2.native_analysis.settings import AnalysisSettings, PassiveSettings, QcSettings
from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace


@pytest.fixture
def recording() -> Recording:
    """Provide two known baseline slopes and a large intervening deflection."""
    t = np.arange(600) / 1000
    mv = np.where(t < .2, -70 + 2*t, np.where(t < .4, 30, -60 - 4*t))
    epochs = EpochTable(epochs=tuple(
        Epoch(epoch_id=i, role=role, start_s=start, stop_s=stop, command_level_pa=level,
              waveform_type="step" if level else "constant")
        for i, role, start, stop, level in [(5, "baseline", 0, .2, 0), (1, "seal_test", .2, .4, -20),
                                           (9, "baseline", .4, .6, 0)]))
    sweep = Sweep(13, Trace(t, mv), Trace(t, np.zeros_like(t)), epochs)
    return Recording(SourceProvenance(locator="/qc.abf", format="abf", loader_version="test"), (sweep,))


def test_raw_windows(recording):
    """Measure actual baseline samples and signed changes without detection."""
    run = analyze(recording, AnalysisSettings(detection=None, qc=QcSettings()))
    result = run.get_sweep(13)
    assert result.detection_status == "not_requested" and result.spikes is None
    q = result.qc
    assert q.window_source == "baseline" and not q.issues
    assert (q.pre_epoch_id, q.post_epoch_id) == (5, 9)
    assert q.pre_count == q.post_count == 100
    assert q.pre_start_s == pytest.approx(.1)
    assert q.pre_slope_mv_per_s == pytest.approx(2)
    assert q.post_slope_mv_per_s == pytest.approx(-4)
    assert q.post_fit_stop_mv == pytest.approx(-62.4)
    x, y = recording.sweeps[0].voltage.values.reshape(6, 100)[[1, 5]]
    assert q.pre_rms_mv == pytest.approx(x.std())
    assert q.post_peak_to_peak_mv == pytest.approx(np.ptp(y))
    assert q.delta_vm_mv == pytest.approx(y.mean() - x.mean())
    assert q.delta_rms_mv == pytest.approx(y.std() - x.std())


def test_fallback_and_partial(recording):
    """Keep measured statistics when one window cannot be used."""
    sweep, = recording.sweeps
    raw = replace(recording, sweeps=(replace(sweep, epochs=EpochTable()),))
    q = analyze_qc(raw, QcSettings(pre_offset_ms=5, post_offset_ms=10)).sweeps[0].qc
    assert q.window_source == "sweep_edges" and q.pre_epoch_id is None
    assert q.pre_start_s == pytest.approx(.005) and q.post_stop_s == pytest.approx(.59)
    partial = analyze_qc(recording, QcSettings(pre_window_ms=201))
    q = partial.sweeps[0].qc
    assert q.pre_mean_mv is q.delta_vm_mv is None and q.post_mean_mv is not None
    assert {i.code for i in q.issues} == {"window_outside_coverage", "missing_dependency"}
    assert set(partial.to_tables().issues.owner) == {"qc"}
    short = analyze_qc(raw, QcSettings(pre_window_ms=1)).sweeps[0].qc
    assert short.pre_count == 1 and short.issues[0].code == "insufficient_samples"
    with pytest.raises(ValueError):
        QcSettings(pre_offset_ms=-1)


def test_rerun_and_persistence(recording, tmp_path):
    """Round-trip QC with partial measurements, spikes, seal and provenance."""
    session = AnalysisSession(recording)
    first = session.analyze_qc()
    session.analyze_spikes()
    run = session.analyze_passive(PassiveSettings(role="seal_test"))
    assert run.sweeps[0].qc == first.sweeps[0].qc and run.provenance.qc == first.provenance.qc
    changed = session.analyze_qc(QcSettings(post_window_ms=300))
    assert changed.sweeps[0].spikes == run.sweeps[0].spikes
    assert changed.sweeps[0].seal_test == run.sweeps[0].seal_test
    assert changed.to_tables().qc.post_mean_mv.isna().all()
    store = NativeStore(tmp_path / "test.zarr")
    store.create(recording, waveform_backend="zarr")
    bad_qc = first.sweeps[0].qc.model_copy(update={"pre_epoch_id": 1})
    bad_sweep = first.sweeps[0].model_copy(update={"qc": bad_qc})
    with pytest.raises(ValueError, match="invalid baseline"):
        store.append_run(first.model_copy(update={"sweeps": (bad_sweep,)}))
    for snapshot in (first, changed):
        store.append_run(snapshot)
        assert store.read_run(snapshot.run_id) == snapshot


def test_definitions(tmp_path):
    """Every enum member has a published reference entry."""
    frame = issue_table()
    assert frame.code.tolist() == [c.value for c in IssueCode]
    docs = Path(__file__).resolve().parents[2] / "docs"
    output = tmp_path / "table.md"
    write_reference(output, frame)
    assert output.read_text() == (docs / "native-issues.md").read_text()
    write_preset_table(output, "qc")
    assert output.read_text() == (docs / "presets/qc.md").read_text()


def test_qc_widget(recording, monkeypatch):
    """Changing the view leaves measurements alone until explicitly applied."""
    pytest.importorskip("ipywidgets")
    pytest.importorskip("plotly")
    from sanpy2.gui.qc_viewer import qc_browser

    plots = []
    monkeypatch.setattr("IPython.display.display", plots.append)
    session = AnalysisSession(recording)
    widget = qc_browser(session)
    apply = widget.children[0].children[1]
    apply.click()
    run = session.run
    widget.children[1].value = "pre"
    assert len(plots[-1].data[0].x) == 100
    assert plots[-1].data[-1].y[0] == pytest.approx(-69.8)
    widget.children[2].children[0].value = 40
    assert session.run is run
    apply.click()
    assert session.run.sweeps[0].qc.pre_count == 40
    widget.children[2].children[0].value = -1
    apply.click()
    assert widget.children[3].value and session.run.sweeps[0].qc.pre_count == 40
