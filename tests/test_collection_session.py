"""Exercise lazy mixed sources and bounded interactive recording lifetimes."""

from datetime import UTC, datetime
import gc
from pathlib import Path
import weakref

import numpy as np
from pyabf.abfWriter import writeABF1
import pytest

from sanpy2.collection import LoaderRegistry, RecordingCollection
from sanpy2.collection_session import CollectionSession
from sanpy2.exporters.nwb import write_nwb
from sanpy2.loading import load_recording
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.recording import ExperimentalMetadata


def test_mixed_session(tmp_path: Path) -> None:
    """Stage sources on demand and recover independent snapshots after eviction."""
    abf = Path(__file__).parent / "data/abf/2021_07_20_0010.abf"
    nwb = tmp_path / "second.nwb"
    session = CollectionSession(RecordingCollection.from_paths([abf, nwb]), cache_limit=1)
    first, second = session.catalog().rows
    assert session.required_entry("second.nwb") == session.collection.entries[1]
    assert (first.format, second.format) == ("abf", "nwb")
    assert second.sweep_count is None
    assert session.get_run("second.nwb") is None
    active = session.open_recording("2021_07_20_0010.abf")
    assert session.open_recording("2021_07_20_0010.abf") is active
    with pytest.raises(RuntimeError):
        session.open_recording("second.nwb")
    assert session.open_recording("2021_07_20_0010.abf") is active
    write_nwb(active.recording, nwb)
    wave = weakref.ref(active.recording.sweeps[0].voltage.values)
    run = active.analyze_spikes()
    del active
    other = session.open_recording("second.nwb").analyze_spikes(DetectionParameters(dvdt_threshold=30))
    gc.collect()
    assert wave() is None
    assert session.required_entry("2021_07_20_0010.abf") == session.collection.entries[0]
    assert session.required_entry("second.nwb") is None
    assert session.get_run("2021_07_20_0010.abf") is run
    assert [row.run_id for row in session.catalog().rows] == [run.run_id, other.run_id]
    assert session.open_recording("2021_07_20_0010.abf").run is run
    assert session.open_recording("second.nwb").run is other


def test_selection_and_change_detection(tmp_path: Path) -> None:
    """Keep same-name sources separate and reject changed samples on reentry."""
    a, b = (tmp_path / name / "same.abf" for name in ("a", "b"))
    for path in (a, b):
        path.parent.mkdir()
        writeABF1(np.zeros((2, 1600)), str(path), 10_000, units="mV")
    assert {".abf", ".nwb"} <= set(LoaderRegistry().extensions)
    for paths in ([], [a, a], [a.with_suffix(".txt")]):
        with pytest.raises(ValueError):
            RecordingCollection.from_paths(paths)
    session = CollectionSession(RecordingCollection.from_paths([a, b]))
    with pytest.raises(KeyError):
        session.open_recording("unknown")
    with pytest.raises(ValueError, match="Include the folder"):
        session.open_recording("same.abf")
    with pytest.raises(ValueError):
        session.set_cache_limit(0)
    run = session.open_recording("a/same.abf").analyze_spikes()
    live = session.open_recording("b/same.abf")
    session.set_cache_limit(1)
    changed = np.zeros((2, 1600))
    changed[-1, -1] = 1.0
    writeABF1(changed, str(a), 10_000, units="mV")
    with pytest.raises(ValueError, match="changed"):
        session.open_recording("a/same.abf")
    assert session.get_run("a/same.abf") is run
    assert session.open_recording("b/same.abf") is live


def test_group_identity_and_lru(tmp_path: Path) -> None:
    """Expand one source without renumbering other rows or reloading resident groups."""
    from sanpy2.recording import Recording

    class GroupLoader:
        """Return two groups per source to exercise the collection adapter."""

        calls = 0

        def open(self, path: Path) -> Recording:
            """Load a small recording through the public API."""
            return load_recording(path)

        def open_recordings(self, path: Path) -> tuple[Recording, ...]:
            """Simulate an adapter that discovers sibling recordings together."""
            self.calls += 1
            return self.open(path), self.open(path)

    loader = GroupLoader()
    source = tmp_path / "groups.abf"
    writeABF1(np.zeros((2, 1600)), str(source), 10_000, units="mV")
    collection = RecordingCollection.from_paths(
        [source, tmp_path / "later.abf"], registry=LoaderRegistry({".abf": loader}))
    collection.update_metadata("groups.abf", recording_index=1, accept=False)
    loader.calls = 0
    session = CollectionSession(collection)
    assert [row.accept for row in session.catalog().rows] == [True, True]
    for index in (None, 2):
        with pytest.raises(ValueError, match="recording"):
            session.open_recording("groups.abf", recording_index=index)
    assert session.get_run("groups.abf") is None and len(session.catalog().rows) == 2
    loader.calls = 0
    run = session.open_recording("groups.abf", recording_index=0).analyze_spikes()
    assert [row.item_id for row in session.catalog().rows] == ["R000001", "R000001G2", "R000002"]
    assert [row.accept for row in session.catalog().rows] == [True, False, True]
    sibling = session.open_recording("groups.abf", recording_index=1)
    session.set_cache_limit(1)
    assert session.open_recording("groups.abf", recording_index=1) is sibling
    assert loader.calls == 1
    assert session.open_recording("groups.abf", recording_index=0).run is run
    assert loader.calls == 2
    with pytest.raises(ValueError, match="Choose one"):
        session.open_recording("groups.abf")
    assert session.filenames == ["groups.abf", "later.abf"]
    assert session.locate("R000001G2") == ("groups.abf", 1)
    assert session.locate("R000002") == ("later.abf", 0)
    with pytest.raises(KeyError):
        session.locate("R000003")


