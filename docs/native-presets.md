# Native analysis presets

The [spike](presets/spikes.md), [seal-test](presets/seal_test.md), [QC](presets/qc.md), [FI](presets/fi.md) and
[stimulus](presets/stim.md) tables are generated from the same Pydantic
settings as the analysis.

```python
from pathlib import Path
from sanpy2.native_analysis.presets import Preset, get_preset, preset_table, write_preset_table
from sanpy2.native_analysis.settings import PassiveSettings

print(preset_table("spikes"))
print(preset_table("seal_test"))
slow = get_preset("spikes", "slow").settings
custom = Preset(name="short fit", family="seal_test",
                settings=PassiveSettings(role="seal_test", tau_stop_ms=50))
custom.save(Path("short-fit.json"))
saved = Preset.load(Path("short-fit.json"))
print(preset_table("seal_test", saved))
write_preset_table(Path("comparison.md"), "seal_test", saved)
```

Use `saved.settings` in the matching session method. Runs retain resolved
values independently of preset files. Choose a distinct name or revision
for comparisons. Saving replaces the specified JSON or Markdown file.

Regenerate these tables from the repository root with the same API.

```python
for family in ("spikes", "seal_test", "stim", "qc", "fi"):
    write_preset_table(Path("docs/presets") / f"{family}.md", family)
```
