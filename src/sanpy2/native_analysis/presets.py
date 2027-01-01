"""Inspect native settings and share explicit, validated JSON presets."""

from pathlib import Path
from typing import Literal, Self

import pandas as pd
from pydantic import model_validator

from sanpy2.native_analysis.reference import write_reference
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.settings import FiSettings, PassiveSettings, QcSettings
from sanpy2.schema import Model, field_info as info

Family = Literal["spikes", "seal_test", "stim", "qc", "fi"]
Settings = DetectionParameters | PassiveSettings | QcSettings | FiSettings


class Preset(Model):
    """Name a revision of one complete measurement configuration.

    The family selects the settings type and, for passive measurements,
    the pulse role. Use save() and load() for user-selected JSON files.
    Runs retain the effective settings independently of later preset edits.
    """

    name: str = info("Human-readable preset name.", "Preset", min_length=1)
    revision: int = info("Increment when changing the preset.", "Preset", default=1, ge=1)
    family: Family = info("Measurement family.", "Preset")
    settings: Settings = info("Complete validated configuration.", "Preset")

    @model_validator(mode="after")
    def _check_family(self) -> Self:
        """Reject settings for a different calculation or pulse role."""
        expected = {"spikes": DetectionParameters, "qc": QcSettings, "fi": FiSettings}.get(self.family, PassiveSettings)
        if not isinstance(self.settings, expected) or (
                isinstance(self.settings, PassiveSettings) and self.settings.role != self.family):
            raise ValueError("Preset family does not match settings")
        return self

    def save(self, path: Path) -> None:
        """Write this preset as readable JSON at the supplied path."""
        Path(path).write_text(self.model_dump_json(indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Self:
        """Read a user preset and validate its family, revision and settings."""
        return cls.model_validate_json(Path(path).read_bytes())


BUILTINS = (
    Preset(family="spikes", name="default", revision=2, settings=DetectionParameters()),
    Preset(family="spikes", name="slow", settings=DetectionParameters(
        filter_method="butterworth", lowpass_hz=500, dvdt_threshold=3,
        peak_window_ms=15, min_peak_mv=0, min_height_mv=30, refractory_ms=50,
        fast_ahp_window_ms=5)),
    Preset(family="seal_test", name="default", settings=PassiveSettings(role="seal_test")),
    Preset(family="stim", name="default", settings=PassiveSettings(role="stim")),
    Preset(family="qc", name="default", settings=QcSettings()),
    Preset(family="fi", name="default", settings=FiSettings()),
)


def get_preset(family: Family, name: str = "default") -> Preset:
    """Look up a built-in by family and name.

    Raises:
        KeyError: No built-in has the requested family and name.
    """
    for preset in BUILTINS:
        if (preset.family, preset.name) == (family, name):
            return preset
    raise KeyError((family, name))


def preset_table(family: Family, *user_presets: Preset) -> pd.DataFrame:
    """Compare built-in and user presets in schema order.

    Args:
        family: Measurement family such as spikes or seal_test.
        *user_presets: Additional presets to display alongside the defaults.

    Returns:
        One row per parameter with its units, description and preset values.

    Raises:
        ValueError: Unknown family, conflicting names or unrelated user presets.
    """
    presets = [p for p in BUILTINS if p.family == family] + list(user_presets)
    if not presets or any(p.family != family for p in presets):
        raise ValueError("Select a single known preset family")
    fields = type(presets[0].settings).model_json_schema()["properties"]
    data = {"parameter": list(fields), "units": [f["units"] or "" for f in fields.values()]}
    for preset in presets:
        key = f"{preset.name} v{preset.revision}"
        if key in data:
            raise ValueError("Duplicate preset name and revision")
        data[key] = pd.Series([getattr(preset.settings, name) for name in fields], dtype=object)
    data["description"] = [f["description"] for f in fields.values()]
    return pd.DataFrame(data)


def write_preset_table(path: Path, family: Family, *user_presets: Preset) -> None:
    """Write the runtime comparison as Markdown without optional dependencies.

    Args:
        path: Output Markdown file.
        family: Preset family to inspect.
        *user_presets: Optional user presets from the same family.
    """
    frame = preset_table(family, *user_presets)
    write_reference(path, frame)
