# Native Zarr layout

Use one Zarr v3 hierarchy per recording, with either numeric Zarr arrays or one standard NWB file for waveforms. A collection can reference many recording stores. A store can hold multiple analysis runs, each referencing the same recording. This provisional storage layout is implemented by the local Python reader and writer. Its interoperability contract remains provisional.

## Save and reopen in Python

```python
from pathlib import Path

from sanpy2.native_analysis.analyzer import analyze
from sanpy2.loading import load_recording
from sanpy2.native import NativeStore

recording = load_recording(Path("input.abf"))
run = analyze(recording)
store = NativeStore(Path("output.zarr"))
store.create(recording)
store.append_run(run)

reopened = store.read_recording()
restored_run = store.read_run(run.run_id)
```

Use a new store path when creating a recording. To inspect an existing
store, use `run_ids()` to list its runs or `read_metadata()` to read metadata
without loading waveform arrays. See the [round-trip exercise](development-workflows.md#verify-save-and-reopen-on-a-recording)
for a CLI that verifies both waves and results.

## Choose the waveform representation

Use `store.create(recording)` for standard NWB/HDF5 waveforms, or specify
`waveform_backend="zarr"` for Zarr arrays. RecordingCollection.save and
CollectionAnalyzer.analyze share this default. The CLI accepts
`--waveform-backend zarr`. Missing required timing fails NWB export explicitly.
Both store the samples once. A batch has a root `sanpy2.json`,
`sanpy2/collection.csv`, optional `sanpy2/batch_report.csv`, `sanpy2/schemas/` and
independent stores in `recordings/`. Resolve output paths from the batch root.

For each recording, inspect `waveform_backend` in its own `sanpy2.json`.
For `zarr`, follow the array links below. For `nwb`, arrays are empty.
Read the required sweep attribute `nwb_waveforms`. Its `response` and
`command` give the final series `name` and independent `sample_count` under
acquisition and stimulus/presentation respectively. A missing stimulus is
represented by a null command. Regenerate NWB stores lacking these references.
Open `nwb_path` (recording.nwb), check its identifier against `nwb_identifier`
and match intracellular recording row IDs to sweep IDs. Apply NWB conversion
and offset before scaling volts to mV and amperes to pA. Subtract the response
start from both session clocks. Allow floating-point roundoff.
NWB export requires session and sweep timing.

The NWB is a snapshot at creation. Native reads take only the signals from
it. Edits, original provenance, epoch annotations, schemas and analysis stay
in the native hierarchy. Export the reopened recording to a new NWB to
include later standard metadata edits. Summary reads never open the NWB.

## Paths written by SanPy2

| Key or group | Contents |
| --- | --- |
| `zarr.json` | Root Zarr group metadata. Attributes include the SanPy2 format identifier and layout version, recording ID, ordered sweep IDs, and saved run IDs. Readers can discover supported content without listing storage keys. |
| `sanpy2/recording/zarr.json` | Experimental metadata, acquisition metadata and original ingest provenance. |
| `sanpy2/recording/sweeps/<sweep_id>/zarr.json` | Sweep acquisition clock, amplifier settings and epoch rows, with explicit time and sample bounds where available. |
| `sanpy2/recording/sweeps/<sweep_id>/voltage_time_s` | 1-D response timestamps in sweep-relative seconds. |
| `sanpy2/recording/sweeps/<sweep_id>/voltage_mv` | 1-D voltage samples. |
| `sanpy2/recording/sweeps/<sweep_id>/current_time_s` | 1-D stimulus timestamps in sweep-relative seconds. |
| `sanpy2/recording/sweeps/<sweep_id>/current_pa` | 1-D stimulus samples. |
| `sanpy2/analysis/runs/<run_id>/zarr.json` | Run metadata, effective detection parameters, provenance, and results schema version. |
| `sanpy2/analysis/runs/<run_id>/tables/*.csv` | UTF-8 CSV tables for file, sweeps, spikes, passive, and native QC, FI, FI steps and issues. A zero-row table still has headers. |
| `sanpy2/schemas/` | Versioned JSON Schema documents generated from the Pydantic models. Run metadata identifies the schema for its detection parameters and each result table. |

Each waveform array has its own length and uses the `sample` dimension. The time and value lengths within a signal must match. Separate per-sweep arrays handle variable-length sweeps without padding. Read dtype, dimensions, shape and chunk encoding from each Zarr array’s own metadata. Current arrays are both absent when the command is unavailable. Multiple runs can be appended by a single local writer. The standalone `sanpy2-web` application demonstrates a static HTTP reader.

## Discovery for static clients

This section defines the layout 2 client contract. Check `format == "sanpy2"`
and `layout_version == 2` before interpreting links. Dispatch on `kind`
(`collection` or `recording`). Check the selected run's results version
separately before interpreting measurements.

Start with `sanpy2.json` at a batch root or inside one recording store.
It identifies the kind, layout version, producing package version and its
own JSON Schema. Resolve all links against the directory containing that
discovery document. The original source locator is provenance and does
not participate in navigation. Zarr v3 uses its own `zarr.json` files.

### Collection

1. Read the collection index, then fetch `tables.collection.path` and
   `tables.collection.schema_path`. These three requests suffice for
   browsing any number of rows. No per-recording requests are necessary.
2. Preserve every column when parsing. Use `gui_visible_by_default` only
   to initialize the visible columns. Sorting does not change a row's
   recording_id, run_id or discovery_path.
3. Follow the selected row's discovery_path. Confirm the recording ID
   and use the run with the matching run_id. Never assume the last run.
   A blank run_id means no selected run. Plot the waveform without markers.
   For a selected run read `detection_status` before interpreting an empty
   spike table. A failed sweep has no valid count.
4. Use optional `tables.batch_report` for `batch_status`, errors and original output
   paths. Its run IDs identify the original batch jobs. A refresh affects
   only the derived collection CSV.

Each saved row requires a nonblank recording ID unique within the collection,
a nullable run ID scoped to that recording and a relative discovery path
inside the collection ending in `/sanpy2.json`. Resolve that path from the
collection index even when the CSV lives in a subdirectory. Resolve the
recording's own links from its index. Preserve opaque IDs as strings.
The live catalog's `selection_key` has no persistent meaning.

Display filename first. Initially suppress columns containing only nulls
and those marked hidden, including the original source. Offer a way to reveal
all columns. The `gui_*` hints never govern export or analysis.

The batch writer flushes the report after each job and publishes the
index after the iterator completes. Incomplete jobs can leave a partial
report without a browsable collection.

### Recording

- Read the attributes object from the Zarr group metadata at attributes_path.
  Look up each attribute in schema_paths, including source, acquisition and
  experimental_metadata. Sweep entries give the ID, attributes_path, and each available
  array's group-relative location from the recording root and physical units.
- Sweep attributes contain epochs, sweep_acquisition and optional nwb_source. Look up
  each using its name in the recording schema_paths. Nested epoch rows,
  DANDI provenance and NWB calibration definitions are included in JSON
  Schema `$defs`. Follow local references within the same schema document.
- Read a run's attributes_path and validate its attributes using that run's
  schema_paths.run_attributes. Each table has a path and schema_path. The
  analysis_run schema describes the logical result after joining these
  tables. The file table contains one derived summary. For native runs,
  attach events to sweeps by sweep ID and diagnostics by owner and IDs.
  Preserve issue_id order within each owner. A successful sweep with no
  spike rows uses an empty tuple. Skipped and failed sweeps use null.

### Plot a sweep

Select by `sweep_id` within the recording. IDs may start at one or have
gaps. For Zarr waveforms, open the array roots named by `sweeps[].arrays` using a Zarr v3 reader.
Pair `voltage_time_s` with `voltage_mv` and, if present, `current_time_s`
with `current_pa`. Use each signal's own time axis. Epochs in
`attributes.epochs.epochs` span [start_s, stop_s) in sweep-relative seconds.

Filter the selected run's sweeps and spikes tables by the same sweep ID.
Plot `threshold_s` against `threshold_mv` for each matching spike.
Each spike includes `threshold_sample`, its zero-based onset index in the voltage trace.
A sweep with no spikes still has a waveform.

### CSV encoding

The CSV files use UTF-8 with headers, comma separators and double-quote
escaping. A schema describes one decoded row. Blank cells encode null,
including unavailable measurements. Preserve string IDs and leading zeros.
Decode numbers and booleans by their schema, including nullable types. Boolean text is `True` or `False`. Test for blanks before numeric conversion.
An empty result table contains just the header. Empty result strings are
reserved for null. The native reader validates column order and row widths.

## Compatibility history

Layout 2 moves SanPy2 content under one `sanpy2/` namespace and declares
the waveform backend. Regenerate layout 1 development stores from source.
The collection table now allows a blank run_id. Batch exports link
batch_report.csv in place of manifest.csv. Storage layout remains 2.
Regenerate older analysis batches to use the current reader.
The collection and pooled tables gained `species`, moved from the acquisition
metadata, and `accept`. Regenerate older collections and recording stores.

During pre-release development the reader supports native layout 2 and
native results schema 15. A mismatch rejects the requested run, including
summary-only reads. Waveforms and recording metadata can still be opened
independently when the layout matches.

| Results version | Change | Status |
| --- | --- | --- |
| 6 | Before SanPy2 software provenance | Regenerate results |
| 7 | Requires sanpy2_version and sanpy2_git_commit on AnalysisRun. The commit may be null. CSV tables are unchanged. | Regenerate results |
| 8 | file.csv spike_count is null when analyzed_sweeps is zero. Successful zero-spike results remain numeric zero. | Regenerate results |
| 9 | Engine-specific schema snapshots, native per-step provenance, hierarchical results and linked diagnostics. | Regenerate results |
| 10 | Native passive rows with role-specific settings, provenance and issues. | Regenerate results |
| 11 | Native QC settings, provenance, measurements and issue links. | Regenerate native runs |
| 12 | Sweep spike intervals, stimulus responses, FI summary, fit settings and diagnostic links. | Regenerate native runs |
| 13 | General trough coordinates, slope ratio, trough window and command transition diagnostics. | Regenerate results |
| 14 | Sweep detection_status and separate success, failure and exclusion counts. | Current for native runs |

The version identifies the stored run as a whole. It covers run attributes,
linked settings and typed CSV tables. The writer links to schema snapshots
under `sanpy2/schemas/v15/native/`. Regenerate older runs and collections in fresh stores.
Layout 2 waveform access remains independent of run compatibility.
Collection rows and pooled file rows use `detection_coverage`. Only the batch
report includes `batch_status`. See [detection outcomes](backend-design.md#detection-outcomes).
Native `spikes.csv` contains `isi_s` and `instantaneous_frequency_hz` for
each consecutive pair on the later spike. Native `fi.csv` has one row when
FI was requested. Join its issues using owner `fi` and null sweep, epoch
and spike IDs. Native `fi_steps.csv` links measured pulses to sweep and epoch
IDs, with issue owner `fi_step`. Average rates at each distinct current
among rows marked `included_in_fi_fit` to recover the regression points.
Native `qc.csv` has one row per eligible sweep when requested, including
partial results. Join diagnostics on run, recording and sweep ID with owner
`qc`. The two optional baseline IDs are local to that sweep. Sweep-edge
windows have no baseline ID.
Native attributes hold effective settings and per-step software provenance.
Native passive rows identify the local pulse by sweep and epoch ID. Each sweep
has at most one result per role. The settings and step provenance keys are
`seal_test` and `stim_passive`. Link passive issues using owner `passive` and
the same sweep and epoch IDs. A missing pulse row may reflect an absent
role, a spiking stimulus or an unrequested analysis. Inspect settings,
sweep diagnostics and the epoch table. For native snapshots, `analysis_rows()` supplies the same scalar data to CSV
and pandas. The reader checks row IDs, onset epochs, owner links, sweep
outcomes and derived file counts. `read_metadata(run_id=...)` only needs
the summary and attributes. Multiple engines can share the recording.
The snapshots help external readers interpret data.
SanPy2 validates using its installed models, exact CSV headers and link checks.

Document each change in stored meaning or fields here and test the version
gate. Do not substitute current software identity for missing history.

Native result schema 15 saves the onset epoch’s `epoch_id` and `epoch_role`
on each spike. It separates sweep `detection_status`, recording
`detection_coverage` and job `batch_status`. Regenerate
older results in fresh stores. NativeStore can still load the waveforms from
layout 2 recordings independently of the saved analysis. Rebuild collections
whose recording summaries still contain rheobase and FI slope. Both measurements
belong in the pooled `fi` table.

## Editing annotations

`store.update_metadata(condition="baseline", animal_id="007")` validates
and saves just the recording annotations. Pass None to clear a text value. This
does not modify saved analysis runs. Reopen the recording to see the changes
in an already loaded session. The original locator is retained even when
the source file moves or disappears.

## Pooled collection tables

For analyzed collections follow `sanpy2.json` entries `tables.pooled_file`,
`pooled_sweeps`, `pooled_spikes`, `pooled_passive` and `pooled_epochs`. Native batches also
publish `pooled_qc`, `pooled_fi_steps`, `pooled_fi` and `pooled_issues`.
The step table records individual current responses. The FI table records
the fit and observed rheobase once per analyzed recording.
Each link names a CSV in `sanpy2/pooled/` and its own JSON row schema.
Each selected run contributes its measurements and recording epochs.
Rows include current experimental annotations for direct plotting, with
`item_id` for cross-table selection and `row_id` unique inside each pool.
Empty tables retain headers. A recording-only save omits these links.

A pooled CSV of 1 MB or more also has a gzip copy, linked by the optional
`gzip_path`, for example `sanpy2/pooled/spikes.csv.gz`. It holds the same bytes
as the CSV, which is always present and authoritative. Readers may use either
and must fall back to the CSV. Call `saved.refresh_nicepool_defaults()` to add
the copies to an older collection without opening recordings.

The duplication is intentional. Thin clients can read one table without
requesting individual recording stores. Stored runs and recording metadata
remain authoritative. Refresh rebuilds enriched CSVs without reading signals.
Collection column preferences are stored in the collection schema snapshot.
Use `collection.set_column_visible("source", False)` or
`collection.set_column_visibility({"animal_id": True, "condition": True})`.
They affect initial presentation only. Every field remains in the CSV.

### Tables added by a script

`SavedCollection.save_file_table("example", ...)` adds `tables.pooled_example` with the
same three links: `sanpy2/pooled/example.csv`, `sanpy2/schemas/pooled_example.json` and
`sanpy2/nicepool/example.json`. It has at most one row per analyzed file, with
`row_id` equal to `item_id`. The columns are the shared pooled columns followed
by those the script defined. Unlike the built-in tables, refresh cannot rebuild
the values. It updates shared columns and removes rows whose `run_id` is no
longer selected. Readers must accept `pooled_` entries they do not recognize.

### NicePool workspaces

For each pooled table, resolve its optional `nicepool_state_path` relative to
the collection's `sanpy2.json`. For example, `tables.pooled_spikes` points to
`sanpy2/nicepool/spikes.json`. Pass the complete JSON to NicePool after setting
the table data. The component owns its state version. Missing presentation
state never prevents reading a CSV. A recording-only collection can retain
runner overrides before the first analysis publishes pooled table links.

A pooled link may also have `nicepool_presets_path`, for example
`sanpy2/nicepool/spikes.presets.json`. The file is an ordered array of
NicePool version 1 presets. Each object contains `schemaVersion`, a unique
`name` and a full `state` with four plot slots. Register the initial layout
as Default, followed by these additional presets. Use the order of pooled
links emitted by the writer for the table menu. The first entry is file.
