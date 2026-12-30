"""Exercise the shared notebook viewer without a Jupyter frontend."""

import json
from pathlib import Path

import numpy as np
import pytest

from sanpy2.gui.sweep_viewer import sweep_browser
from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace


def test_browser_navigation(monkeypatch) -> None:
    """Exercise button callbacks and verify sweep position and endpoint states."""
    monkeypatch.setenv("MPLBACKEND", "Agg")
    pytest.importorskip("matplotlib.pyplot")
    pytest.importorskip("ipywidgets")
    trace = Trace(np.array([0., .001]), np.array([-70., -69.]))
    recording = Recording(
        SourceProvenance(locator="example.abf", format="abf", loader_version="test"),
        (Sweep(7, trace), Sweep(12, trace)),
    )
    browser = sweep_browser(recording)
    previous, following, label = browser.children[0].children
    assert label.value.endswith("Sweep 7") and previous.disabled
    following.click()
    assert label.value.endswith("Sweep 12") and following.disabled
    previous.click()
    assert label.value.endswith("Sweep 7") and previous.disabled


@pytest.mark.parametrize("name", ["browse_sweeps", "browse_native_collection", "detect_spikes", "plotting", "browse_collection", "abf_detection", "comparison/native_vs_ipfx"])
def test_notebook_code_compiles(name: str) -> None:
    """Compile notebook cells independently of a user's recording paths."""
    path = Path(__file__).resolve().parents[1] / "examples" / "notebooks" / f"{name}.ipynb"
    for cell in json.loads(path.read_text())["cells"]:
        if cell["cell_type"] == "code":
            compile("".join(cell["source"]), str(path), "exec")


def test_project_kernel() -> None:
    """Keep notebook launches independent of the developer's last selected kernel."""
    folder = Path(__file__).resolve().parents[1] / "examples" / "notebooks"
    for path in folder.rglob("*.ipynb"):
        if ".ipynb_checkpoints" not in path.parts:
            assert json.loads(path.read_text())["metadata"]["kernelspec"]["name"] == "sanpy2", path
