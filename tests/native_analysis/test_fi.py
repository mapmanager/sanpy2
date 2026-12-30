"""Exercise sweep timing, stimulus boundaries, equal-level fits and native FI ownership."""

from pathlib import Path

import numpy as np
import pytest

from sanpy2.epochs import Epoch, EpochTable
from sanpy2.native import NativeStore
from sanpy2.native_analysis.analyzer import AnalysisSession, analyze
from sanpy2.native_analysis.fi import FiStepResult, summarize_fi
from sanpy2.native_analysis.settings import AnalysisSettings, FiSettings, PassiveSettings
from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace


def recording() -> Recording:
    """Build a short pulse family with spikes outside and inside each step."""
    sweeps = []
    t = np.arange(8000) / 10000
    for sid, (current, count) in enumerate([(-20, 0), (0, 1), (10, 0), (20, 1), (30, 2), (40, 3), (50, 0)]):
        voltage = np.full(len(t), -65.)
        for i in [500, *[1500, 2000, 3000][:count], 7000]:
            voltage[i:i+5] = [-60, -20, 30, 0, -40]
        baseline = Epoch(epoch_id=2, start_s=0, stop_s=.1, role="baseline",
                         waveform_type="constant", command_level_pa=5)
        step = Epoch(epoch_id=sid+10, start_s=.1, stop_s=.6, role="stim",
                     waveform_type="step", command_level_pa=5+current)
        sweeps.append(Sweep(sid, Trace(t, voltage), epochs=EpochTable(epochs=(baseline, step))))
    return Recording(SourceProvenance(locator="/fi.abf", format="abf", loader_version="test"), tuple(sweeps))


def test_stimulus_boundaries():
    """The first stim spike has a sweep interval but cannot begin an FI frequency pair alone."""
    session = AnalysisSession(recording())
    with pytest.raises(ValueError, match="spike detection"):
        session.analyze_fi()
    before = session.analyze_spikes()
    spikes = before.get_sweep(5).spikes
    rows = before.to_tables().spikes
    assert rows.loc[rows.sweep_id == 5, "epoch_role"].tolist() == [
        "baseline", "stim", "stim", "stim", "unknown",
    ]
    assert spikes[0].isi_s is spikes[0].instantaneous_frequency_hz is None
    assert spikes[1].isi_s == pytest.approx(.1)
    assert spikes[1].instantaneous_frequency_hz == pytest.approx(10)
    run = session.analyze_fi()
    assert run.get_sweep(5).spikes == spikes
    step = run.get_sweep(5).fi
    assert step.first_isi_s == pytest.approx(.05)
    assert step.first_frequency_hz == pytest.approx(20)
    assert step.mean_instantaneous_frequency_hz == pytest.approx(15)
    assert step.frequency_hz == 6
    assert step.first_last_frequency_ratio == pytest.approx(2)
    assert step.first_second_frequency_ratio == pytest.approx(2)
    assert step.first_spike_latency_s == pytest.approx(spikes[1].threshold_s - .1)
    assert run.get_sweep(4).fi.first_last_frequency_ratio is None
    assert run.get_sweep(3).fi.first_isi_s is None
    assert run.get_sweep(2).fi.frequency_hz == 0
    assert run.get_sweep(2).fi.first_spike_latency_s is None
    assert run.get_sweep(1).fi.issues[0].code == "zero_current_firing"
    assert run.fi.observed_rheobase_pa == 20 and run.fi.rheobase_sweep_id == 3
    assert run.fi.fi_decrease_count == 2 and run.fi.fi_max_decrease_hz == 6
    assert not run.fi.fi_monotonic and run.fi.fi_slope_hz_per_pa is not None
    assert run.get_sweep(6).fi.included_in_fi_fit
    assert run.fi.issues[0].code == "nonmonotonic_fi"


