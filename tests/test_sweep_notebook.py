"""Exercise the shared notebook viewer without a Jupyter frontend."""

import json
import tempfile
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


NOTEBOOKS = Path(__file__).resolve().parents[1] / "examples" / "notebooks"
# test_comparison_notebook.py runs the one that needs the optional ipfx extra.
# dandiset_export downloads the DANDI tools, so only compile it.
NOT_RUN = {"native_vs_ipfx", "dandiset_export"}


@pytest.mark.parametrize("path", [pytest.param(path, id=path.stem) for path in sorted(NOTEBOOKS.rglob("*.ipynb"))
                                  if ".ipynb_checkpoints" not in path.parts])
@pytest.mark.filterwarnings("ignore:Date is missing timezone information")
def test_notebook_runs(path: Path, monkeypatch, tmp_path: Path) -> None:
    """Run every notebook on the included recordings, so none goes out of date."""
    cells = [compile("".join(cell["source"]), str(path), "exec")
             for cell in json.loads(path.read_text())["cells"] if cell["cell_type"] == "code"]
    if path.stem in NOT_RUN:
        return
    monkeypatch.setenv("MPLBACKEND", "Agg")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    pytest.importorskip("ipywidgets")
    pytest.importorskip("matplotlib.pyplot")
    go = pytest.importorskip("plotly.graph_objects")
    monkeypatch.setattr(go.Figure, "show", lambda *args, **kwargs: None)
    namespace = {}
    for cell in cells:
        exec(cell, namespace)


def test_project_kernel() -> None:
    """Keep notebook launches independent of the developer's last selected kernel."""
    folder = Path(__file__).resolve().parents[1] / "examples" / "notebooks"
    for path in folder.rglob("*.ipynb"):
        if ".ipynb_checkpoints" not in path.parts:
            assert json.loads(path.read_text())["metadata"]["kernelspec"]["name"] == "sanpy2", path
