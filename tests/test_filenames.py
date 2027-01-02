"""Choose a recording by the name of its original file."""

from pathlib import Path

import numpy as np
import pytest
from pyabf.abfWriter import writeABF1

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.collection import LoaderRegistry, RecordingCollection, SavedCollection
from sanpy2.loading import load_recording


def _write(path: Path) -> None:
    """Write a small quiet recording."""
    path.parent.mkdir(exist_ok=True)
    writeABF1(np.zeros((2, 1600)), str(path), 10_000, units="mV")


class PairLoader:
    """Return two recordings per file, as an NWB file with two electrodes does."""

    def open(self, path: Path):
        """Load the first recording."""
        return load_recording(path)

    def open_recordings(self, path: Path):
        """Load both recordings."""
        return self.open(path), self.open(path)


def test_same_name_in_two_folders(tmp_path: Path) -> None:
    """Ask for the folder only when a filename is ambiguous."""
    source = tmp_path / "source"
    source.mkdir()
    for name in ("day1/cell1.abf", "day2/cell1.abf", "day2/cell2.abf"):
        _write(source / name)
    collection = RecordingCollection.from_folder(source, max_depth=1)
    names = ["day1/cell1.abf", "day2/cell1.abf", "cell2.abf"]
    assert collection.filenames == names
    with pytest.raises(ValueError, match="Include the folder"):
        collection.update_metadata("cell1.abf", condition="drug")
    with pytest.raises(KeyError):
        collection.update_metadata("ell1.abf", condition="drug")
    collection.update_metadata("day2/cell1.abf", condition="drug")
    collection.update_metadata(source / "day2/cell2.abf", condition="wash")
    saved = collection.save(tmp_path / "saved", waveform_backend="zarr")
    assert saved.get_collection_df().condition.fillna("").tolist() == ["", "drug", "wash"]

    # A collection opened from disk still knows the folders.
    saved = SavedCollection.open(tmp_path / "saved")
    assert saved.filenames == names
    assert [saved.read_recording(name).metadata.condition for name in names] == [None, "drug", "wash"]
    with pytest.raises(ValueError, match="Include the folder"):
        saved.read_recording("cell1.abf")
    assert saved.read_recording("day2/cell1.abf").metadata.condition == "drug"
    saved.update_metadata("day1/cell1.abf", condition="control")
    assert saved.get_collection_df().condition.tolist() == ["control", "drug", "wash"]
    assert saved.read_run("cell2.abf") is None
    saved.clear_analysis("cell2.abf")


def test_adding_a_file_keeps_the_choice(tmp_path: Path) -> None:
    """A filename means the same recording after the folder changes."""
    source = tmp_path / "source"
    source.mkdir()
    _write(source / "b.abf")
    for added in (None, "a.abf"):
        if added:
            _write(source / added)
        collection = RecordingCollection.from_folder(source)
        collection.update_metadata("b.abf", condition="drug")
        df = collection.get_collection_df().set_index("filename")
        assert df.index[df.condition == "drug"].tolist() == ["b.abf"]


def test_several_recordings_in_one_file(tmp_path: Path) -> None:
    """Require recording_index only when a file has several recordings."""
    for name in ("pair", "other"):
        _write(tmp_path / f"{name}.abf")
    collection = RecordingCollection.from_paths(
        [tmp_path / "pair.abf", tmp_path / "other.abf"], registry=LoaderRegistry({".abf": PairLoader()}))
    with pytest.raises(ValueError, match="recording_index"):
        collection.update_metadata("pair.abf", condition="drug")
    with pytest.raises(ValueError, match="out of range"):
        collection.clear_metadata("pair.abf", recording_index=2)
    collection.update_metadata("pair.abf", recording_index=1, condition="drug")
    saved = collection.save(tmp_path / "saved", waveform_backend="zarr")
    assert collection.filenames == saved.filenames == ["pair.abf", "other.abf"]
    with pytest.raises(ValueError, match="recording_index"):
        saved.store("pair.abf")
    with pytest.raises(ValueError, match="Choose from"):
        saved.store("pair.abf", recording_index=2)
    assert saved.read_recording("pair.abf", recording_index=0).metadata.condition is None
    assert saved.read_recording("pair.abf", recording_index=1).metadata.condition == "drug"


