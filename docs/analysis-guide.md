# Analysis guide

Work through a recording or a folder in Python. Run the examples from the
repository root, where four ABF and three NWB recordings are included. Install the notebook
and plotting tools with `uv sync --locked --extra gui`. See the
[measurement definitions](native-analysis.md) for how each value is calculated.

## Analyze one recording

```python
from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.plotting.plotly import plot_run

recording = load_recording("tests/data/abf/2021_07_20_0010.abf")
run = analyze(recording)
tables = run.to_tables()
print(run.file)
plot_run(recording, run, sweep_id=17, time_range_s=(0.026, 0.045)).show()
```

A direct `analyze(recording)` runs spike detection alone. To use the same
settings as a default collection batch, request all steps explicitly.

```python
from sanpy2.native_analysis.settings import AnalysisSettings

run = analyze(recording, AnalysisSettings.all_steps())
```

Use `AnalysisSettings.all_steps(passive=False)` for spikes, QC and FI.

Plotly requires the `plotly` or `gui` extra. The [native notebook](../examples/notebooks/native_analysis/native_detection.ipynb)
shows how to inspect individual measurements and issues. Use `AnalysisSession(recording, run)` from the analyzer module for interactive
reruns. Save individual native runs with `NativeStore.append_run(run)` as
shown in the notebook. SanPy2 uses the native analyzer for all production analysis.

## Measure firing frequency and adaptation

Run the [FI notebook](../examples/notebooks/native_analysis/fi_analysis.ipynb)
to compare the observed rheobase and fitted intercept in an example neuron.

```sh
uv run --no-sync jupyter lab examples/notebooks/native_analysis/fi_analysis.ipynb
```

For an existing recording, detect spikes once and refit the curve as needed.

```python
from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.gui.fi_viewer import fi_browser

session = AnalysisSession(recording)
session.analyze_spikes()
run = session.analyze_fi()
fi_browser(session)
```

Read the latest curve in `session.run.fi` and individual responses in
`session.run.to_tables().fi_steps`. The first spike in a sweep has no ISI.
Within each stimulus the first instantaneous frequency appears at the
second spike. See the [measurement definitions](native-analysis.md#fi-analysis)
and [fit settings](settings.md#firing-versus-current).

## Compare raw voltage before and after stimulation

Open the [QC notebook](../examples/notebooks/native_analysis/qc_analysis.ipynb)
to compare the final baselines of two sweeps. Run the following from the repository root.

```sh
uv run --no-sync jupyter lab examples/notebooks/native_analysis/qc_analysis.ipynb
```

For an existing native session, run QC independently of spike detection.

```python
from sanpy2.gui.qc_viewer import qc_browser

run = session.analyze_qc()
qc_browser(session)
```

Choose **Zoom to pre** or **Zoom to post**. Dashed lines show mean voltage
and solid lines show the fitted slope. Select **Analyze QC** to apply
edited windows. Read the latest measurements with `session.run.to_tables().qc`.
See [QC settings](settings.md#baseline-checks) and [issue codes](native-issues.md).

## Inspect passive responses

From the repository root with the GUI environment installed, run
`uv run --no-sync jupyter lab examples/notebooks/native_analysis/passive_analysis.ipynb`.
Choose **Run All Cells**. The example opens seal-test sweep 10
with fit residuals. Select **Zoom to fit** to see the fit window on all
three panels. Select it again to restore the full pulse. Switch to stim
and compare sweeps 1, 4 and 10.
Use `recording.epoch_table(role=["stim", "seal_test"])` to compare pulse
families across sweeps, or `recording.epoch_table(role="stim")` for one role.
Omit the argument to include unknown epochs. A zero-current stimulus remains
visible. Check `sweep.loader_issue` for a truncated NWB response. The available
samples remain accessible and native runs label that sweep `excluded` with
a null spike count and no passive measurements.

Open the [passive analysis notebook](../examples/notebooks/native_analysis/passive_analysis.ipynb)
with the GUI extra. Change its input path to use your own recording.

```python
from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.native_analysis.settings import PassiveSettings
from sanpy2.gui.passive_viewer import passive_browser

session = AnalysisSession(recording)
session.analyze_passive(PassiveSettings(role="seal_test"))
session.analyze_spikes()
session.analyze_passive(PassiveSettings(role="stim"))
passive_browser(session)
```

Use `session.run.to_tables().passive` after changing controls. A new
spike pass clears stimulus passive results and preserves seal tests.
See [Settings](settings.md) for defaults and units.

## Analyze a folder and review before saving

```python
from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.collection import RecordingCollection

catalog = RecordingCollection.from_folder("tests/data/abf")
results = CollectionAnalyzer().collect(catalog)
print(results.get_batch_report_df()[["entry", "batch_status", "detection_coverage", "spike_count", "error"]])
tables = results.get_pooled_tables()
print(tables.spikes[["item_id", "sweep_id", "threshold_mv"]])
```

The default batch measures spikes, QC, seal tests, passive responses to spike-free
stimuli and FI. Inspect `tables.issues` for diagnostics. Use `tables.fi_steps` for
current versus frequency and `tables.fi` for one fit per recording. Select a
recording with `item_id` and a sweep with `(item_id, sweep_id)`.

For spikes alone pass `settings=AnalysisSettings()` from
`sanpy2.native_analysis.settings`. The CLI accepts `--no-passive` to retain QC,
spikes and FI.

Pass `output_dir` to `analyze` to save during analysis. Consume the iterator
to finish publication. See the [batch notebook](../examples/notebooks/batch_analysis.ipynb)
for a complete example.

## Save a collection without analysis

```python
from sanpy2.collection import RecordingCollection, SavedCollection

catalog = RecordingCollection.from_folder("tests/data/abf")
print(catalog.get_collection_df()[["item_id", "filename"]])
catalog.update_metadata("R000001", treatment="Example")
saved = catalog.save("example-collection")  # choose a new destination
key = saved.get_collection_df().iloc[0].recording_id
saved.update_metadata(key, condition="example")
reopened = SavedCollection.open("example-collection")
print(reopened.get_collection_df()[["filename", "condition"]])
recording = reopened.read_recording(key)
assert reopened.read_run(key) is None
```

Each recording's waveforms default to standard NWB. Use
`waveform_backend="zarr"` for Zarr arrays, including recordings without
verified acquisition timing. The native collection retains
editable labels, provenance and analysis. For a standalone NWB use
[write_nwb](development-workflows.md#export-a-standalone-nwb-recording).

## Choose the plots a viewer opens with

Use a fresh output directory. Choose from `file`, `sweeps`, `spikes`, `passive`,
`epochs`, `qc`, `fi_steps`, `fi` and `issues`. A getter returns a detached copy. You can also supply the complete
JSON from NicePool's **Copy Layout** using `json.loads`.

```python
from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.collection import RecordingCollection, SavedCollection

collection = RecordingCollection.from_folder("tests/data/abf")
layout = collection.get_nicepool_layout("spikes")
layout["plots"][0]["yColumn"] = "peak_mv"
collection.update_nicepool_layout("spikes", layout)
results = list(CollectionAnalyzer().analyze(collection, output_dir="my-analysis"))

saved = SavedCollection.open("my-analysis")
assert saved.get_nicepool_layout("spikes") == layout
layout["plots"][0]["pointSize"] = 9
saved.update_nicepool_layout("spikes", layout)  # persists immediately
```
