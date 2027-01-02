"""Exercise native workflow behavior."""

import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest
from pyabf.abfWriter import writeABF1

from sanpy2.analysis.pooling import POOL_MODELS
from sanpy2.native_analysis.run import RecordedSpike
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.collection import LoaderRegistry
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.analyzer import analyze_spikes
from sanpy2.epochs import Epoch, EpochTable, WaveformType
from sanpy2.native import NativeStore
from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace


def _spiking_sweep(sweep_id: int, rate: int = 10_000) -> Sweep:
    time = np.arange(rate // 10) / rate
    voltage = np.interp(time, [0, .030, .031, .032, .035, .037, .1],
                        [-70, -70, -45, 30, -78, -70, -70])
    epochs = EpochTable(epochs=(
        Epoch(epoch_id=2, start_s=.02, stop_s=.032, waveform_type=WaveformType.CONSTANT, role="baseline",
              command_level_pa=-100),
        Epoch(epoch_id=3, start_s=.032, stop_s=.060, waveform_type=WaveformType.STEP, role="stim",
              command_level_pa=0),
    ))
    current = Trace(time, np.where((time >= .032) & (time < .060), 0, -100))
    return Sweep(sweep_id, Trace(time, voltage), current, epochs)


def _recording(*sweeps: Sweep) -> Recording:
    return Recording(SourceProvenance(locator="/test.abf", format="abf", loader_version="test"), sweeps)


def test_native_round_trip_multiple_runs(tmp_path: Path) -> None:
    """Preserve unequal traces, nullable fields and metadata across two runs."""
    sweep = _spiking_sweep(0)
    t = np.arange(300) / 12_000
    recording = _recording(sweep, Sweep(1, Trace(t, np.full(t.shape, -70))))
    store = NativeStore(tmp_path / "example.zarr")
    store.create(recording, waveform_backend="zarr")
    for params in (DetectionParameters(), DetectionParameters(min_peak_mv=100)):
        run = analyze_spikes(recording, params)
        store.append_run(run)
        assert store.read_run(run.run_id) == run
    assert len(store.run_ids()) == 2
    restored = store.read_recording()
    assert restored.source == recording.source
    assert restored.sweeps[0].epochs == sweep.epochs
    np.testing.assert_array_equal(restored.sweeps[0].voltage.values, sweep.voltage.values)
    assert restored.sweeps[1].current is None
    assert restored.sweeps[1].voltage.values.shape == (300,)
    empty_spikes = store.path / "sanpy2/analysis" / "runs" / store.run_ids()[1] / "tables" / "spikes.csv"
    assert len(empty_spikes.read_text().splitlines()) == 1
    saved = json.loads((store.path / "sanpy2/schemas/v15/native/spikes.json").read_text())
    source = RecordedSpike.model_json_schema()["properties"]
    assert source["epoch_id"]["minimum"] == 0
    for schema in (saved, POOL_MODELS["spikes"].model_json_schema()):
        assert schema["$defs"]["EpochRole"]["enum"] == ["unknown", "baseline", "stim", "seal_test"]
        for name in ("epoch_id", "epoch_role"):
            assert name in schema["required"]
            field = schema["properties"][name]
            assert field == source[name]
            assert "threshold_s" in field["description"]
            assert field["gui_category"] == "Identity"
            assert field["gui_axis_label"] and field["gui_visible_by_default"]
            assert field["units"] is None
    with pytest.raises(FileExistsError):
        store.append_run(run)


def test_abf_script_save_and_append(tmp_path: Path) -> None:
    """Open an actual ABF through the registry, save, and append a second run."""
    path = tmp_path / "sample.abf"
    writeABF1(np.zeros((2, 1600)), str(path), 10_000, units="mV")
    assert len(LoaderRegistry().open(path).sweeps) == 2
    target = tmp_path / "sample.zarr"
    script = Path(__file__).resolve().parents[1] / "scripts/analyze/analyze_recording.py"
    for args in ([str(path), "--save", str(target), "--waveform-backend", "zarr"], [str(target), "--append"]):
        process = subprocess.run([sys.executable, str(script), *args], check=True,
                                 capture_output=True, text=True)
        assert json.loads(process.stdout)["detection_success_count"] == 2
    assert len(NativeStore(target).run_ids()) == 2


def test_scripts_can_run_without_arguments(write_test_nwb, tmp_path: Path, monkeypatch) -> None:
    """Run both examples against the fixture selected by their editable defaults."""
    monkeypatch.setenv("HOME", str(tmp_path))
    asset = Path("sub-CG562/sub-CG562_ses-Recordings-from-animal-CG562-on-01-Aug-2023_obj-1gadmzr_icephys.nwb")
    target = tmp_path / "data/nwb/dandiset_downloads/001261" / asset
    target.parent.mkdir(parents=True)
    write_test_nwb(target)
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    analyzed = subprocess.run([sys.executable, str(scripts / "analyze/analyze_recording.py")],
                              check=True, capture_output=True, text=True)
    listed = subprocess.run([sys.executable, str(scripts / "dandi/inspect_dandiset.py")],
                            check=True, capture_output=True, text=True)
    assert json.loads(analyzed.stdout)["detection_success_count"] == 2
    assert listed.stdout.strip() == asset.as_posix()


def test_native_rejects_unsupported_format_versions(tmp_path: Path) -> None:
    """Reject unsupported format markers before reading run tables."""
    import zarr

    recording = _recording(_spiking_sweep(1))
    run = analyze(recording)
    store = NativeStore(tmp_path / "native.zarr")
    store.create(recording, waveform_backend="zarr")
    store.append_run(run)
    root = zarr.open_group(str(store.path), mode="r+", use_consolidated=False)
    root["sanpy2/analysis"]["runs"][run.run_id].attrs["results_schema_version"] = 10
    assert store.read_recording().sweeps
    with pytest.raises(ValueError, match="Unsupported results schema"):
        store.read_run(run.run_id)
    with pytest.raises(ValueError, match="Unsupported results schema"):
        store.read_metadata(run_id=run.run_id)
    with pytest.raises(ValueError, match="Regenerate"):
        store.append_run(analyze(recording))
    assert tuple(store.run_ids()) == (run.run_id,)
    root.attrs["layout_version"] = -1
    with pytest.raises(ValueError, match="Unsupported SanPy2 native layout"):
        store.read_recording()


def test_native_metadata_reports_only_selected_run(tmp_path: Path, monkeypatch) -> None:
    """Read a zero-spike run summary without reading any waveform arrays."""
    import zarr

    recording = _recording(_spiking_sweep(1))
    run = analyze_spikes(recording, DetectionParameters(min_peak_mv=100))
    store = NativeStore(tmp_path / "sample.zarr")
    store.create(recording, waveform_backend="zarr")
    store.append_run(run)

    def reject_samples(*args, **kwargs):
        pytest.fail("Metadata read accessed waveform samples")

    monkeypatch.setattr(zarr.Array, "__getitem__", reject_samples)
    assert store.read_metadata().spike_count is None
    assert store.read_metadata(run_id=run.run_id) == recording.to_row(run=run)
    assert store.read_metadata(run_id=run.run_id).spike_count == 0


def test_round_trip_example_with_abf(tmp_path: Path) -> None:
    """Run the documented native round trip against a generated ABF."""
    source = tmp_path / "example.abf"
    writeABF1(np.zeros((2, 1600)), str(source), 10_000, units="mV")
    store = tmp_path / "example.zarr"
    script = Path(__file__).resolve().parents[1] / "scripts/analyze/check_round_trip.py"
    process = subprocess.run(
        [sys.executable, str(script), str(source), str(store), "--waveform-backend", "zarr"], check=True, capture_output=True, text=True,
    )
    assert "Verified Zarr: 2 sweeps, 0 spikes, two runs" in process.stdout
    assert len(NativeStore(store).run_ids()) == 2


def test_waveform_roundoff_is_backend_specific() -> None:
    """Allow NWB conversion roundoff while detecting changes to stored signals."""
    from dataclasses import replace
    from runpy import run_path

    script = Path(__file__).resolve().parents[1] / "scripts/analyze/check_round_trip.py"
    compare = run_path(str(script))["compare_recordings"]
    sweep = _spiking_sweep(7)
    recording = _recording(sweep)
    for delta, backend in [(1e-14, "zarr"), (1e-4, "nwb")]:
        trace = Trace(sweep.voltage.time_s, sweep.voltage.values + delta)
        changed = replace(recording, sweeps=(replace(sweep, voltage=trace),))
        if backend == "zarr":
            compare(recording, changed, "nwb")
        with pytest.raises(AssertionError):
            compare(recording, changed, backend)
