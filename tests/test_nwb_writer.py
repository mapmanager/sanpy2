"""Exercise standalone current-clamp export and acquisition metadata round trips."""

from datetime import UTC, datetime, timedelta, timezone
import json
from pathlib import Path
import struct

import numpy as np
from pyabf.abfWriter import writeABF1
from pynwb import NWBHDF5IO, validate
import pytest
import zarr

from sanpy2.exporters.nwb import write_nwb
from sanpy2.loaders.abf import AbfLoader
from sanpy2.loaders.nwb import NwbLoader
from sanpy2.native import NativeStore
from sanpy2.recording import Recording, SourceProvenance, Sweep, SweepAcquisition, Trace


def test_file_metadata_schema(tmp_path: Path) -> None:
    """Keep shared acquisition fields and NWB details distinct in both schema paths."""
    path = tmp_path / "sample.abf"
    writeABF1(np.zeros((2, 1600)), str(path), 10_000, units="mV")
    recording = AbfLoader().open(path)
    store = NativeStore(tmp_path / "sample.zarr")
    store.create(recording, waveform_backend="zarr")
    schemas = store.path / "sanpy2/schemas/recording"
    for key, model, title, categories in (
        ("acquisition", recording.acquisition, "Acquisition metadata", {
            "session_start_time": "Timing", "protocol": "Acquisition", "electrode_name": "Acquisition",
            "timestamps_reference_time": "NWB Timing", "lab": "NWB Session", "device_name": "NWB Device",
            "electrode_location": "NWB Electrode", "weight": "NWB Subject",
        }),
        ("source", recording.source, "Source provenance", {
            "format": "Source", "ingested_at": "Ingestion", "dandi": "DANDI",
            "nwb_creation_dates": "NWB Provenance",
        }),
    ):
        schema = json.loads((schemas / f"{key}.json").read_text())
        assert schema == model.model_json_schema()
        assert schema["title"] == title
        for field, category in categories.items():
            assert schema["properties"][field]["gui_category"] == category


