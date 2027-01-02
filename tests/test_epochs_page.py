"""Check the Epochs page of the documentation against SanPy2."""

from pathlib import Path
import sys

import pandas as pd
import pytest

from sanpy2.analysis.protocol import assign_epoch_role
from sanpy2.epochs import EpochRole
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.settings import AnalysisSettings, FiSettings, PassiveSettings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/docs"))

from epoch_figure import draw, example_recording  # noqa: E402


def test_epoch_table_matches_page() -> None:
    """Show the epochs that SanPy2 finds in sweep 0 of the figure."""
    page = (ROOT / "docs/epochs.md").read_text(encoding="utf-8")
    table = example_recording().epoch_table()
    for row in table[table.sweep_id == 0].itertuples():
        change = "" if pd.isna(row.delta_current_pa) else f"{row.delta_current_pa:g}"
        cells = f"{row.start_s:g} | {row.stop_s:g} | `{row.role}` | {row.command_level_pa:g} | {change}"
        assert f"| {cells} |" in page


def test_figure_shows_what_the_page_says(tmp_path: Path) -> None:
    """Measure both roles, with spikes in the stim of sweep 1 alone."""
    pytest.importorskip("matplotlib")
    recording = example_recording()
    quiet, firing = analyze(recording, AnalysisSettings.all_steps()).sweeps
    assert quiet.spike_count == 0 and quiet.stim_passive is not None
    assert {spike.epoch_role for spike in firing.spikes} == {EpochRole.STIM} and firing.stim_passive is None
    assert quiet.seal_test is not None and firing.seal_test is not None
    draw(recording, tmp_path / "figure.svg")
    assert (tmp_path / "figure.svg").stat().st_size > 1000


def test_several_stim_epochs() -> None:
    """Measure the stim chosen by pulse_start_s, or report the sweep."""
    recording = assign_epoch_role(example_recording(), EpochRole.STIM, start_s=0.15, stop_s=0.3)
    unclear = analyze(recording, AnalysisSettings(fi=FiSettings()))
    assert all(sweep.fi is None and sweep.issues[0].code == "ambiguous_epoch" for sweep in unclear.sweeps)
    chosen = analyze(recording, AnalysisSettings(
        fi=FiSettings(pulse_start_s=0.45), stim_passive=PassiveSettings(role="stim", pulse_start_s=0.45)))
    assert [sweep.fi.delta_current_pa for sweep in chosen.sweeps] == [-100, 120]
