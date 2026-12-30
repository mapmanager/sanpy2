"""Check passive math, pulse selection, ownership and persistence on known signals."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from sanpy2.epochs import Epoch, EpochTable
from sanpy2.native import NativeStore
from sanpy2.native_analysis.analyzer import AnalysisSession, analyze, analyze_passive
from sanpy2.native_analysis.filtering import FilterSettings, filter_voltage
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.settings import AnalysisSettings, PassiveSettings
from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace


def pulse(role="seal_test", delta=-20, holding=0, sid=1, pulse_id=4, flat=False):
    """Build a 20 ms exponential with a signed 10 mV asymptotic response."""
    t = np.arange(1500) / 10000
    mv = np.full_like(t, -65.)
    if not flat:
        mv[300:1300] += delta / 2 * (1 - np.exp(-np.arange(1000) / 200))
    base = Epoch(epoch_id=0, start_s=0, stop_s=.03, role="baseline", waveform_type="constant",
                 command_level_pa=holding)
    step = Epoch(epoch_id=pulse_id, start_s=.03, stop_s=.13, role=role, waveform_type="step",
                 command_level_pa=holding + delta)
    return Sweep(sid, Trace(t, mv), epochs=EpochTable(epochs=(base, step)))


def recording(*sweeps):
    """Use source IDs independent of sweep positions."""
    return Recording(SourceProvenance(locator="/synthetic", format="abf", loader_version="1"), sweeps)


def test_windows_tau_resistance_and_sag() -> None:
    sweep = pulse()
    result = analyze_passive(recording(sweep), PassiveSettings(role="seal_test")).get_sweep(1).seal_test
    assert result.tau_s == pytest.approx(.02)
    assert result.tau_fit_asymptote_mv == pytest.approx(-75)
    assert result.tau_fit_amplitude_mv == pytest.approx(10)
    assert result.tau_fit_rmse_mv < 1e-6
    assert result.baseline_start_s == pytest.approx(.01)
    assert result.baseline_mv == result.resting_mv == -65
    assert result.steady_mv == pytest.approx(sweep.voltage.values[1100:1300].mean())
    assert result.input_resistance_mohm == pytest.approx((result.steady_mv + 65) * -50)
    assert result.sag_min_sample == 1299
    assert result.sag_ratio == pytest.approx(result.sag_mv / (-65 - result.sag_min_mv))
    assert {i.code for i in result.issues} == {"minimum_in_steady_window", "window_edge"}
    assert all(i.severity == "warning" for i in result.issues)


def test_signed_pulses_and_failure_isolation() -> None:
    rec = recording(pulse(holding=5), pulse(delta=20, sid=2), pulse(delta=0, sid=3), pulse(flat=True, sid=4))
    a, b, c, d = [s.seal_test for s in analyze_passive(rec, PassiveSettings(role="seal_test")).sweeps]
    assert a.resting_mv is None and a.baseline_mv == -65
    assert b.input_resistance_mohm == pytest.approx(a.input_resistance_mohm)
    assert b.sag_mv is None and b.tau_s == pytest.approx(.02)
    assert c.tau_s is c.input_resistance_mohm is None
    assert c.resting_mv == c.baseline_mv == -65
    assert [(i.code, i.feature) for i in c.issues] == [
        ("zero_current_step", "input_resistance_mohm"), ("zero_current_step", "tau_s")
    ]
    assert d.tau_s is None and d.input_resistance_mohm == 0
    assert {i.code for i in d.issues} >= {"fit_failed", "zero_denominator"}
    with pytest.raises(ValueError):
        PassiveSettings(role="stim", tau_start_ms=80)


def test_roles_reruns_and_store(tmp_path: Path) -> None:
    a = pulse()
    b = pulse(sid=6, pulse_id=1)
    c = pulse("stim", sid=9)
    rec = recording(a, b, c)
    session = AnalysisSession(rec)
    stim = PassiveSettings(role="stim", filter_method="median")
    with pytest.raises(ValueError, match="spike detection"):
        session.analyze_passive(stim)
    seal = session.analyze_passive(PassiveSettings(role="seal_test"))
    assert seal.file.spike_count is None
    assert seal.get_sweep(9).seal_test is None
    assert [s.seal_test.epoch_id for s in seal.sweeps[:2]] == [4, 1]
    session.analyze_spikes()
    both = session.analyze_passive(stim)
    assert both.provenance.seal_test == seal.provenance.seal_test
    assert both.settings.detection.filter_method == "none"
    assert both.get_sweep(9).stim_passive.tau_s is not None
    assert len(both.to_tables().passive) == 3
    assert set(both.to_tables().issues.owner) == {"passive"}
    again = session.analyze_spikes()
    assert again.settings.stim_passive is again.provenance.stim_passive is None
    assert again.get_sweep(9).stim_passive is None
    assert again.get_sweep(1).seal_test == seal.get_sweep(1).seal_test
    store = NativeStore(tmp_path / "roundtrip")
    store.create(rec, waveform_backend="zarr")
    for run in (seal, both, again):
        store.append_run(run)
        assert store.read_run(run.run_id) == run


def test_stim_spikes_inside_and_outside() -> None:
    a, b = pulse("stim"), pulse("stim", sid=2)
    a.voltage.values[405] = b.voltage.values[40] = 40
    rec = recording(a, b)
    run = analyze(rec, AnalysisSettings(stim_passive=PassiveSettings(role="stim")))
    assert run.file.spike_count == 2
    assert run.get_sweep(1).stim_passive is None
    assert run.get_sweep(2).stim_passive is not None


def test_missing_baseline_and_ambiguous_role() -> None:
    a = pulse()
    base, step = a.epochs.epochs[:2]
    missing = replace(a, epochs=EpochTable(epochs=(step,)))
    result = analyze_passive(recording(missing), PassiveSettings(role="seal_test")).sweeps[0].seal_test
    assert result.baseline_mv is None and result.tau_s == pytest.approx(.02)
    assert result.issues[0].code == "missing_baseline"
    extra = step.model_copy(update={"start_s": .13, "stop_s": .14, "epoch_id": 8})
    multiple = recording(replace(a, epochs=EpochTable(epochs=(base, step, extra))))
    run = analyze_passive(multiple, PassiveSettings(role="seal_test"))
    assert run.sweeps[0].issues[0].code == "ambiguous_epoch"
    selected = analyze_passive(multiple, PassiveSettings(role="seal_test", pulse_start_s=.03), run=run)
    assert selected.sweeps[0].seal_test.epoch_id == 4 and not selected.sweeps[0].issues


def test_shared_filter_and_plot() -> None:
    trace = pulse().voltage
    controls = FilterSettings(filter_method="median")
    settings = PassiveSettings(role="seal_test", **controls.model_dump())
    for model in (settings, DetectionParameters(**controls.model_dump())):
        np.testing.assert_array_equal(filter_voltage(trace, model), filter_voltage(trace, controls))
    pytest.importorskip("plotly")
    from sanpy2.native_analysis.plotting.plotly import plot_passive

    rec = recording(pulse())
    fig = plot_passive(rec, analyze_passive(rec, settings), 1)
    series = {s.name: s for s in fig.data}
    assert "median" in series and "Raw" in series
    assert series["Tau fit"].x[0] == pytest.approx(.031)
    assert series["Tau fit"].x[-1] == pytest.approx(.1099)


def test_widget_reanalyzes(monkeypatch) -> None:
    pytest.importorskip("ipywidgets")
    pytest.importorskip("plotly")
    from sanpy2.gui.passive_viewer import passive_browser

    plots = []
    monkeypatch.setattr("IPython.display.display", plots.append)
    session = AnalysisSession(recording(pulse(), pulse("stim", sid=2)))
    session.analyze_spikes()
    widget = passive_browser(session)
    role, sweep, button, residual, zoom = widget.children[0].children
    assert zoom.disabled
    button.click()
    assert session.run.sweeps[0].seal_test is not None
    residual.value = True
    trace = next(t for t in plots[-1].data if t.name == "Residual")
    pulse_result = session.run.get_sweep(1).seal_test
    assert np.sqrt(np.mean(np.square(trace.y))) == pytest.approx(pulse_result.tau_fit_rmse_mv)
    snapshot = session.run
    assert not zoom.disabled
    zoom.value = True
    for axis in plots[-1].select_xaxes():
        assert axis.range == (pulse_result.tau_fit_start_s, pulse_result.tau_fit_stop_s)
    zoom.value = False
    assert plots[-1].layout.xaxis.range is None and session.run is snapshot
    widget.children[5].value = "tau_s"
    assert plots[-1].data[1].y[0] == pytest.approx(1000 * pulse_result.tau_s)
    role.value = "stim"
    assert zoom.disabled
    assert "No epoch" in widget.children[3].value
    sweep.value = 2
    controls = {w.description: w for w in widget.children[1].children}
    controls["tau_stop_ms"].value = 50
    button.click()
    assert session.run.settings.stim_passive.tau_stop_ms == 50
    assert session.run.settings.seal_test.tau_stop_ms == 80
    assert "tau_s" in widget.children[3].value
