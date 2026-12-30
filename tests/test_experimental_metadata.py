"""Keep editable annotations independent of measurements and source identity."""

from pathlib import Path

import numpy as np
import pytest
from pyabf.abfWriter import writeABF1
from pydantic import ValidationError

from sanpy2.analysis.pooling import POOL_MODELS
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.collection import CollectionTable
from sanpy2.loading import load_recording
from sanpy2.native import NativeStore


def test_edit_and_group(tmp_path: Path) -> None:
    """Edit a stored preparation, keeping measurements when the source moves."""
    path = tmp_path / "drug.abf"
    writeABF1(np.zeros((2, 1600)), str(path), 10_000, units="mV")
    recording = load_recording(path)
    assert recording.metadata.treatment is None and recording.metadata.condition is None
    run = analyze(recording)
    edited = recording.update_metadata(animal_id="007", slice_id="1", cell_id="2", species="Mus musculus",
                                       treatment="vehicle")
    assert edited.sweeps is recording.sweeps and edited.recording_id == recording.recording_id
    assert recording.metadata.animal_id is None
    with pytest.raises(ValidationError):
        edited.update_metadata(unknown="bad")
    store = NativeStore(tmp_path / "edited.zarr")
    store.create(edited, waveform_backend="zarr")
    store.append_run(run)
    path.unlink()
    store.update_metadata(condition="baseline", treatment=None)
    with pytest.raises(ValidationError):
        store.update_metadata(cell_id=2)
    restored = store.read_recording()
    assert restored.source.locator == str(path.resolve())
    assert restored.metadata.condition == "baseline" and restored.metadata.treatment is None
    assert restored.metadata.cell_id == "2"
    assert store.read_run(run.run_id) == run
    row = store.read_metadata(run_id=run.run_id)
    assert row == restored.to_row(run=run)
    frame = CollectionTable((row,)).to_dataframe()
    assert frame.species.tolist() == ["Mus musculus"]
    assert all("species" in model.model_fields for model in POOL_MODELS.values())
    assert frame.recording_id.iloc[0] == recording.recording_id
    assert frame.groupby(["animal_id", "condition"]).spike_count.sum().loc["007", "baseline"] == 0
