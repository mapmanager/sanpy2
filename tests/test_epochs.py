"""Verify the waveform type values and the public API exercise script."""

import subprocess
import sys
from pathlib import Path

import pytest

from sanpy2.epochs import Epoch, EpochTable, WaveformType


def test_waveform_types_accept_documented_values() -> None:
    """Parse the waveform values used in the epoch contract."""
    assert WaveformType("step") is WaveformType.STEP
    assert WaveformType("ramp") is WaveformType.RAMP
    assert WaveformType("sin") is WaveformType.SIN
    assert WaveformType("constant") is WaveformType.CONSTANT
    assert WaveformType("unknown") is WaveformType.UNKNOWN


def test_waveform_type_rejects_unsupported_value() -> None:
    """Raise a validation error for unrecognized waveform values."""
    with pytest.raises(ValueError):
        WaveformType("seal_test")


def test_list_waveform_types_script() -> None:
    """Run the script through the installed package's public API."""
    script = Path(__file__).resolve().parents[1] / "scripts/inspect/list_waveform_types.py"
    result = subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True, check=True
    )
    assert result.stdout.splitlines() == [item.value for item in WaveformType]


def test_epoch_table_rejects_overlaps() -> None:
    """Reject overlapping epochs so spike membership is unambiguous."""
    first = Epoch(epoch_id=0, start_s=0, stop_s=1, waveform_type="step")
    second = Epoch(epoch_id=1, start_s=0.5, stop_s=2, waveform_type="step")
    with pytest.raises(ValueError, match="nonoverlapping"):
        EpochTable(epochs=(first, second))


def test_epoch_schema_exposes_field_metadata() -> None:
    """Provide the presentation metadata used by future clients."""
    start = Epoch.model_json_schema()["properties"]["start_s"]
    assert {key: start[key] for key in ("units", "gui_category", "gui_axis_label", "description")} == {
        "units": "s", "gui_category": "Timing", "gui_axis_label": "Time (s)",
        "description": "Inclusive start time.",
    }


def test_epoch_role_is_explicit() -> None:
    """Require the role field for typed protocol annotations."""
    from sanpy2.epochs import EpochRole

    epoch = Epoch(epoch_id=0, start_s=0, stop_s=1, waveform_type="step", role="seal_test")
    assert epoch.role is EpochRole.SEAL_TEST
    assert epoch.model_dump(mode="json")["role"] == "seal_test"
    with pytest.raises(ValueError, match="name"):
        Epoch.model_validate({**epoch.model_dump(), "name": "seal_test"})
