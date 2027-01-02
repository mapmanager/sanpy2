"""Check that the Python reference shows the value of a default, not its name."""

from pathlib import Path

import pytest

griffe = pytest.importorskip("griffe", reason="requires the docs dependency group")

ROOT = Path(__file__).parents[1]


def test_reference_shows_default_values() -> None:
    """A shared constant becomes its value, and other defaults stay as written."""
    package = griffe.load("sanpy2", search_paths=[ROOT / "src"],
                          extensions=griffe.load_extensions(ROOT / "scripts/docs/show_defaults.py"))
    save = package["collection.RecordingCollection.save"]
    assert str(save.parameters["waveform_backend"].default) == '"nwb"'
    update = package["collection.RecordingCollection.update_metadata"]
    assert update.parameters["changes"].default is None
    folder = package["collection.RecordingCollection.from_folder"]
    assert str(folder.parameters["max_depth"].default) == "0"
    assert str(folder.parameters["registry"].default) == "None"