def test_recording_id_still_works(tmp_path: Path) -> None:
    """Saved collections accept the ID from their table as well as a filename."""
    source = tmp_path / "source"
    source.mkdir()
    _write(source / "a.abf")
    saved = RecordingCollection.from_folder(source).save(tmp_path / "saved", waveform_backend="zarr")
    key = saved.to_table().rows[0].recording_id
    assert saved.read_recording(key).recording_id == saved.read_recording("a.abf").recording_id == key
    with pytest.raises(KeyError):
        saved.read_recording("R000001")


def test_filenames_never_open_a_file(tmp_path: Path, monkeypatch) -> None:
    """List names quickly, including a file above a folder with the same name."""
    source = tmp_path / "source"
    source.mkdir()
    for name in ("cell1.abf", "day1/cell1.abf", "day1/cell2.abf"):
        _write(source / name)
    collection = RecordingCollection.from_folder(source, max_depth=1)
    with monkeypatch.context() as patch:
        patch.setattr(RecordingCollection, "open_groups", lambda *args: pytest.fail("Unexpected file read"))
        names = collection.filenames
    assert names == ["source/cell1.abf", "day1/cell1.abf", "cell2.abf"]
    for name in names:
        collection.update_metadata(name, condition=name)
        assert collection.read_recording(name).metadata.condition == name
    assert collection.get_collection_df().condition.tolist() == names


def test_results_in_memory(tmp_path: Path) -> None:
    """Choose a recording in unsaved results by the same names as in the collection."""
    source = tmp_path / "source"
    source.mkdir()
    for name in ("day1/cell1.abf", "day2/cell1.abf"):
        _write(source / name)
    collection = RecordingCollection.from_folder(source, max_depth=1)
    results = CollectionAnalyzer().collect(collection)
    assert results.filenames == collection.filenames == ["day1/cell1.abf", "day2/cell1.abf"]
    with pytest.raises(ValueError, match="Include the folder"):
        results.update_metadata("cell1.abf", condition="drug")
    with pytest.raises(KeyError):
        results.get_pooled_tables("R000001")
    with pytest.raises(ValueError, match="needs a filename"):
        results.get_pooled_tables(recording_index=0)
    results.update_metadata("day2/cell1.abf", condition="drug")
    assert results.get_pooled_tables("day2/cell1.abf").file.condition.tolist() == ["drug"]
    assert results.get_collection_df().condition.isna().tolist() == [True, False]


def test_one_of_several_results(tmp_path: Path) -> None:
    """Results and collections ask for recording_index in the same cases."""
    _write(tmp_path / "pair.abf")
    collection = RecordingCollection.from_paths([tmp_path / "pair.abf"], registry=LoaderRegistry({".abf": PairLoader()}))
    with pytest.raises(ValueError, match="recording_index"):
        collection.read_recording("pair.abf")
    results = CollectionAnalyzer().collect(collection)
    with pytest.raises(ValueError, match="recording_index"):
        results.update_metadata("pair.abf", condition="drug")
    results.update_metadata("pair.abf", recording_index=1, condition="drug")
    assert results.get_collection_df().condition.isna().tolist() == [True, False]
    run = results._items["R000001G2"].run
    results.replace_run("pair.abf", run, recording_index=1)
    with pytest.raises(ValueError, match="does not match"):
        results.replace_run("pair.abf", run, recording_index=0)


def test_each_file_is_read_once(tmp_path: Path, monkeypatch) -> None:
    """Clear and then set metadata without opening a file a second time."""
    _write(tmp_path / "a.abf")
    _write(tmp_path / "b.abf")
    collection = RecordingCollection.from_folder(tmp_path)
    opened = []
    open_groups = RecordingCollection.open_groups
    monkeypatch.setattr(RecordingCollection, "open_groups",
                        lambda self, entry: opened.append(entry.name) or open_groups(self, entry))
    collection.clear_metadata("a.abf")
    collection.clear_metadata("a.abf")
    assert collection.update_metadata("a.abf", condition="drug").condition == "drug"
    assert collection.update_metadata("a.abf", sex="F").condition == "drug"
    for changes in ({"unknown": "x"}, {"condition": 3}):
        with pytest.raises(ValueError):
            collection.update_metadata("a.abf", **changes)
    assert opened == ["a.abf"]
    collection.update_metadata("b.abf", condition="wash")
    assert opened == ["a.abf", "b.abf"]
    assert collection.get_collection_df().condition.tolist() == ["drug", "wash"]