def test_standalone_round_trip(tmp_path: Path) -> None:
    """Use independent clocks, nonconsecutive IDs and a missing command."""
    start = datetime(2023, 8, 1, 15, 35, 40, tzinfo=timezone(timedelta(hours=-4)))
    reference = start - timedelta(seconds=1)
    voltage = Trace([0, .001, .003], [-65, -62, 20])
    command = Trace([-.001, .002], [-20, 200])
    recording = Recording(
        SourceProvenance(locator="/unavailable", format="synthetic", loader_version="test"),
        (Sweep(7, voltage, command, acquisition=SweepAcquisition(origin_s=1, gain=2, response_rate_hz=1000,
                                                    command_stimulus_description="independent")),
         Sweep(21, Trace([0, .01], [-71, -70]), acquisition=SweepAcquisition(origin_s=4, izero=True))),
    ).update_acquisition(
        session_start_time=start, timestamps_reference_time=reference, session_description="paired",
        lab="L", keywords=("clamp",), device_name="amplifier",
        device_model_name="A", device_manufacturer="Maker", device_serial_number="001",
        electrode_name="pipette", electrode_location="CA1", experimenter=("Researcher",),
    ).update_metadata(animal_id="007", species="Mus musculus", age="P4W", cell_id="03", sex="M")
    path = tmp_path / "first.nwb"
    write_nwb(recording, path)
    assert not validate(path=path)
    with NWBHDF5IO(path, "r") as io:
        nwb = io.read()
        assert not nwb.processing and not nwb.analysis
        assert nwb.session_start_time == start and nwb.timestamps_reference_time == reference
        assert nwb.subject.subject_id == "007" and nwb.subject.species == "Mus musculus"
        assert list(nwb.intracellular_recordings.id[:]) == [7, 21]
        response, quiet = sorted(nwb.acquisition.values(), key=lambda item: item.sweep_number)
        cmd, = nwb.stimulus.values()
        assert response.electrode.cell_id == "03"
        assert response.unit == "volts" and cmd.unit == "amperes"
        assert quiet.sweep_number == 21 and quiet.neurodata_type == "IZeroClampSeries"
        assert response.timestamps is not None and cmd.stimulus_description == "independent"
        assert not nwb.scratch
        np.testing.assert_allclose(response.data[:] * response.conversion, [-.065, -.062, .02])
        np.testing.assert_allclose(cmd.data[:] * cmd.conversion, [-20e-12, 200e-12], atol=0)
        np.testing.assert_allclose(cmd.timestamps[:], [.999, 1.002])
        original_id = nwb.identifier
    with pytest.raises(FileExistsError):
        write_nwb(recording, path)
    loaded = NwbLoader().open(path)
    assert loaded.metadata.cell_id is None
    assert loaded.metadata.species == "Mus musculus"
    assert loaded.sweeps[1].current is None
    assert loaded.sweeps[0].acquisition.gain == 2
    assert loaded.acquisition.keywords == ("clamp",)
    assert loaded.acquisition.electrode_location == "CA1"
    assert loaded.acquisition.session_start_time.isoformat() == start.isoformat()
    store = NativeStore(tmp_path / "recording.zarr")
    store.create(loaded)
    groups = zarr.open_group(store.path, mode="r+")["sanpy2/recording/sweeps"]
    links = groups["7"].attrs["nwb_waveforms"]
    assert links["response"]["sample_count"] == 3
    assert links["command"]["sample_count"] == 2
    assert groups["21"].attrs["nwb_waveforms"]["command"] is None
    assert groups["7"].attrs["nwb_source"]["file_identifier"] == original_id
    path.unlink()
    store.update_metadata(animal_id="008", sex="F")
    edited = store.read_recording().update_acquisition(lab="Corrected")
    target = tmp_path / "edited.nwb"
    write_nwb(edited, target)
    with NWBHDF5IO(target, "r") as io:
        nwb = io.read()
        assert next(iter(nwb.acquisition.values())).electrode.cell_id is None
        assert nwb.identifier != original_id
        assert nwb.lab == "Corrected"
        assert nwb.subject.subject_id == "008" and nwb.subject.sex == "F"
    links["response"]["name"] = "wrong"
    groups["7"].attrs["nwb_waveforms"] = links
    with pytest.raises(ValueError, match="reference mismatch"):
        store.read_recording()
    del groups["7"].attrs["nwb_waveforms"]
    with pytest.raises(ValueError, match="Regenerate"):
        store.read_recording()
    restored = NwbLoader().open(target)
    assert restored.acquisition.model_copy(update={"notes": edited.acquisition.notes}) == edited.acquisition
    assert original_id in restored.acquisition.notes
    assert "Source file_create_date" in restored.acquisition.notes
    for before, after in zip(recording.sweeps, restored.sweeps, strict=True):
        assert before.sweep_id == after.sweep_id
        for x, y in ((before.voltage, after.voltage), (before.current, after.current)):
            if x is None:
                assert y is None
            else:
                np.testing.assert_allclose(x.time_s, y.time_s, atol=1e-14)
                np.testing.assert_allclose(x.values, y.values)


def test_abf_header_and_export(tmp_path: Path) -> None:
    """Filesystem timestamps cannot establish an experiment's clock."""
    source = tmp_path / "19991231.abf"
    writeABF1(np.zeros((2, 1600)), str(source), 10_000, units="mV")
    reader = AbfLoader()
    assert reader.open(source).acquisition.session_start_time is None
    with pytest.raises(ValueError, match="session_start_time"):
        write_nwb(reader.open(source), tmp_path / "missing.nwb")
    with source.open("r+b") as stream:
        stream.seek(20)
        stream.write(struct.pack("<ii", 20230801, 3600))
    recording = reader.open(source)
    source.unlink()
    start = recording.acquisition.session_start_time
    assert start == datetime(2023, 8, 1, 1)
    assert recording.source.acquired_at == start
    assert recording.sweeps[1].acquisition.origin_s == pytest.approx(.16)
    path = tmp_path / "from_abf.nwb"
    with pytest.warns(UserWarning, match="timezone"):
        write_nwb(recording, path)
    reread = NwbLoader().open(path)
    assert reread.acquisition.session_start_time.replace(tzinfo=None) == start
    assert reread.acquisition.session_start_time.utcoffset() is not None
    assert reread.sweeps[1].acquisition.origin_s == pytest.approx(.16)
    np.testing.assert_array_equal(reread.sweeps[1].voltage.values, recording.sweeps[1].voltage.values)


