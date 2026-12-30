"""Select shared built-in presets or substitute validated user settings here."""

from pathlib import Path

from sanpy2.native_analysis.presets import get_preset

ABF_FOLDER = Path(__file__).resolve().parents[2] / "tests/data/abf"
EXAMPLE = ABF_FOLDER / "20191009_0005.abf"

DEFAULT = get_preset("spikes").settings
SLOW = get_preset("spikes", "slow").settings
