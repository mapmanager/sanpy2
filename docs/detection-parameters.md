# Detection parameters

Detection parameters control how SanPy2 finds spikes and where it measures the features of
each spike. They are the fields of
[DetectionParameters](#sanpy2.native_analysis.parameters.DetectionParameters).

The default values are a starting point. Check them against your own recordings, and change
a detection parameter when spikes are missed or noise is accepted. Change only the values
you need. The others keep their defaults.

```python
from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.settings import AnalysisSettings

recording = load_recording("tests/data/abf/2021_07_20_0010.abf")
parameters = DetectionParameters(dvdt_threshold=15)
run = analyze(recording, AnalysisSettings(detection=parameters))
print(run.settings.detection.dvdt_threshold)
```

Each AnalysisRun keeps the detection parameters it used in `run.settings.detection`.

The passive, FI and QC analysis do not use detection parameters. Each has its own class, and
AnalysisSettings holds them all:

| Class | Used for |
| --- | --- |
| [DetectionParameters](#sanpy2.native_analysis.parameters.DetectionParameters) | Spike detection and spike features |
| [FilterSettings](#sanpy2.native_analysis.filtering.FilterSettings) | The voltage filter in DetectionParameters and PassiveSettings |
| [PassiveSettings](#sanpy2.native_analysis.settings.PassiveSettings) | Passive analysis of `seal_test` and `stim` epochs |
| [FiSettings](#sanpy2.native_analysis.settings.FiSettings) | FI analysis |
| [QcSettings](#sanpy2.native_analysis.settings.QcSettings) | QC |
| [AnalysisSettings](reference/analysis.md#sanpy2.native_analysis.settings.AnalysisSettings) | Choosing which of these to run |

## DetectionParameters { #sanpy2.native_analysis.parameters.DetectionParameters }

<!-- generated: settings DetectionParameters -->

See [how spikes are detected](native-analysis.md#spike-detection).

## FilterSettings { #sanpy2.native_analysis.filtering.FilterSettings }

<!-- generated: settings FilterSettings -->

## PassiveSettings { #sanpy2.native_analysis.settings.PassiveSettings }

<!-- generated: settings PassiveSettings -->

See [how the passive table is calculated](native-analysis.md#passive).

## FiSettings { #sanpy2.native_analysis.settings.FiSettings }

<!-- generated: settings FiSettings -->

See [how the FI tables are calculated](native-analysis.md#fi).

## QcSettings { #sanpy2.native_analysis.settings.QcSettings }

<!-- generated: settings QcSettings -->

See [how the qc table is calculated](native-analysis.md#qc).