def test_missing_sweep_clock_and_failed_validation(tmp_path: Path, monkeypatch) -> None:
    """Never publish a file with invented timing or a validation error."""
    source = SourceProvenance(locator="test", format="test", loader_version="test")
    trace = Trace([0, 1], [0, 1])
    recording = Recording(source, (Sweep(1, trace),)).update_acquisition(
        session_start_time=datetime(2024, 1, 1, tzinfo=UTC))
    path = tmp_path / "bad.nwb"
    with pytest.raises(ValueError, match="origin_s"):
        write_nwb(recording, path)
    sweep = Sweep(1, trace, acquisition=SweepAcquisition(origin_s=0))
    monkeypatch.setattr("sanpy2.exporters.nwb.validate", lambda **kwargs: ["invalid"])
    with pytest.raises(ValueError, match="validation failed"):
        write_nwb(Recording(source, (sweep,), acquisition=recording.acquisition), path)
    assert not path.exists()


def test_writer_is_independent(tmp_path: Path) -> None:
    """Export in a process where importing analysis or NDX would fail."""
    import subprocess
    import sys

    subprocess.run([sys.executable, "-c", """
import sys
sys.modules["ndx_spike_analysis"] = None
sys.modules["sanpy2.analysis"] = None
sys.modules["ipfx"] = None
from datetime import UTC, datetime
from sanpy2.exporters.nwb import write_nwb
from sanpy2.recording import Recording, SourceProvenance, Sweep, SweepAcquisition, Trace
source = SourceProvenance(locator="missing", format="test", loader_version="test")
sweep = Sweep(0, Trace([0, 1], [-60, -61]), acquisition=SweepAcquisition(origin_s=0))
recording = Recording(source, (sweep,)).update_acquisition(session_start_time=datetime(2023, 1, 1, tzinfo=UTC))
write_nwb(recording, "independent.nwb")
"""], cwd=tmp_path, check=True)
    assert not validate(path=tmp_path / "independent.nwb")


@pytest.mark.parametrize("name,year", [
    ("20191009_0005", 2006), ("2021_07_20_0010", 2021), ("19114000", 2019), ("19114001", 2019),
])
def test_real_abf(tmp_path: Path, name: str, year: int) -> None:
    """A misleading filename must never override acquisition header time."""
    import shutil

    path = tmp_path / "19991231_0001.abf"
    shutil.copyfile(Path(__file__).parent / "data" / "abf" / f"{name}.abf", path)
    recording = AbfLoader().open(path)
    start = recording.acquisition.session_start_time
    assert start.year == year and start.tzinfo is None
    store = NativeStore(tmp_path / "native.zarr")
    store.create(recording)
    dest = tmp_path / "export.nwb"
    with pytest.warns(UserWarning, match="timezone"):
        write_nwb(store.read_recording(), dest)
    embedded = NativeStore(tmp_path / "embedded.zarr")
    with pytest.warns(UserWarning, match="timezone"):
        embedded.create(recording, waveform_backend="nwb")
    reopened = embedded.read_recording()
    assert [s.epochs for s in reopened.sweeps] == [s.epochs for s in recording.sweeps]
    loaded = NwbLoader().open(dest)
    assert loaded.acquisition.session_start_time.replace(tzinfo=None) == start
    for x, y in zip(recording.sweeps, loaded.sweeps, strict=True):
        assert x.sweep_id == y.sweep_id
        assert y.acquisition.response_rate_hz == x.acquisition.response_rate_hz
        for before, after in ((x.voltage, y.voltage), (x.current, y.current)):
            if before is None:
                assert after is None
            else:
                np.testing.assert_allclose(before.time_s, after.time_s, atol=1e-12, rtol=0)
                np.testing.assert_allclose(before.values, after.values, atol=1e-12, rtol=1e-12)
