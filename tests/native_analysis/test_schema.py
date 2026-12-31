"""Check native metadata across measurements, diagnostics and overlays."""

import numpy as np
import pytest
from pydantic import ValidationError

from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.issues import AnalysisIssue, IssueCode
from sanpy2.native_analysis.models import FeaturePlot, SpikeResult
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.plotting.data import iter_overlays
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.native_analysis.tables import ROW_MODELS
from sanpy2.recording import Trace


def test_feature_groups_and_coordinates() -> None:
    fields = SpikeResult.model_json_schema()["properties"]
    settings = DetectionParameters.model_json_schema()["properties"]
    for name, field in (fields | settings).items():
        if name.startswith("fast_ahp_"):
            assert (field["feature_group"], field["gui_category"]) == ("fast_ahp", "Fast AHP")
        for plot in field.get("plots", []):
            for suffix in ("", "2") if plot["geometry"] == "segment" else ("",):
                x, y = fields[plot["x" + suffix]], fields[plot["y" + suffix]]
                assert x["units"] == "s"
                assert y["units"] == ("mV" if plot["signal"] == "vm" else "mV/ms")


@pytest.mark.parametrize("geometry", ["point", "segment"])
def test_invalid_second_endpoint(geometry: str) -> None:
    with pytest.raises(ValidationError):
        FeaturePlot(signal="vm", geometry=geometry, x="peak_s", y="peak_mv", x2="peak_s")


def test_issue_vocabulary_and_dependencies() -> None:
    with pytest.raises(ValidationError):
        AnalysisIssue(code="typo", feature="fast_ahp_mv", description="Invalid code")
    event, = detect_spikes(Trace(np.arange(5) / 1000, np.array([-50., -50., 30., -50., -70.])))
    root, dependent, edge = event.issues
    assert edge.code == IssueCode.WINDOW_EDGE and edge.feature == "trough_mv"
    assert root.boundary == "sweep_end"
    assert dependent.code is IssueCode.MISSING_DEPENDENCY
    assert dependent.dependency == root.feature == "fast_ahp_mv"
    assert dependent.boundary is None
    assert SpikeResult.model_validate_json(event.model_dump_json()) == event


def test_partial_ahp_has_one_marker_and_no_segment() -> None:
    trace = Trace(np.arange(8) / 1000, np.array([-50., -50., 30., -50., -70., -69., -65., -55.]))
    events = detect_spikes(trace, DetectionParameters(fast_ahp_recovery_window_ms=4))
    issue, = events[0].issues
    assert issue.boundary == "measurement_window"
    assert issue.feature_group == SpikeResult.model_json_schema()["properties"][issue.feature]["feature_group"]
    features = ["fast_ahp_hw50_falling_s", "fast_ahp_hw50_rising_s", "fast_ahp_hw50_s"]
    falling, rising, segment = iter_overlays(events, features, None)
    assert list(falling[3]) == pytest.approx([.0035])
    assert list(falling[4]) == [-60]
    assert rising[3].size == segment[3].size == 0


def test_native_schema_descriptions() -> None:
    """Expose model descriptions to JSON consumers, including generated rows."""
    run = AnalysisRun.model_json_schema()
    for schema in (run, *run["$defs"].values(), SpikeResult.model_json_schema()):
        if schema.get("type") == "object":
            assert schema.get("description"), schema["title"]
    for model in ROW_MODELS.values():
        assert model.model_json_schema().get("description"), model.__name__


def test_scientific_titles_and_axis_units() -> None:
    """Keep form titles, overlay names and standalone pooled axes distinct."""
    from sanpy2.analysis.pooling import POOL_MODELS

    settings = DetectionParameters.model_json_schema()["properties"]
    assert settings["dvdt_threshold"]["title"] == "dV/dt threshold"
    assert settings["dvdt_threshold"]["units"] == "mV/ms"
    assert settings["fast_ahp_window_ms"]["title"] == "Fast AHP window"
    peak = SpikeResult.model_json_schema()["properties"]["peak_mv"]
    assert (peak["title"], peak["gui_axis_label"]) == ("Peak voltage", "Peak")
    fi = POOL_MODELS["fi"].model_json_schema()["properties"]
    assert fi["fi_r_squared"]["gui_axis_label"] == "FI R²"
    assert fi["fi_slope_hz_per_pa"]["gui_axis_label"] == "FI slope (Hz/pA)"
