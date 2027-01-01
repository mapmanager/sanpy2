# Development workflows

Run the examples from the SanPy2 project directory. The scripts call the same public Python APIs used by tests. Edit the variables at the top of `analyze_recording.py` or `inspect_dandiset.py` to run without arguments. Both currently default to the local Dandiset 001261 copy. Paths and flags can override those settings for testing or one-off runs. If dependencies are already installed and package downloads are unavailable, use `uv run --no-sync` for local commands.

```bash
cd /path/to/sanpy2
uv run --locked pytest
uv run --locked --extra gui pytest
uv run --locked --extra gui --extra ipfx pytest
```

Default and GUI-only installations omit Allen IPFX. The third command also
runs the standalone comparison notebook test on the bundled ABF. To compare
them in Jupyter, see [the comparison instructions](#compare-native-and-ipfx-spikes).

| Script | Purpose |
| --- | --- |
| `scripts/list_waveform_types.py` | Import smoke test that lists the normalized waveform classifications. Takes no arguments. |
| `scripts/inspect_abf_epochs.py` | Print the imported epoch table for one ABF sweep. Supply the ABF path and optionally `--sweep` with a zero-based index. |
| `scripts/analyze_recording.py` | Run native spike detection against an ABF, NWB, or native Zarr input and print the file summary. Use `--save` to create a store or `--append` to add a run. |
| `scripts/add_file_table.py` | Add an example per-file table to a saved, analyzed collection and print it. Changes the collection on disk, so use a copy. |
| `scripts/download_dandiset.py` | Download and verify every NWB file of a versioned public DANDI URL into a parent directory. Rerun to resume. |
| `scripts/inspect_dandiset.py` | List NWB asset paths from a downloaded Dandiset or a versioned public DANDI URL. A second positional argument opens one exact asset and prints provenance and sweep count. |

```bash
uv run python scripts/list_waveform_types.py
uv run --locked python scripts/analyze_recording.py
uv run python scripts/inspect_dandiset.py

root="$HOME/data/nwb/dandiset_downloads/001261"
asset="sub-CG562/sub-CG562_ses-Recordings-from-animal-CG562-on-01-Aug-2023_obj-1gadmzr_icephys.nwb"
remote="https://dandiarchive.org/dandiset/001261/0.250917.2023"

uv run python scripts/inspect_dandiset.py "$root"
uv run python scripts/inspect_dandiset.py "$remote"
uv run python scripts/inspect_dandiset.py "$root" "$asset"
uv run python scripts/inspect_dandiset.py "$remote" "$asset"
uv run --locked python scripts/analyze_recording.py "$root/$asset"
```

## Generate the three-recording sample

`uv run --locked python scripts/native_analysis/generate_sample.py` downloads three
recordings from Dandiset 001261 and writes `samples/001261-sample/`.
Git ignores `samples/`. Each recording has spikes and seal-test epochs. SanPy2 Web uses
the sample for development, its automated Viewer check and the public Viewer demo.
Its GitHub workflow generates a fresh copy. To update the local one, delete it and rerun. Add `--zarr` to store waveforms as Zarr arrays.

## Generate local 001261

From the repository root, run:

```sh
uv run --locked python scripts/native_analysis/generate_001261.py
```

This analyzes all 152 NWB sources under `~/data/nwb/001261-draft` with four
workers. Open `tmp/native_analysis/001261-nwb/` in Viewer. Its `sanpy2.json`
indexes the native collection. Each recording's Zarr store includes a
`recording.nwb` for waveforms. SanPy2 stores the metadata, epochs, analysis
and pooled results as usual. Move an existing output directory aside before
rerunning. The script never overwrites an existing collection.

For full readback validation, run this **instead** of the command above.
It generates the same collection and then checks it.

```sh
uv run --locked python scripts/native_analysis/validate_001261.py
```

The first pass measures spikes, QC, seal-test and stimulus passive responses
and FI. The second reopens every recording and selected run, verifies epoch
assignments and exclusions, and compares the batch report and all nine
pooled tables against the runtime results. It checks recording, run, sweep,
epoch and spike links within the collection.

The terminal summary reports elapsed time, measurement availability and
issues by group and code. Batch or detection failures fail validation.
Loader exclusions and individual feature issues remain available for review.
See `sanpy2/batch_report.csv` and `sanpy2/pooled/issues.csv` inside the
export for individual cases. Open the collection in the
native browser in the sibling `sanpy2-web/` repository to inspect waveforms.
Matching stored results establishes readback consistency. Scientific review
of the inferred roles and measurements is a separate step.

## Additional validation and future work

1. Validate square-step selection and current calibration on local 001261 before interpreting protocol metrics. Review native FI steps and fit inclusion alongside the current trace. Keep inference separate from detection and validate inferred windows on 0 pA sweeps.
2. Run the remote catalog and selected-asset path on public 001261. Check asset identity, sample values, timing, and extraction parity against CG562 and CG209 in the local copy. Verify cache reuse. Decide whether full-file download is sufficient after observing real transfers. Keep original source URLs and archive IDs in saved runs.
3. Design and test the ventricular analyzer with paced or spontaneous waveforms selected for the first preset. Establish the onset anchor, repolarization baseline and crossing rule, and incomplete-repolarization behavior. Start with Vmax, upstroke/downstroke, APD50, and APD90. Exercise the landmarks on deterministic waveforms and then validate on representative recordings.
4. Exercise the [NWB export notebook](../examples/notebooks/nwb_export.ipynb) to verify timing, metadata and unit conversion. Check the [local Dandiset export](#export-a-local-dandiset) against the source recordings.

## Headless analysis

The core workflow loads, analyzes, tabulates and saves without a display or
SanPy2 GUI imports. Pandas is a core dependency. IPFX and pyABF may install
Matplotlib transitively. Use `uv sync --extra matplotlib` or
`uv sync --extra plotly` to request the supported plotting dependencies,
or `uv sync --extra gui` for the notebook widgets and both libraries.

## Batch analysis

Use `AnalysisSettings.all_steps()` to run the default batch measurements
on a single recording. Use `AnalysisSettings.all_steps(passive=False)` to
omit both passive roles. For a custom subset, pass the same explicit
settings to both entry points.

```python
from pathlib import Path

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.settings import AnalysisSettings, PassiveSettings, QcSettings
from sanpy2.collection import RecordingCollection
from sanpy2.loading import load_recording

settings = AnalysisSettings(qc=QcSettings(), seal_test=PassiveSettings(role="seal_test"))
run = analyze(load_recording("input.abf"), settings=settings)
print(run.provenance.detection)

collection = RecordingCollection.from_folder(Path("recordings"))
for item in CollectionAnalyzer().analyze(collection, settings=settings):
    print(item.entry, item.error if item.error else item.run.file)
```

For multiple seal-test pulses, pass the desired onset in `pulse_start_s`
to `PassiveSettings`.

### Native collection CLI

The collection script runs native spike detection, passive measurements, QC
and FI by default. Pass `--no-passive` to skip both passive roles.

Edit `ROOT`, `WORKERS`, and `MAX_DEPTH` at the top of the script or supply a folder and worker count explicitly. The default worker count is one. From a Python script that enables processes, guard the entry point with `if __name__ == "__main__":`.

```bash
uv run python scripts/analyze_collection.py
uv run python scripts/analyze_collection.py /path/to/recordings --workers 2
```

## Runnable API examples and schema reference

Use `examples/` for narrative API walkthroughs with editable constants and no
required command-line arguments. Keep operational or development utilities in
`scripts/`. For the collection example, edit `FOLDER` and `MAX_DEPTH` at the top.
Discovery lists matching paths before the example opens each entry.

```bash
uv run python examples/inspect_recordings.py
uv run python scripts/generate_schema_docs.py > docs/schema-reference.md
```

Generate schema tables from the Pydantic models when building documentation.
The generator reports required fields, literal defaults, and runtime-generated
defaults without invoking factories. Avoid editing generated tables by hand.

Run narrative examples against small, generated fixtures in pytest. Assert
important behavior and selected output rather than snapshotting the whole
transcript or requiring a local Dandiset. Use doctest for concise, deterministic
snippets when that improves the narrative. A notebook can reuse the same API
and configuration pattern.


Keep runnable notebooks in `examples/notebooks/` with the examples they teach.
Use MkDocs narrative pages to introduce and link to the notebooks. Scripts and
notebooks should call public APIs directly.

### Filter analysis tables with pandas

```python
tables = run.to_tables()
successful_sweeps = tables.sweeps.loc[tables.sweeps["detection_status"] == "ok"]
file_summary = tables.file
```

The frames are independent of the saved Pydantic models. Empty tables retain
their columns, and nullable fields remain missing rather than becoming zero.

### Interactive sweep browser

Open `examples/notebooks/browse_sweeps.ipynb` for an ABF or NWB sweep browser
with separate voltage and current axes, buttons, and epoch-role markers. From
the project directory:

```bash
uv sync --locked --extra gui
uv run --locked --extra gui jupyter lab examples/notebooks/browse_sweeps.ipynb
```

The optional `gui` extra installs JupyterLab, ipywidgets, Matplotlib, and
Plotly in the project environment. Keep passing `--extra gui` when syncing or
launching to retain the extra. Plotly is available for later examples. The
notebook plots current supplied by the loader and delegates role inference to
the backend.

Use `examples/notebooks/detect_spikes.ipynb` to configure spike detection,
inspect the spike, sweep, and file tables, and overlay saved landmarks.
Both notebooks use `sanpy2.gui.sweep_viewer`. Pass a native run to
`sweep_browser(recording, run)` to start on the first sweep with spikes.
Use `get_preset("spikes").settings` from `sanpy2.native_analysis.presets`
to inspect the default parameters.

Open `examples/notebooks/browse_collection.ipynb` with the GUI extra to browse
a collection. Select a catalog row and click **Open recording**. A remote cache
miss downloads that asset, and a multi-electrode asset prompts for a group.
The notebook also shows an opt-in Python iteration example.

### Logging

To send SanPy2 diagnostics to both the notebook console and a rotating log file,
run this in a setup cell or at the start of a script:

```python
from sanpy2.logging import configure_logging

log_path = configure_logging()
```

The helper returns the log file path. By default it uses the platform’s
per-user log directory and the filename `sanpy2.log`. Pass `log_file` to
choose a different path.

The defaults are INFO and above, about 5 MiB per file, and three backups.
Pass `level`, `max_bytes`, or `backup_count` to change those defaults.
Call the helper once per process. When using multiple processes, give each
process its own file if each one configures logging.

### Verify save and reopen on a recording

From the SanPy2 root, pass an input file and a new destination. Its parent
directory must exist.

```sh
uv run --locked python scripts/check_round_trip.py /path/to/input.abf /path/to/output.zarr
```

The script saves the recording with two independent analysis runs, reopens
both runs, and compares waveform arrays, metadata, epochs, source references,
settings, and results. Zarr arrays and saved results must match exactly.
NWB clocks allow 1e-12 s absolute error. NWB values allow 1e-12 relative
error plus 1e-12 mV or pA for unit conversion. See the [native layout](native-zarr-layout.md) for
the on-disk representation.

For multi-group NWB files, pass `--recording-index` to select a recording.
Use `--waveform-backend zarr` for array storage. The default stores waveforms
in standard NWB. Both options keep analysis results in native Zarr.

### Save recordings or analyze a batch

Use separate destinations for these examples. A plain save is all-or-nothing
and does not run spike detection. The default waveform backend is NWB. Select `waveform_backend="zarr"` for arrays.
NWB waveforms require valid session and sweep timing.

```python
from sanpy2.collection import RecordingCollection
from sanpy2.analysis.batch import CollectionAnalyzer, get_batch_report_df

catalog = RecordingCollection.from_folder("tests/data/abf")
saved = catalog.save("recordings-only", waveform_backend="nwb")
print(saved.get_collection_df())

# Analyze in memory without writing a batch.
report = get_batch_report_df(CollectionAnalyzer().analyze(catalog))
print(report[["entry", "batch_status", "detection_coverage", "detection_excluded_count", "spike_count", "error"]])
```

For individual access, iterate the results and inspect `item.report` and
`item.run`. The report function consumes the iterator. Pass a list if you
also need to retain the runs.

```sh
uv run --locked python scripts/analyze_collection.py /path/to/recordings --output-dir /path/to/new-batch
```

Exhaust the iterator when exporting a batch. The parent process writes
`sanpy2/batch_report.csv` in source order and publishes discovery last.
Use `SavedCollection.open(path).get_batch_report_df()` to inspect the original
attempts. An unreadable file has no recording group. A recording-only
collection returns an empty report. The summary table is independent of
this history.

## Browse, edit and group a saved collection

Run the [native collection notebook](../examples/notebooks/browse_native_collection.ipynb)
for a walkthrough using a temporary copy. The collection API needs a batch
export with a top-level sanpy2.json. Use the recipe in
`scripts/analyze_collection.py --help` to create a fresh export.

```python
from sanpy2.collection import SavedCollection

collection = SavedCollection.open("/path/to/new-batch")
df = collection.get_collection_df()
key = df.sort_values("spike_count", ascending=False).iloc[0].recording_id
recording = collection.read_recording(key)
run = collection.read_run(key)
```

The following example changes the saved recording. Assign real labels for
your experiment. A replacement keeps the same waveform objects and recording
ID. Passing an entire metadata object replaces all annotations. Alternatively,
pass only the fields to edit, as in `store.update_metadata(condition=None)`.

```python
collection.update_metadata(key, animal_id="007", condition="baseline", user_1="left")
df = collection.get_collection_df()
print(df.groupby(["animal_id", "condition"], dropna=False).spike_count.describe())
```

Refresh reads metadata and file summaries without reading waveforms.
Appending a new run keeps the previous selection. To choose a specific
run, use `collection.refresh(selections={key: other_run_id})` with an ID
from `collection.store(key).run_ids()`. Reopen other clients after changing the summary.
For an original acquisition folder, RecordingCollection.metadata_table()
lists unopened inputs and to_table() opens them. These operations do not
select persisted runs.

## Compare native and IPFX spikes

[Native versus IPFX](../examples/notebooks/comparison/native_vs_ipfx.ipynb)
shows raw voltage, both derivatives and command current on linked time axes.
The optional `ipfx` extra is only needed for this comparison. The notebook
calls Allen's extractor directly and keeps its full DataFrame separate from
SanPy2 analysis runs. Start with sweep 10, spike 0 of the bundled macaque recording, or use the bundled ABF example.

```sh
uv run --locked --extra gui --extra ipfx jupyter lab examples/notebooks/comparison/native_vs_ipfx.ipynb
```

## Browse CG562 in the local viewer

With the browser dependencies in the sibling `sanpy2-web/` checkout
installed, run this command from the repository root.

```sh
uv run --no-sync python scripts/native_analysis/browse_cg562.py
```

The browser opens with all three recordings. Select a filename for waveforms
or a table under **Pooled analysis** for NicePool. The first launch creates
`tmp/native_analysis/cg562-zarr/`. Later launches validate and reuse the export.
Add `--export-only` to prepare it without Node or a browser.

## Render figures

Run `uv run --locked --extra gui jupyter lab examples/notebooks/plotting.ipynb`
for a self-contained example. With an existing recording and analysis:

```python
from sanpy2.plotting import matplotlib as plots

figure = plots.plot_sweep(recording, recording.sweeps[0].sweep_id, run)
figure.savefig("sweep.png", dpi=300)
```

Use `sanpy2.plotting.plotly` for interactive `plot_sweep` and `plot_sweeps`.
For FI and sag, use the saved measurements from a run that includes those steps.

```python
from sanpy2.native_analysis.plotting.plotly import plot_fi, plot_passive

plot_fi(run).show()
plot_passive(recording, run, sweep_id=1, role="seal_test").show()
```

Select `role="stim"` for a subthreshold stimulus. The sag segment spans the
voltage minimum and steady voltage when both measurements are available.

## Export a standalone NWB recording

Use a new output path. The writer takes one in-memory current-clamp recording,
including edits. No analysis run, extension, or original source file is needed.

```python
from sanpy2.exporters.nwb import write_nwb
from sanpy2.loading import load_recording

recording = load_recording("input.nwb")
recording = recording.update_metadata(animal_id="007", genotype="WT")
recording = recording.update_acquisition(lab="Example lab")
write_nwb(recording, "corrected.nwb")
```

For a native store use `recording = NativeStore(path).read_recording()`
from `sanpy2.native`. For ABF use `load_recording("input.abf")`.
The ABF header supplies acquisition time, including the 2006 date in
`20191009_0005.abf`. Filenames never supply dates. PyNWB warns and attaches
the local timezone on export when the header has a date without a zone.
When an acquisition log establishes that a naive header time was recorded
in a particular time zone, attach the verified offset before writing.
For example, for a known UTC−04:00 session use the following.

```python
from datetime import timedelta, timezone

start = recording.acquisition.session_start_time
if start is not None and start.tzinfo is None:
    recording = recording.update_acquisition(
        session_start_time=start.replace(tzinfo=timezone(timedelta(hours=-4)))
    )
```

If the entire date is absent, supply the verified aware datetime directly.
Missing sweep offsets also require recovery from acquisition records.
Do not use the current date. The identifier is derived from the contents, so an
unchanged recording always gives the same file.
The writer validates the temporary output with PyNWB, then creates a hard
link at the destination so concurrent exports cannot overwrite existing files.
Use a filesystem supporting hard links.

The standalone file covers one electrode and its normalized sweeps. Standard
subject fields include animal_id as subject_id, age, sex, genotype and strain.
The electrode carries cell_id only when assigned in SanPy2. ABF and NWB imports
leave experimental cell_id empty, including when reopening this export. Keep the native store for SanPy2-specific grouping
labels, original path, epoch annotations and analysis runs. Keep the original
NWB for unrelated content and its exact original representation.

## Export a local Dandiset

Use a new output directory. This example assumes the CG562 subset of DANDI
001261 release 0.250917.2023. Check attribution and license for other inputs.

```python
from pathlib import Path
from sanpy2.collection import RecordingCollection
from sanpy2.exporters.dandiset import DandisetExportConfig, export_dandiset

folder = Path.home() / "data/nwb/dandiset_downloads/001261/sub-CG562"
catalog = RecordingCollection.from_folder(folder)
print(catalog.get_collection_df()[["item_id", "animal_id", "age", "sex"]])
config = DandisetExportConfig(
    name="CG562 current-clamp recordings",
    description="Three recordings derived from DANDI 001261.",
    license="spdx:CC0-1.0",
    source_urls=["https://doi.org/10.48324/dandi.001261/0.250917.2023"],
)
report = export_dandiset(catalog, "tmp/cg562-export", config)
print(report.asset_validation_passed, report.diagnostics)
reopened = RecordingCollection.from_local_dandiset(report.output_dir)
print(reopened.get_collection_df())
Path("tmp/cg562-config.json").write_text(config.model_dump_json(indent=2))
```

For verified corrections use `catalog.update_metadata("R000001", animal_id="...")`
before exporting. Supply an animal ID, sex, age or date of birth, species and
the acquisition timing required by the NWB writer. The config's optional
species fills missing values. Check the subject fields and timing for every
recording. Files retain standard NWB subject fields only. Leave identifier
unset for a new derivative. Contributors are structured records. A local YAML file does not certify archive readiness.

The command-line equivalent accepts a folder, local Dandiset or saved native
collection. The first run needs uvx on PATH and network access to install
the isolated CLI. No DANDI credentials are required.

```sh
uv run --locked python scripts/export_dandiset.py \
    "$HOME/data/nwb/dandiset_downloads/001261/sub-CG562" \
    tmp/cg562-cli --config tmp/cg562-config.json
```

Use `validate=False` or `--no-validate` for offline development. PyNWB still
checks each file. This mode uses local item keys in filenames, skips official
organization, asset validation and the isolated draft schema check and returns None for asset_validation_passed. With
validation enabled, inspect diagnostics even when validation passes. The CLI
returns nonzero on validation failure and leaves the assets for inspection.

### Review source metadata before derivative export

```python
from sanpy2.exporters.dandiset import DandisetExportConfig

candidate = DandisetExportConfig.from_source(folder.parent / "dandiset.yaml")
print(candidate.model_dump_json(indent=2))
```

Review the title, study target, scientific description, publication links,
keywords, attribution, ethics approvals and license for this subset. The source
may cover multiple species or populations. The candidate retains contributor
credit but clears contributor emails and contact roles. After review, supply
the responsible person's actual details and validate the revised config.

```python
# Test address only. Replace with a monitored address before sharing.
config = candidate.with_contact(
    name="Cudmore, Robert",
    email="robert.cudmore@example.org",
    include_in_citation=False,
)
```

Keep the returned config. A matching person is updated in place in the new
configuration, preserving existing citation credit and affiliations. A new
contact defaults to no citation credit. Ambiguous names raise an error.
Do not reuse the source release ID. Each written asset
has passed PyNWB. Inspect `report.asset_validation_passed` and `report.diagnostics`
for the CLI checks. `report.metadata_validation_passed` covers the full draft
schema. Review `metadata_validation_errors` separately from
`archive_metadata_errors` (id, identifier, citation, assetsSummary,
manifestLocation and version). An unregistered derivative normally fails
the latter checks. Skipping external checks returns None for both outcomes.

## Inspect native detection

Run from the repository root with the GUI extra installed. The first two
commands use the same bundled recording, 20191009_0005.abf.

```sh
uv run --locked --extra gui python scripts/native_analysis/inspect_detection.py
uv run --locked --extra gui python scripts/native_analysis/inspect_detection.py --slow
uv run --locked --extra gui python scripts/native_analysis/inspect_detection.py tests/data/abf/2021_07_20_0010.abf --plot 17
uv run python scripts/native_analysis/analyze_folder.py
uv run python scripts/native_analysis/analyze_folder.py ~/data/nwb/001261-draft/sub-CG562
uv run pytest tests/native_analysis
```

Edit [detection_settings.py](../scripts/native_analysis/detection_settings.py)
to change the examples. Both scripts print the effective settings.
`DEFAULT` follows the detector defaults. `--slow` selects `SLOW` explicitly
for every input. Neither script infers settings from a filename. Compare the two settings on the same waveform.

The inspector opens Plotly in the browser. Drag to zoom or use the scroll
wheel. Double-click to reset. Replace `--plot 17` with `--all` to stack
the sweeps. Add `--matplotlib` to use Matplotlib for either view.

The [native notebook](../examples/notebooks/native_analysis/native_detection.ipynb)
demonstrates the Python API. Import directly from
`sanpy2.native_analysis.plotting.plotly` or
`sanpy2.native_analysis.plotting.matplotlib`. Both expose
`plot_detection(trace, events, params)` and
`plot_sweeps(recording, events_by_sweep_id, params, offset_mv=100)`.
Pass the same settings used for detection. The stack adds the increment
by sweep position, leaving the first trace unchanged. Markers receive the
same display offset. Plotly hover reports unshifted values.

The inspector prints all sweep counts and plots the first sweep unless
`--plot` specifies a sweep ID. Zoom or pan either plot to move both time
axes. Orange dots mark accepted onsets at their actual derivative samples,
which can exceed the dashed threshold. Red dots mark peaks. When filtering,
gray curves show the raw signals behind the processed traces.

For counts only, the folder script recursively reads ABF and NWB files
(default folder `tests/data/abf`). It labels groups only for multi-group files and reports sweeps, per-file
totals and a final summary. Failed files are excluded from totals and
produce a nonzero exit after remaining files finish. Neither script saves runs.

Both plotting backends resolve `plots` entries in the native SpikeResult
JSON Schema. A point names its signal and x/y fields. A segment adds x2/y2.
Use `features=["threshold_mv", "peak_mv", "hw50_s"]` to choose overlays
without changing analysis. The detail view defaults to onset, peak, both
derivative extrema, HW50, the fast AHP trough and its half-width. The stack defaults to onset and peak.
Incomplete segments and segments crossing a display boundary are omitted.

Pass `time_range_s=(0.026, 0.045)` to either plot function to send only
that inclusive time interval to the renderer. Without an interval the
Python API displays the whole trace. For Plotly sweeps over 100,000 samples
the inspection script initially displays up to two seconds starting half
a second before the first peak, or at the beginning if necessary. Override
with `--window 5 10` for seconds 5 through 10. This applies to both the
single and stacked views. Counts always cover the full sweep.

## Build the documentation site

The site uses Material for MkDocs, set up in `mkdocs.yml`. Its home page is
`README.md`. Every example notebook runs during the build, and a failing one
stops it. While writing, preview it at <http://127.0.0.1:8000>:

```sh
NOTEBOOK_CACHE=true uv run --locked --extra gui --extra ipfx --group docs mkdocs serve
```

`NOTEBOOK_CACHE=true` reruns only the notebooks you edit. It does not notice
changes to SanPy2, so leave it out for the final build, which takes about a minute.

```sh
uv run --locked --extra gui --extra ipfx --group docs mkdocs build --strict
```

Git ignores the result in `site/`. Add a new page to `nav` in `mkdocs.yml`.
Give a notebook cell that opens an interactive browser the `browser` tag, since
its buttons need a running Python. [docs_hooks.py](../scripts/docs_hooks.py)
points links to files outside `docs/` at their page or at GitHub.

## Regenerate issue definitions

`issue_table()` lists general definitions. The run's issues table contains
the individual occurrences, affected features and explanations. Regenerate
the [published reference](native-issues.md) from the repository root.

```python
from pathlib import Path
from sanpy2.native_analysis.issues import issue_table
from sanpy2.native_analysis.reference import write_reference

write_reference(Path("docs/native-issues.md"), issue_table())
```
