"""Validate native preset discovery, JSON reuse and human-readable tables."""

import pytest

from sanpy2.native_analysis.presets import BUILTINS, Preset, get_preset, preset_table, write_preset_table
from sanpy2.native_analysis.settings import PassiveSettings


def test_presets(tmp_path) -> None:
    for p in BUILTINS:
        assert Preset.model_validate_json(p.model_dump_json()) == p
        assert get_preset(p.family, p.name) == p
    custom = Preset(family="seal_test", name="CG562", settings=PassiveSettings(role="seal_test", tau_stop_ms=50))
    custom.save(tmp_path / "my.json")
    assert Preset.load(tmp_path / "my.json") == custom
    frame = preset_table("seal_test", custom).set_index("parameter")
    assert frame.loc["tau_stop_ms", "CG562 v1"] == 50
    assert frame.loc["tau_stop_ms", "units"] == "ms"
    write_preset_table(tmp_path / "spikes.md", "spikes")
    assert "slow v1" in (tmp_path / "spikes.md").read_text()
    with pytest.raises(ValueError):
        Preset(family="stim", name="bad", settings=custom.settings)


def test_default_revision_and_slow_preset() -> None:
    """Keep the slow preset fixed when the default windows change."""
    default, slow = get_preset("spikes"), get_preset("spikes", "slow")
    settings = default.settings
    assert default.revision == 2
    assert (settings.dvdt_threshold, settings.peak_window_ms, settings.fast_ahp_window_ms) == (10, 5, 10)
    assert slow.revision == 1 and slow.settings.fast_ahp_window_ms == 5
