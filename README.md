# SanPy2

SanPy2 is a Python backend for current-clamp electrophysiology. Open ABF
or NWB recordings, annotate experiments, analyze sweeps,
plot traces and save browsable collections. Analysis is optional.

## Start locally

Use Python 3.13 and uv. The repository installs independently. See the documented
[PyNWB dependency override](docs/backend-design.md#independent-spike-comparison).

```sh
uv sync --locked --extra gui
uv run --no-sync python -m ipykernel install --sys-prefix --name sanpy2 --display-name "Python (SanPy2)"
uv run --locked --extra gui jupyter lab examples/notebooks/native_analysis/native_detection.ipynb
```

Register the kernel once per virtual environment. Restart JupyterLab after
registration. If prompted, choose **Python (SanPy2)** under **Kernel → Change
Kernel**. Check `import sys; print(sys.executable)` for the project’s
`.venv/bin/python` or `.venv/bin/python3`.

Run the examples below from the repository root. The four ABF recordings
are included. For the headless native backend use `uv sync --locked`.
Neither the default installation nor the GUI extra installs Allen IPFX.

## Analyze one recording with native SanPy2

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

Plotly requires the `plotly` or `gui` extra. The [native notebook](examples/notebooks/native_analysis/native_detection.ipynb)
shows how to inspect individual measurements and issues. Use `AnalysisSession(recording, run)` from the analyzer module for interactive
reruns. Save individual native runs with `NativeStore.append_run(run)` as
shown in the notebook. SanPy2 uses the native analyzer for all production analysis.

### Measure firing frequency and adaptation

Run the [FI notebook](examples/notebooks/native_analysis/fi_analysis.ipynb)
to compare the observed rheobase and fitted intercept in CG562.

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
second spike. See the [measurement definitions](docs/native-analysis.md#fi-analysis)
and [fit parameters](docs/presets/fi.md).

Native result schema 15 saves the onset epoch’s `epoch_id` and `epoch_role`
on each spike. It separates sweep `detection_status`, recording
`detection_coverage` and job `batch_status`. Regenerate
older results in fresh stores. NativeStore can still load the waveforms from
layout 2 recordings independently of the saved analysis. Rebuild collections
whose recording summaries still contain rheobase and FI slope. Both measurements
belong in the pooled `fi` table.

### Compare raw voltage before and after stimulation

Open the [QC notebook](examples/notebooks/native_analysis/qc_analysis.ipynb)
to compare CG562 sweeps 13 and 14. Run the following from the repository root.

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
See [QC settings](docs/presets/qc.md) and [issue codes](docs/native-issues.md).

### Inspect passive responses

From the repository root with the GUI environment installed, run
`uv run --no-sync jupyter lab examples/notebooks/native_analysis/passive_analysis.ipynb`.
Choose **Run All Cells**. The CG562 example opens seal-test sweep 10
with fit residuals. Select **Zoom to fit** to see the fit window on all
three panels. Select it again to restore the full pulse. Switch to stim
and compare sweeps 1, 4 and 10.
Use `recording.epoch_table(role=["stim", "seal_test"])` to compare pulse
families across sweeps, or `recording.epoch_table(role="stim")` for one role.
Omit the argument to include unknown epochs. A zero-current stimulus remains
visible. Check `sweep.loader_issue` for a truncated NWB response. The available
samples remain accessible and native runs label that sweep `excluded` with
a null spike count and no passive measurements.

Open the [passive analysis notebook](examples/notebooks/native_analysis/passive_analysis.ipynb)
with the GUI extra. Select a local CG562 recording or change its input path.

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
See the [preset tables](docs/native-presets.md) for defaults, units and user JSON files.

## Compare native and IPFX spikes

[Native versus IPFX](examples/notebooks/comparison/native_vs_ipfx.ipynb)
shows raw voltage, both derivatives and command current on linked time axes.
The optional `ipfx` extra is only needed for this comparison. The notebook
calls Allen's extractor directly and keeps its full DataFrame separate from
SanPy2 analysis runs. Start with CG562 mqatfe sweep 15, spike 0, or use the bundled ABF example.

```sh
uv run --locked --extra gui --extra ipfx jupyter lab examples/notebooks/comparison/native_vs_ipfx.ipynb
```

## Save a collection without detection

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
[write_nwb](docs/development-workflows.md#export-a-standalone-nwb-recording).

## Review a batch before saving

```python
from sanpy2.analysis.batch import CollectionAnalyzer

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
to finish publication. See the [batch notebook](examples/notebooks/batch_analysis.ipynb)
for a complete example.

## Browse CG562 in NicePool

With the [native browser dependencies](examples/native-browser/README.md#build-once)
installed, run this command from the repository root.

```sh
uv run --no-sync python scripts/native_analysis/browse_cg562.py
```

The browser opens with all three recordings. Select a filename for waveforms
or a table under **Pooled analysis** for NicePool. The first launch creates
`tmp/native_analysis/cg562-zarr/`. Later launches validate and reuse the export.
The [collection notebook](examples/notebooks/browse_native_collection.ipynb)
uses the same directory. Add `--export-only` to prepare it without Node or a browser.

## Configure NicePool in a runner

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

## Export a local Dandiset

Use the [CG562 notebook](examples/notebooks/dandiset_export.ipynb) or
[export script](docs/development-workflows.md#export-a-local-dandiset).
The default export validates assets with an isolated DANDI CLI via uvx.
Registration and upload are outside this workflow.

## Explore further

- [Notebook recipes](examples/notebooks/README.md)
- [Open local collections in the static browser](examples/native-browser/README.md)
- [Development workflows](docs/development-workflows.md)
- [Backend design](docs/backend-design.md) and [native format](docs/native-zarr-layout.md)
- [Scientific measurement definitions](docs/native-analysis.md)
- [Generated schema reference](docs/schema-reference.md) and [changes](CHANGELOG.md)

Run `uv run --locked --extra gui --extra ipfx pytest` for the complete test suite.
