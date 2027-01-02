"""Check the documentation tables that come from the source code."""

from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/docs"))

from reference_tables import MARKER, insert_tables  # noqa: E402

from sanpy2.native_analysis.issues import IssueCode  # noqa: E402
from sanpy2.native_analysis.parameters import DetectionParameters  # noqa: E402
from sanpy2.native_analysis.settings import AnalysisSettings  # noqa: E402
from sanpy2.recording import ExperimentalMetadata  # noqa: E402


def _page(name: str) -> str:
    return insert_tables((ROOT / "docs" / name).read_text(encoding="utf-8"))


def test_detection_parameters_page() -> None:
    """Explain every class of parameters, and list each default once."""
    page = _page("detection-parameters.md")
    assert DetectionParameters.__doc__.splitlines()[0] in page
    default = DetectionParameters().dvdt_threshold
    assert f"| `dvdt_threshold` | {default} | mV/ms | Positive derivative crossing defining threshold. |" in page
    assert "| `role` | Required |" in page
    fields = insert_tables("<!-- generated: fields sanpy2.native_analysis.settings.AnalysisSettings -->")
    assert "| DetectionParameters() |" in fields and all(f"| `{name}` |" in fields for name in AnalysisSettings.model_fields)
    assert page.count("| `lowpass_hz` |") == 1
    for name in ("min_fit_levels", "pre_window_ms", "tau_start_ms"):
        assert f"| `{name}` |" in page


def test_issue_page() -> None:
    """Explain the codes and define each one."""
    page = _page("native-issues.md")
    assert IssueCode.__doc__.splitlines()[0] in page
    assert all(f"| `{code}` |" in page for code in IssueCode)


def test_schema_page() -> None:
    """List each model once, with its purpose, defaults and display metadata."""
    page = _page("schema-reference.md")
    for name in ("AnalysisRun", "AnalysisIssue", "DetectionParameters", "Epoch", "SpikeRow", "FiRow", "CollectionIndex"):
        assert page.count(f"### {name}\n") == 1
    assert "### _" not in page
    assert "| dvdt_threshold | 10 | mV/ms | Positive derivative crossing defining threshold. | `float` | Detection |" in page
    assert "| sag_mv | null | mV | Steady minus minimum voltage. | `float` or `None` | Passive | Sag |" in page
    assert "| run_id | Generated at runtime |" in page


def test_markers() -> None:
    """Replace every marker, and stop the build on a mistyped one."""
    for path in (ROOT / "docs").glob("*.md"):
        assert not MARKER.search(insert_tables(path.read_text(encoding="utf-8")))
    with pytest.raises(KeyError):
        insert_tables("<!-- generated: setings FiSettings -->")


def test_metadata_lists_every_field() -> None:
    """The collections page names every field of ExperimentalMetadata."""
    table = insert_tables("<!-- generated: fields sanpy2.recording.ExperimentalMetadata -->")
    assert all(f"| `{name}` |" in table for name in ExperimentalMetadata.model_fields)
