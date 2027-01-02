# Get started

This page takes you from installing SanPy2 to comparing recordings. It uses
recordings that come with SanPy2, so you can run every step as written.

## Install

You need Python 3.13 and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/mapmanager/sanpy2.git
cd sanpy2
uv sync --extra gui
```

Start Python from this folder with `uv run python`, or open a notebook with
`uv run jupyter lab`.

## Analyze one recording

Open a recording and run every analysis step. To use your own, replace the path with
an ABF or NWB file.

```python
from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.settings import AnalysisSettings

recording = load_recording("tests/data/abf/2021_07_20_0010.abf")
run = analyze(recording, AnalysisSettings.all_steps())
tables = run.to_tables()
```

The results are pandas tables. This recording has 100 spikes, and `tables.spikes` has
one row for each:

```python
print(tables.spikes[["sweep_id", "threshold_mv", "height_mv", "hw50_s"]].head(3))
```

```text
   sweep_id  threshold_mv  height_mv    hw50_s
0         9    -50.689693  44.647213  0.000363
1        10    -49.865719  45.715329  0.000357
2        11    -48.950191  46.661373   0.00035
```

These are the tables you will use most:

| Table | One row for each | Use it for |
| --- | --- | --- |
| `spikes` | Spike | Threshold, height, half-width and other spike features |
| `fi_steps` | `stim` [epoch](epochs.md) | Spike frequency at each current |
| `fi` | Recording | Observed rheobase and FI slope |
| `passive` | `seal_test` epoch, or `stim` epoch without spikes | Input resistance, tau and sag |
| `qc` | Sweep | Mean, RMS and slope of the baseline voltage |
| `issues` | Issue | Anything that could not be measured, and why |

## Check the result

Plot a sweep to confirm that the right spikes were found:

```python
from sanpy2.native_analysis.plotting.plotly import plot_run

plot_run(recording, run, sweep_id=17).show()
```

If spikes are missing or noise was counted, [change the detection parameters](detection-parameters.md) and run
the analysis again.

## Analyze a folder

Set the experimental metadata, here the `condition`, of the recordings you want to compare, then analyze and save them
all. The results go in a new folder, `my-analysis`, and your original files are not
changed.

```python
from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.collection import RecordingCollection

folder = "tests/data/abf"  # a folder of ABF and NWB files
collection = RecordingCollection.from_folder(folder)
print(collection.filenames)
```

```text
['19114000.abf', '19114001.abf', '20191009_0005.abf', '2021_07_20_0010.abf']
```

Use these names to choose a recording:

```python
collection.update_metadata("19114001.abf", condition="control")
collection.update_metadata("2021_07_20_0010.abf", condition="drug")

for item in CollectionAnalyzer().analyze(collection, output_dir="my-analysis"):
    print(item.entry, item.error or "done")
```

`condition` is one of several fields you can set, such as `cell_type` and `genotype`. See
[ExperimentalMetadata](reference/collections.md#sanpy2.recording.ExperimentalMetadata) for
the full list.

## Compare recordings

Open the saved results whenever you need them. Every row includes the filename and
the experimental metadata you set, so you can group by `condition`:

```python
from sanpy2.collection import SavedCollection

saved = SavedCollection.open("my-analysis")
spikes = saved.get_pooled_tables().spikes
print(spikes.groupby("condition").threshold_mv.mean())
```

To explore the same results in a GUI, open
[SanPy2 Web](https://mapmanager.github.io/sanpy2-web/), choose **Open Local** and select
the `my-analysis` folder.

## Next

- [Notebooks](../examples/notebooks/README.md) show each kind of analysis with plots.
- [How each is calculated](native-analysis.md) defines every measurement.
- [Collections](reference/collections.md) describes every option for opening, analyzing and
  saving a group of recordings.
