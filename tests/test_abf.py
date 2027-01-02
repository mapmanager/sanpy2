"""Verify pyABF epoch import and boundary behavior."""

import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import numpy as np
import pytest
from pyabf import ABF, abfWriter
from pyabf.waveform import EpochSweepWaveform

from sanpy2.loaders.abf import read_epoch_table
from sanpy2.epochs import WaveformType


def test_read_epoch_table_maps_bounds_and_levels() -> None:
    """Translate two source epochs and assign a boundary to the next epoch."""
    abf = Mock(spec=ABF)
    abf.dataRate = 10_000
    abf.sweepUnitsC = "nA"
    abf.sweepY = np.zeros(1600)
    abf.sweepEpochs = EpochSweepWaveform()
    abf.sweepEpochs.p1s = [0, 275]
    abf.sweepEpochs.p2s = [275, 1600]
    abf.sweepEpochs.levels = [-0.4, 0.8]
    abf.sweepEpochs.types = ["Step", "Cos"]

    table = read_epoch_table(abf, 17, channel=1)

    abf.setSweep.assert_called_once_with(17, channel=1)
    first, second = table.epochs
    assert first.command_level_pa == pytest.approx(-400)
    assert second.command_level_pa == pytest.approx(800)
    assert second.source_waveform_type == "Cos"
    assert second.waveform_type is WaveformType.SIN
    assert second.role == "unknown"
    assert table.epoch_at(0.0275) == second
    assert table.epoch_at(0.16) is None


def test_inspect_actual_abf(tmp_path: Path) -> None:
    """Open a generated two-sweep ABF through the API and exercise script."""
    path = tmp_path / "sample.abf"
    abfWriter.writeABF1(np.zeros((2, 1600)), str(path), 10_000)
    expected = read_epoch_table(ABF(str(path)), 1)
    script = Path(__file__).resolve().parents[1] / "scripts/inspect/inspect_abf_epochs.py"
    result = subprocess.run(
        [sys.executable, str(script), str(path), "--sweep", "1"],
        check=True, capture_output=True, text=True,
    )
    assert json.loads(result.stdout) == expected.model_dump(mode="json")
