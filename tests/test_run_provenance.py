"""Exercise native provenance behavior."""

from importlib.metadata import version
from pathlib import Path

import pytest
from pydantic import ValidationError
import zarr

from sanpy2 import _provenance
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native import NativeStore


def test_current_schema(tmp_path: Path) -> None:
    """Validate provenance and fail closed on older or incomplete run metadata."""
    import numpy as np
    from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace

    recording = Recording(
        SourceProvenance(locator="/original.abf", format="abf", loader_version="test"),
        (Sweep(0, Trace(np.arange(1000) / 10000, np.full(1000, -65.))),),
    )
    store = NativeStore(tmp_path / "store.zarr")
    store.create(recording, waveform_backend="zarr")
    run = analyze(recording)
    assert run.provenance.detection.sanpy2_version == version("sanpy2")
    assert run.provenance.detection.sanpy2_git_commit == _provenance.git_commit()
    store.append_run(run)
    assert store.read_run(run.run_id) == run
    root = zarr.open_group(str(store.path), mode="r+", use_consolidated=False)
    attrs = root["sanpy2/analysis"]["runs"][run.run_id].attrs
    assert attrs["results_schema_version"] == 15
    for name in ("analysis_run", "detection_parameters", "analysis_settings"):
        assert (store.path / attrs["schemas"][name]).is_file()
    attrs["results_schema_version"] = 14
    with pytest.raises(ValueError, match="Unsupported results schema"):
        store.read_run(run.run_id)
    attrs["results_schema_version"] = 15
    provenance = attrs["provenance"]
    del provenance["detection"]["sanpy2_version"]
    attrs["provenance"] = provenance
    with pytest.raises(ValidationError, match="sanpy2_version"):
        store.read_run(run.run_id)
