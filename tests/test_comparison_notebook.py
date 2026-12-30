"""Exercise the optional comparison on a bundled recording without a Jupyter server."""

import json
from pathlib import Path

import pytest


def test_comparison_notebook(monkeypatch) -> None:
    """Keep the complete IPFX frame and inspect events by time on linked axes."""
    pytest.importorskip("ipfx")
    pytest.importorskip("IPython")
    go = pytest.importorskip("plotly.graph_objects")
    monkeypatch.setattr(go.Figure, "show", lambda *args, **kwargs: None)
    root = Path(__file__).resolve().parents[1]
    path = root / "examples/notebooks/comparison/native_vs_ipfx.ipynb"
    namespace = {}
    for cell in json.loads(path.read_text())["cells"]:
        if cell["cell_type"] == "code":
            exec("".join(cell["source"]), namespace)
            if cell["id"] == "selection":
                namespace.update(source=root / "tests/data/abf/2021_07_20_0010.abf", sweep_id=17)

    frame = namespace["ipfx_spikes"]
    assert {"isi_type", "upstroke_downstroke_ratio", "adp_t", "width"} <= set(frame.columns)
    fig = namespace["fig"]
    traces = {trace.name: trace for trace in fig.data}
    assert {"Raw Vm", "Native dV/dt", "IPFX dV/dt", "Native threshold", "IPFX threshold"} <= traces.keys()
    assert fig.layout.xaxis.matches == fig.layout.xaxis2.matches
    native = namespace["native_spikes"][0]
    assert namespace["ms"](native.threshold_s) in traces["Native threshold"].x
