"""Check that an unchanged recording is always written as the same NWB file."""

from pathlib import Path

import h5py
from pynwb import NWBHDF5IO
import pytest

from sanpy2 import _provenance
from sanpy2.collection_session import _signature
from sanpy2.exporters.nwb import write_nwb
from sanpy2.loaders.abf import AbfLoader
from sanpy2.loaders.nwb import NwbLoader
from sanpy2.native import NativeStore
from sanpy2.recording import SourceProvenance

ABF = Path(__file__).parent / "data/abf/19114001.abf"


def _object_ids(path: Path) -> list[str]:
    ids = []
    with h5py.File(path) as file:
        ids.append(file.attrs["object_id"])
        file.visititems(lambda _, item: ids.append(item.attrs["object_id"]) if "object_id" in item.attrs else None)
    return ids


@pytest.fixture
def source(write_test_nwb, tmp_path: Path) -> Path:
    path = tmp_path / "source.nwb"
    write_test_nwb(path, (0., 200.))
    return path


def test_rebuilt_stores_share_waveform_files(source: Path, tmp_path: Path) -> None:
    """Separate imports differ in recording ID and ingest time, never in the NWB file."""
    files, recordings = [], []
    for name in ("first", "second"):
        recording = NwbLoader().open(source)
        store = NativeStore(tmp_path / name)
        store.create(recording)
        assert len(store.read_recording().sweeps) == len(recording.sweeps)
        files.append((store.path / "recording.nwb").read_bytes())
        recordings.append(recording)
    assert recordings[0].recording_id != recordings[1].recording_id
    assert files[0] == files[1]


def test_identifier_follows_contents(source: Path, tmp_path: Path) -> None:
    """Any edit gives a new identifier and undoing it restores the original file."""
    recording = NwbLoader().open(source)
    edits = {
        "original": recording,
        "metadata": recording.update_metadata(animal_id="other"),
        "acquisition": recording.update_acquisition(lab="other"),
        "restored": recording.update_acquisition(lab="other").update_acquisition(lab=recording.acquisition.lab),
    }
    identifiers = {}
    for name, edited in edits.items():
        path = tmp_path / f"{name}.nwb"
        write_nwb(edited, path)
        with NWBHDF5IO(path, "r") as io:
            identifiers[name] = io.read().identifier
        ids = _object_ids(path)
        assert len(ids) > 5 and len(set(ids)) == len(ids)
    assert len({identifiers[name] for name in ("original", "metadata", "acquisition")}) == 3
    assert (tmp_path / "original.nwb").read_bytes() == (tmp_path / "restored.nwb").read_bytes()


def test_creation_date_comes_from_the_source(source: Path, tmp_path: Path) -> None:
    """Keep the NWB history. An ABF file has none, so use its session start."""
    recording = NwbLoader().open(source)
    write_nwb(recording, tmp_path / "copy.nwb")
    with NWBHDF5IO(tmp_path / "copy.nwb", "r") as io:
        assert tuple(io.read().file_create_date) == recording.source.nwb_creation_dates
    recording = AbfLoader().open(ABF)
    for name in ("abf1.nwb", "abf2.nwb"):
        with pytest.warns(UserWarning, match="timezone"):
            write_nwb(recording, tmp_path / name)
    with NWBHDF5IO(tmp_path / "abf1.nwb", "r") as io:
        nwb = io.read()
        assert list(nwb.file_create_date) == [nwb.session_start_time]
    assert (tmp_path / "abf1.nwb").read_bytes() == (tmp_path / "abf2.nwb").read_bytes()


def test_commit_is_recorded_in_source(source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A new SanPy2 commit changes neither the NWB file nor the recording's signature."""
    files, signatures = [], []
    for commit in ("a" * 40, "b" * 40):
        monkeypatch.setattr("sanpy2.loaders.nwb.git_commit", lambda value=commit: value)
        recording = NwbLoader().open(source)
        store = NativeStore(tmp_path / commit)
        store.create(recording)
        assert store.read_recording_metadata().source.sanpy2_git_commit == commit
        files.append((store.path / "recording.nwb").read_bytes())
        signatures.append(_signature(recording))
    assert files[0] == files[1]
    assert signatures[0] == signatures[1]
    assert AbfLoader().open(ABF).source.sanpy2_git_commit == _provenance.git_commit()


def test_older_source_has_no_commit() -> None:
    """Never credit the running checkout with reading an older store."""
    source = SourceProvenance.model_validate({"locator": "a.abf", "format": "abf", "loader_version": "1"})
    assert source.sanpy2_git_commit is None