def test_lazy_pools_across_eviction(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the requested pool should read rows, including from evicted snapshots."""
    from sanpy2.analysis import pooling

    abf = Path(__file__).parent / "data/abf/2021_07_20_0010.abf"
    other = tmp_path / "second.abf"
    writeABF1(np.zeros((2, 1600)), str(other), 10_000, units="mV")
    collection = RecordingCollection.from_paths([abf, other, tmp_path / "absent.nwb"])
    session = CollectionSession(collection, cache_limit=1)
    assert session.pooled_table_names == tuple(pooling.POOL_MODELS)
    assert not session.get_pooled_table("file").data
    with pytest.raises(KeyError):
        session.get_pooled_table("unknown")
    session.open_recording("2021_07_20_0010.abf").analyze_spikes()
    epochs = session.get_pooled_table("epochs")
    spikes = session.get_pooled_table("spikes")
    assert epochs.data and spikes.data
    session.open_recording("second.abf")
    assert session.get_pooled_table("spikes") == spikes
    assert session.get_pooled_table("epochs").data[:len(epochs.data)] == epochs.data
    for name, model in pooling.POOL_MODELS.items():
        table = session.get_pooled_table(name)
        assert table.schema == model.model_json_schema()
        assert len({r["row_id"] for r in table.data}) == len(table.data)
    assert session.required_entry("2021_07_20_0010.abf") is not None
    assert session.required_entry("second.abf") is None
    assert session.get_run("absent.nwb") is None
    calls = []
    original = pooling.iter_rows

    def track(run, name):
        calls.append(name)
        return original(run, name)

    monkeypatch.setattr(pooling, "iter_rows", track)
    layout = collection.get_nicepool_layout("file")
    layout["plots"][0]["showHover"] = True
    collection.update_nicepool_layout("file", layout)
    table = session.get_pooled_table("file")
    assert table.layout == layout
    assert [r["item_id"] for r in table.data] == ["R000001", "R000002"]
    assert calls == ["file", "file"]


def test_firing_and_annotations(tmp_path: Path) -> None:
    """Combined detection keeps seal tests and annotations across eviction."""
    from sanpy2.native_analysis.settings import PassiveSettings

    abf = Path(__file__).parent / "data/abf/2021_07_20_0010.abf"
    other = tmp_path / "second.abf"
    writeABF1(np.zeros((2, 1600)), str(other), 10_000, units="mV")
    session = CollectionSession(RecordingCollection.from_paths([abf, other]), cache_limit=1)
    active = session.open_recording("2021_07_20_0010.abf")
    prior = active.analyze_passive(PassiveSettings(role="seal_test"))
    run = active.analyze_firing()
    assert run.provenance.seal_test == prior.provenance.seal_test
    assert run.settings.stim_passive.role == "stim"
    assert run.settings.fi and run.settings.qc and run.settings.detection
    for sweep in run.sweeps:
        if sweep.stim_passive is not None:
            assert sweep.detection_status == "ok"
            assert all(s.epoch_role != "stim" for s in sweep.spikes)
    traces = active.recording.sweeps
    active.update_metadata(condition="edited")
    with pytest.raises(ValueError):
        active.update_metadata(unknown="invalid")
    assert active.recording.sweeps is traces
    assert session.catalog().rows[0].condition == "edited"
    session.open_recording("second.abf")
    assert session.get_pooled_table("file").data[0]["condition"] == "edited"
    restored = session.open_recording("2021_07_20_0010.abf")
    assert restored.recording.metadata.condition == "edited"
    assert restored.run is run
    assert restored.update_metadata(condition=None).metadata.condition is None


def test_metadata_edits_before_opening(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Show edits without opening a file, and keep them when opened and evicted."""
    abf = tmp_path / "source.abf"
    writeABF1(np.zeros((2, 1600)), str(abf), 10_000, units="mV")
    paths = [tmp_path / f"{name}.nwb" for name in ("edited", "cleared", "plain")]
    recording = load_recording(abf).update_acquisition(session_start_time=datetime(2023, 1, 1, tzinfo=UTC))
    for path in paths:
        write_nwb(recording.update_metadata(animal_id="001", species="Mus musculus"), path)
    collection = RecordingCollection.from_paths(paths)
    edited = {field: f"new {field}" for field in ExperimentalMetadata.model_fields if field != "accept"}
    collection.update_metadata("edited.nwb", accept=False, **edited)
    collection.update_metadata("cleared.nwb", accept=False)
    collection.clear_metadata("cleared.nwb")
    expected = [ExperimentalMetadata(accept=False, **edited), ExperimentalMetadata()]
    session = CollectionSession(collection, cache_limit=1)

    def shown() -> list[ExperimentalMetadata]:
        """Return the metadata columns of the two changed recordings."""
        return [ExperimentalMetadata(**row.model_dump(include=set(ExperimentalMetadata.model_fields)))
                for row in session.catalog().rows[:2]]

    with monkeypatch.context() as patch:
        patch.setattr(RecordingCollection, "open_groups", lambda *args: pytest.fail("Unexpected file read"))
        assert shown() == expected
        assert session.catalog().rows[2].species is None  # only the file has it
    for name, metadata in zip(("edited.nwb", "cleared.nwb"), expected):
        assert session.open_recording(name).recording.metadata == metadata
        assert shown() == expected
    assert session.open_recording("plain.nwb").recording.metadata.species == "Mus musculus"
    assert session.required_entry("edited.nwb") is not None  # evicted
    assert shown() == expected
    assert session.open_recording("edited.nwb").recording.metadata == expected[0]
