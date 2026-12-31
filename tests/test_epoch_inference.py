"""Verify aligned DC role classification and multi-pulse selection."""

from dataclasses import replace

import pytest

from sanpy2.analysis.epoch_inference import infer_epoch_roles
from sanpy2.epochs import Epoch, EpochRole, EpochTable, WaveformType
from sanpy2.recording import Trace


def test_aligned_stim_window_is_carried_onto_zero_current_sweep(pulse_recording) -> None:
    """Infer the variable family across negative, zero, and positive sweeps."""
    recording = infer_epoch_roles(pulse_recording(
        [(200, 400, -60), (600, 700, -20)],
        [(600, 700, -20)],
        [(200, 400, 100), (600, 700, -20)],
    ))
    table = recording.epoch_table()
    stim = table[table.role == "stim"]
    seal = table[table.role == "seal_test"]
    assert recording.epoch_table(role="stim").equals(stim.reset_index(drop=True))
    selected = recording.epoch_table(role=["stim", "seal_test"])
    assert selected.epoch_id.tolist() == [1, 3, 4, 1, 1, 3]
    assert recording.epoch_table(role=[]).empty
    with pytest.raises(ValueError):
        recording.epoch_table(role="typo")
    assert stim.delta_current_pa.tolist() == [-60, 0, 100]
    assert seal.sweep_id.tolist() == [0, 1, 2]
    assert seal.delta_current_pa.tolist() == [-20] * 3
    assert seal.epoch_id.tolist() == [3, 1, 3]
    assert table.loc[table.role == "baseline", "delta_current_pa"].isna().all()
    for sweep in recording.sweeps:
        stimulus = sweep.epochs.epoch_at(.025)
        assert stimulus.role is EpochRole.STIM
        assert stimulus.waveform_type is WaveformType.STEP
        assert (stimulus.start_s, stimulus.stop_s) == (.02, .04)
        assert sweep.epochs.epoch_at(.065).role is EpochRole.SEAL_TEST
    assert recording.sweeps[1].epochs.epoch_at(.025).command_level_pa == 0


def test_shifted_step_remains_unclassified(pulse_recording) -> None:
    """Do not attach a shared role where sweeps disagree about pulse timing."""
    recording = infer_epoch_roles(pulse_recording([(200, 400, -20)], [(201, 401, -20)]))
    assert all(s.epochs.epoch_at(.025).role is EpochRole.UNKNOWN for s in recording.sweeps)


def test_split_preserves_imported_abf_metadata(pulse_recording) -> None:
    """Split the flat sweep while retaining the original source epoch bounds."""
    recording = pulse_recording([], [(200, 400, 100)])
    flat, stimulated = recording.sweeps
    source = Epoch(
        epoch_id=0, start_s=0, stop_s=flat.voltage.stop_s, waveform_type=WaveformType.CONSTANT,
        source_start_sample=0, source_stop_sample=1000, source_waveform_type="Step",
        command_level_pa=0,
    )
    imported = replace(flat, epochs=EpochTable(epochs=(source,)))
    recording = replace(recording, sweeps=(imported, stimulated))
    inferred = infer_epoch_roles(recording).sweeps[0]
    assert len(inferred.epochs.epochs) == 3
    assert inferred.epochs.epoch_at(.025).role is EpochRole.STIM
    for epoch in inferred.epochs.epochs:
        assert (epoch.source_start_sample, epoch.source_stop_sample) == (0, 1000)
        assert epoch.source_waveform_type == "Step"
    assert imported.epochs.epochs == (source,)