def test_fit_levels():
    """Repeat observations have equal weight per current level and plateaus are allowed."""
    def summary(currents, counts, settings=FiSettings()):
        steps = {i: FiStepResult(epoch_id=1, holding_current_pa=0, delta_current_pa=x, spike_count=n,
                                 frequency_hz=n, start_s=0, stop_s=1, duration_s=1)
                 for i, (x, n) in enumerate(zip(currents, counts, strict=True))}
        return summarize_fi(steps, settings)

    result = summary([30, 10, 10, 20], [6, 1, 3, 4])
    assert result.fi_fit_point_count == 3
    assert result.fi_slope_hz_per_pa == pytest.approx(.2)
    assert result.fi_r_squared == pytest.approx(1)
    assert result.fi_monotonic and result.fi_x_intercept_pa == pytest.approx(0)
    flat = summary([10, 20, 30], [2, 2, 2])
    assert flat.fi_slope_hz_per_pa == 0 and flat.fi_monotonic
    assert flat.fi_x_intercept_pa is flat.fi_r_squared is None
    assert {i.code for i in flat.issues} == {"zero_denominator", "zero_fit_slope"}
    quiet = summary([0, 10, 20], [1, 0, 0])
    assert quiet.observed_rheobase_pa is quiet.fi_slope_hz_per_pa is None
    assert summary([10, 20], [1, 2]).fi_slope_hz_per_pa is None
    assert summary([], []).fi_monotonic is None


def test_rerun_storage(tmp_path: Path):
    """Keep independent measurements, link diagnostics and invalidate FI on redetection."""
    rec = recording()
    first = analyze(rec, AnalysisSettings(fi=FiSettings()))
    session = AnalysisSession(rec, first)
    session.analyze_qc()
    assert session.analyze_passive(PassiveSettings(role="stim")).fi == first.fi
    changed = session.analyze_fi(FiSettings(current_range_pa=(20, 40)))
    assert changed.fi.observed_rheobase_pa == first.fi.observed_rheobase_pa
    assert changed.fi.fi_slope_hz_per_pa == pytest.approx(.2)
    tables = changed.to_tables()
    assert len(tables.fi) == 1 and len(tables.fi_steps) == 7
    assert tables.fi_steps.included_in_fi_fit.sum() == 3
    assert {"fi", "fi_step"} <= set(tables.issues.owner)
    store = NativeStore(tmp_path / "fi.zarr")
    store.create(rec, waveform_backend="zarr")
    store.append_run(changed)
    assert store.read_run(changed.run_id) == changed
    rerun = session.analyze_spikes()
    assert rerun.fi is rerun.settings.fi is rerun.provenance.fi is None
    assert all(s.fi is None for s in rerun.sweeps)
    assert rerun.to_tables().fi_steps.empty
    assert rerun.get_sweep(5).qc == changed.get_sweep(5).qc


def test_browser(monkeypatch):
    """Check displayed interval membership and inclusive bound changes."""
    pytest.importorskip("ipywidgets")
    pytest.importorskip("plotly")
    from sanpy2.gui.fi_viewer import fi_browser

    plots = []
    monkeypatch.setattr("IPython.display.display", plots.append)
    session = AnalysisSession(recording())
    session.analyze_spikes()
    session.analyze_fi()
    widget = fi_browser(session, sweep_id=5)
    assert len(plots[1].data[-1].x) == 2
    details = widget.children[3]
    assert "20 to 50 pA" in details.value
    assert "Full-curve decreases<br><b>2</b>" in details.value
    assert "Spikes<br><b>3</b>" in details.value
    for label, expected in [("First (Hz)", 20), ("Second (Hz)", 10), ("Last (Hz)", 10),
                            ("First / second", 2), ("First / last", 2)]:
        assert f"{label}<br><b>{expected}</b>" in details.value
    low, high, apply = widget.children[1].children
    low.value = "20"
    apply.click()
    assert widget.children[2].value
    high.value = "40"
    apply.click()
    assert session.run.fi.fi_fit_point_count == 3 and not widget.children[2].value
    assert "20 to 40 pA" in details.value and "Full-curve decreases<br><b>2</b>" in details.value
    high.value = "35"
    apply.click()
    assert "Selected range" in details.value and "20 to 30 pA" in details.value
    widget.children[0].children[0].value = 2
    assert "Spikes<br><b>0</b>" in details.value and "First (Hz)<br><b>—</b>" in details.value
