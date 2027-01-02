# Settings

Settings control how SanPy2 finds spikes and where it measures each feature. The
defaults are a starting point. Check them against your own recordings, and change a
setting when spikes are missed, noise is accepted or a window covers the wrong part
of the response.

Change only the values you need. The others keep their defaults.

```python
from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.settings import AnalysisSettings

recording = load_recording("tests/data/abf/2021_07_20_0010.abf")
settings = AnalysisSettings(detection=DetectionParameters(dvdt_threshold=15))
run = analyze(recording, settings)
print(run.settings.detection.dvdt_threshold)
```

Each run saves the settings it used, so changing them later never alters an earlier
result. See [how each measurement is calculated](native-analysis.md).

<!-- generated: version -->

## Choosing measurements

<!-- generated: settings AnalysisSettings -->

## Voltage filter

<!-- generated: settings FilterSettings -->

## Spike detection

<!-- generated: settings DetectionParameters -->

See [how spikes are detected](native-analysis.md#spike-detection).

## Passive responses

<!-- generated: settings PassiveSettings -->

See [how passive responses are measured](native-analysis.md#passive-measurements).

## Firing versus current

<!-- generated: settings FiSettings -->

See [how firing versus current is fitted](native-analysis.md#fi-analysis).

## Baseline checks

<!-- generated: settings QcSettings -->

See [how baselines are checked](native-analysis.md#sweep-qc).