def test_incomplete_sweep_does_not_vote_on_protocol(pulse_recording) -> None:
    """Retain a truncated response between intact sweeps without losing the zero step."""
    from sanpy2.recording import NwbSweepSource

    seal = (600, 700, -20)
    rec = pulse_recording([(200, 400, -60), seal], [], [seal], [(200, 400, 80), seal])
    a, partial, zero, b = rec.sweeps
    source = NwbSweepSource(file_identifier="file", electrode_id="e", response_name="v",
                            response_object_id="id", response_start_sample=0,
                            response_sample_count=1000, session_origin_s=0)
    voltage = Trace(partial.voltage.time_s[:100], partial.voltage.values[:100])
    partial = replace(partial, voltage=voltage, nwb_source=source, epochs=EpochTable())
    result = infer_epoch_roles(replace(rec, sweeps=(a, partial, zero, b)))
    assert result.sweeps[1] is partial
    assert result.epoch_table(role="stim").delta_current_pa.tolist() == [-60, 0, 80]
    assert result.epoch_table(role="seal_test").sweep_id.tolist() == [0, 2, 3]
    assert infer_epoch_roles(replace(rec, sweeps=(partial,))).sweeps == (partial,)


@pytest.mark.parametrize("multiple", [False, True])
def test_seal_test_without_stimulus(pulse_recording, multiple: bool) -> None:
    """Infer fixed negative families and select an ambiguous pulse by time."""
    from sanpy2.native_analysis.analyzer import analyze_passive
    from sanpy2.native_analysis.settings import PassiveSettings

    pulses = [(200, 400, -20)]
    if multiple:
        pulses.append((600, 700, -30))
    recording = infer_epoch_roles(pulse_recording(pulses, pulses))
    for sweep in recording.sweeps:
        for start, _, _ in pulses:
            assert sweep.epochs.epoch_at(start / 10_000).role is EpochRole.SEAL_TEST
    run = analyze_passive(recording, PassiveSettings(role="seal_test"))
    if multiple:
        assert run.sweeps[0].seal_test is None
        run = analyze_passive(recording, PassiveSettings(role="seal_test", pulse_start_s=.06))
    result = run.sweeps[0].seal_test
    assert result.epoch_id == recording.sweeps[0].epochs.epoch_at(.065 if multiple else .025).epoch_id
    assert result.input_resistance_mohm == pytest.approx(100)


def test_variable_amplitude_cannot_be_assigned_as_seal_test(pulse_recording) -> None:
    """Require the same pulse amplitude across sweeps for manual assignment."""
    from sanpy2.analysis.protocol import assign_epoch_role

    recording = infer_epoch_roles(pulse_recording([(200, 400, -20)], [(200, 400, -25)]))
    with pytest.raises(ValueError, match="fixed across sweeps"):
        assign_epoch_role(recording, EpochRole.SEAL_TEST, start_s=.02, stop_s=.04)


def test_independent_seal_test(pulse_recording) -> None:
    """Seal-only requests fix the role and preserve unrelated analysis on rerun."""
    from sanpy2.native_analysis.analyzer import AnalysisSession
    from sanpy2.native_analysis.settings import SealTestSettings

    schema = SealTestSettings.model_json_schema()["properties"]
    assert schema["role"]["const"] == "seal_test"
    assert not schema["role"]["gui_visible_by_default"]
    with pytest.raises(ValueError):
        SealTestSettings.model_validate_json('{"role":"stim"}')
    with pytest.raises(ValueError):
        SealTestSettings(tau_start_ms=3, tau_stop_ms=2)
    pulses = [(200, 400, -20)]
    session = AnalysisSession(infer_epoch_roles(pulse_recording(pulses, pulses)))
    first = session.analyze_passive(SealTestSettings())
    assert all(s.seal_test is not None for s in first.sweeps)
    assert first.settings.detection is None and first.settings.stim_passive is None
    firing = session.analyze_firing()
    assert firing.provenance.seal_test == first.provenance.seal_test
    updated = session.analyze_passive(SealTestSettings(baseline_window_ms=10))
    assert updated.settings.seal_test.baseline_window_ms == 10
    assert updated.fi == firing.fi
    for before, after in zip(firing.sweeps, updated.sweeps, strict=True):
        assert before.spikes == after.spikes
        assert before.qc == after.qc
        assert before.stim_passive == after.stim_passive
