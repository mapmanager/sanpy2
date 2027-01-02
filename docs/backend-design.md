# SanPy2 backend design

SanPy2 loads whole-cell current-clamp recordings, measures responses and
stores reproducible analysis runs. This guide describes which object owns
each result and what changes when a recording is analyzed again.

## Package responsibilities

| Module under `sanpy2` | Responsibility |
| --- | --- |
| `loading`, `loaders` | Open ABF and NWB sources and discover DANDI assets |
| `recording`, `epochs` | Represent traces, sweeps, annotations and stimulus intervals |
| `analysis.epoch_inference`, `analysis.protocol` | Identify shared pulse families and assign roles |
| `native_analysis` | Validate settings, measure responses and build run snapshots |
| `collection`, `analysis.batch`, `analysis.pooling` | Catalog recordings, run jobs and combine tables |
| `native`, `exporters.nwb` | Persist native stores and export standalone recordings |
| `plotting`, `native_analysis.plotting`, `gui` | Display waveforms and results |

The [notebooks](../examples/notebooks/README.md) and Python viewers use the
same backend as scripts. The standalone TypeScript browser in the sibling `sanpy2-web/` repository
reads published collections. Only the [comparison notebook](#independent-spike-comparison)
uses Allen IPFX. See [upstream references](upstream-references.md) for dependencies.

## Recording data model

A `Recording` owns ordered sweeps. Each `Sweep` has a voltage response
and an optional current command. Each `Trace` pairs samples with a NumPy
time array. Command and voltage can have different sampling rates and
lengths. See [acquisition clocks](#acquisition-clocks-and-standalone-nwb-export).

Use source sweep IDs for lookup. The position in a tuple can differ from
the ID. Within each sweep, an `EpochTable` partitions time into intervals
with inclusive starts and exclusive stops. An epoch's waveform type
describes shape, while its role describes experimental purpose. Unassigned
intervals can have an unknown role. Epoch IDs are local to one sweep.

ExperimentalMetadata contains recording-wide annotations. Its fields become
columns in the collection table and every pooled table. AcquisitionMetadata
holds session and hardware details that stay with the recording.
SourceProvenance identifies the original source independently of waveform storage.
Both models use the same flat fields for every loader. Their schema titles and
categories group shared fields separately from NWB details. An NWB heading
describes a field group and does not identify the recording's original format.

| Field | Set at NWB load from | Meaning |
| --- | --- | --- |
| animal_id | `subject.subject_id` | Animal within the dataset |
| species, age, sex, genotype, strain | Same-named `subject` field | Subject attributes as reported |
| slice_id, cell_id | Not set | Slice within the animal, cell within the slice |
| cell_type, region | Not set | Reported cell type and anatomical region |
| condition, treatment | Not set | Experimental state, e.g. baseline or vehicle |
| user_1 to user_3 | Not set | Opaque labels defined by one experiment |
| accept | Not set, starts as True | User decision to use the recording. SanPy2 never filters on it |

SanPy2 loads, analyzes, saves and pools a recording the same way whether accept
is True or False. A script that should skip a recording must select on it.

Other than accept, a field missing from the file stays null. ABF supplies none of these fields.
SanPy2 never infers labels from paths or free text. Set the remaining fields
with `update_metadata()`.
One NWB file can yield several electrode groups with distinct recordings.
Each has one metadata object for all its sweeps.

Within a dataset, group slices by animal_id and slice_id and cells by all
three IDs. IDs are strings and can recur in repeated recordings. The caller
defines dataset boundaries. No uniqueness check runs on a single model.

The shared field_info() docstring in schema.py defines presentation hints.
Category groups fields. Axis labels describe plot quantities. Initial visibility
only affects the viewer. Hidden columns remain available for analysis,
persistence and full exports. Validated recording edits return a replacement
object. Saved runs and historical settings stay immutable.

### Interactive reads

`Recording.get_sweep(id)` and `AnalysisRun.get_sweep(id)` use the source sweep
identifier. `CollectionTable.from_recording(recording, run=run)` gives a loaded
recording a one-row catalog without writing a collection. To inspect a saved
recording without loading samples, use `NativeStore.read_recording_metadata()`
for acquisition, source and experimental metadata. The existing
`read_metadata()` returns a summary row.

Detection and both Python plotting backends use
`sanpy2.native_analysis.filtering.compute_dvdt(trace)` for mV/ms. Pass
`voltage_mv=filter_voltage(trace, parameters)` to differentiate filtered
samples on the same clock. The standalone Viewer computes the raw derivative
locally. Neither waveform backend needs a stored derivative.

`run.get_rows("spikes", sweep_id=17)` builds only the requested Pydantic rows.
Use `row.model_dump(mode="json")` for scalar transport and
`run.get_schema("spikes")` for the matching JSON Schema. Scoped issues include
only owners on that sweep. The file and FI summary tables are recording-wide.
Bulk DataFrames and native export use the same row definitions and projections.

## Loading and epoch inference

Use `sanpy2.loading.load_recording(path)` to open a local ABF or NWB recording.
Files with multiple recording groups require an explicit zero-based
`recording_index`. Use `load_recordings(path)` to get all groups in loader
order. Analysis code should use the recording's source metadata to identify
its NWB electrode.

Both entry points infer epoch roles by default. Pass `infer_epochs=False`
to inspect the loader's epoch table before inference or to avoid applying the
shared pulse conventions to a different protocol. When inference splits an
imported ABF epoch, the new intervals retain the original epoch's source
sample bounds and waveform type. Their sweep-relative start and stop describe
the derived intervals.

`NwbLoader.open_recordings()` yields separate current-clamp groups by electrode. Each sweep retains its source series identity, starting sample, sample count, session origin, and intracellular row ID where present.

NWB current-clamp ingest applies the declared conversion and offset and
normalizes command values to pA. For series with default conversion 1 and
offset 0, a magnitude over 20,000 pA flags a possible mislabeled command.
Within an electrode group, SanPy2 treats flagged samples as raw pA only
when the largest flagged raw magnitude exceeds 20 and is at most 20,000.
This is a whole-cell ingest heuristic: interpreting that peak as nA would
exceed the bound. Flat zero commands share the inferred scale. Ambiguous
cases raise an ingest error. Explicit conversions and offsets take precedence.
The source metadata and effective transform are retained per sweep in Zarr. Calibration leaves the input file unchanged.

### Cross-sweep pulse families

`infer_epoch_roles(recording)` uses eligible sweeps from a single recording.
It preserves imported boundaries where possible and identifies command
plateaus using a default edge tolerance of 0.1 pA and minimum duration of
1 ms. The initial plateau supplies holding current.

- A unique aligned family with varying increments is `stim`. Its timing
  identifies the zero-current member even when the command remains flat.
  Splitting that interval can change local IDs of other pulses.
- A fixed hyperpolarizing family across at least two eligible sweeps is
  `seal_test`, including when there is no stimulus family. A negative
  step on one sweep alone cannot distinguish these roles.
- Ambiguous families remain unresolved. `assign_epoch_role` supports
  explicit assignment from known protocol timing.

Use `recording.epoch_table(role=["stim", "seal_test"])` for inspection and
`sweep.epochs.by_role("stim")` for local lookup. A sweep can have no
matching epoch. For repeated roles select the pulse by start time.
See [passive measurements](native-analysis.md#passive-measurements).

### Incomplete NWB responses

The NWB loader trims trailing NaNs and retains the declared response length.
`Sweep.loader_issue` compares that source span with the retained voltage length.
This works after reopening a native store without duplicating a stored flag.
Different command and response sampling rates alone do not imply data loss.
Existing validation still handles internal gaps and unusably short responses.

Exclude truncated responses before identifying families across sweeps. Preserve
their order, IDs, available voltage, full command and existing epoch annotations.
The remaining sweeps determine roles, including aligned zero-current stimuli.
If no sweeps qualify, leave the recording unchanged.

A native run records one `truncated_voltage_response` issue per affected sweep
under the loader group. The status is `excluded` even before detection. Neither
passive role nor spike detection runs on that sweep. Its null spike count
contributes to neither successes nor failures. Regenerate
old runs whose exclusions disagree with the source.

## Analysis runtime

[Scientific definitions](native-analysis.md) describe the measurements.
[Settings](settings.md) lists the defaults, and `native_analysis/presets.py` holds
reusable configurations.

Use `sanpy2.native_analysis.analyzer.analyze(recording, settings)` for an
in-memory run. Omitting settings uses native detection defaults.
`AnalysisSettings` in `native_analysis/settings.py` groups the effective
detection parameters and optional requests for seal tests, stimulus
passive responses, QC and FI. Set an optional step to `None` to disable it.

Use `AnalysisRun.model_json_schema()` to inspect the nested snapshot and
`ROW_MODELS["spikes"].model_json_schema()` from `sanpy2.native_analysis.tables`
to inspect the corresponding flat spike table. Class docstrings supply the
model descriptions. Field metadata defines units, constraints and overlay
coordinates. The [generated schema reference](schema-reference.md) documents
the fields. Flat measurement rows keep issues in a separate table.

```python
from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.settings import AnalysisSettings

recording = load_recording("tests/data/abf/2021_07_20_0010.abf")
run = analyze(recording, AnalysisSettings(detection=DetectionParameters(dvdt_threshold=20)))
sweep = run.get_sweep(17)
tables = run.to_tables()
summary = recording.to_row(run=run)
```

A run records source provenance, recording and run IDs and analyzer.
Each executed step records its own UTC start time, package version and
available checkout commit. For example, inspect `run.provenance.detection`. The run retains
no waveform arrays. Each sweep owns its spikes. Recorded spikes extend
the trace result with the epoch containing the onset. Use source sweep
IDs for lookup.

| Session method | Requires successful spike detection on the sweep | Result |
| --- | --- | --- |
| `analyze_spikes()` | No | Accepted spikes for the entire sweep |
| `analyze_passive()` with seal-test settings | No | One selected seal-test pulse |
| `analyze_passive()` with stimulus settings | Yes | One selected stimulus without spike onsets |
| `analyze_qc()` | No | Raw voltage statistics |
| `analyze_fi()` | Yes | Stimulus steps and recording summary |

Each rerun replaces its step's settings, results, issues and provenance.
Rerunning spikes also clears both stimulus passive and FI analysis.
Seal-test and QC results survive redetection. Neither gates spike detection.
An onset determines the spike's epoch even if the waveform crosses its end.

### Independent reruns and persistence

```python
from pathlib import Path
from sanpy2.native import NativeStore
from sanpy2.native_analysis.analyzer import AnalysisSession

session = AnalysisSession(recording, run)
updated = session.analyze_spikes(DetectionParameters(dvdt_threshold=15))
store = NativeStore(Path("example.zarr"))  # use a new path
store.create(recording, waveform_backend="zarr")
store.append_run(run)
store.append_run(updated)
restored = store.read_run(updated.run_id)
assert restored == updated
resumed = AnalysisSession(store.read_recording(), restored)
```

A session holds the latest immutable snapshot. The functional API accepts
the previous run explicitly, for example
`analyze_spikes(recording, parameters, run=run)`. Each rerun receives a new
run ID. Save only the snapshots you want to retain.

## Results and issues

`run.get_sweep(sweep_id)` resolves a sweep by source ID. `run.file` derives
totals from the sweep results. A detector `ValueError` becomes a sweep issue
and other sweeps continue. Model validation errors propagate.

`run.to_tables()` returns independent file, sweeps, spikes, passive, qc, fi_steps, fi and issues frames.
Every row includes recording and run IDs. Issues identify the owner
(run, sweep, pulse, spike, QC, FI step or FI summary), applicable IDs and an owner-local index. Spike rows retain the original
plot metadata in the row schema. A run can be displayed with
`plot_run(recording, run, sweep_id=17)` in either backend. Omit the ID for
the stack. Failed sweeps cannot be plotted as silent detections.

`issue_table()` lists general definitions. The run's issues table contains
the individual occurrences, affected features and explanations. See the [issue reference](native-issues.md).

`AnalysisIssue.code` uses `IssueCode` string values. Filter on the code
and optional `boundary` (`next_onset`, `sweep_end`, or `measurement_window`).
The description supplies human-readable context. For a missing prerequisite,
`dependency` names its field, such as `fast_ahp_mv` for a missing
`fast_ahp_hw50_s`. An error means that measurement is unavailable.
A warning retains the measurement. Neither excludes the spike.

## Detection outcomes

A sweep's `detection_status` is `ok` even when detection finds zero spikes.
The other outcomes have a null spike count. A loader exclusion (`excluded`)
takes precedence over disabled detection (`not_requested`). A detector error
produces `failed`. Read the sweep's issues for the explanation.

Recording and batch summaries derive `detection_coverage` from attempted sweeps.

| Successful attempts | Failed attempts | Coverage | Spike count |
| --- | --- | --- | --- |
| Some | None | `complete` | Sum of successful sweeps |
| Some | Some | `partial` | Sum of successful sweeps |
| None | Some | `failed` | Null |
| None | None | `not_run` | Null |

With a selected run, `detection_success_count`, `detection_failure_count` and
`detection_excluded_count` are integers. A QC-only run has zero attempts.
Without a selected run all three counts are null and coverage is `not_run`.

The batch report records execution separately. A job can finish in memory
(`batch_status="analyzed"`) or on disk (`"saved"`) even if every detection
attempt failed. Execution failures set `batch_status="failed"` and `error`.
QC, passive and FI outcomes do not affect detection coverage.

## Collections and batch execution

| | RecordingCollection | SavedCollection |
| --- | --- | --- |
| Represents | Original files | A SanPy2 Zarr on disk |
| Metadata edits | In memory until `save()` | Written immediately |
| Analysis | None | Read, added and cleared |
| ID for one recording | item_id, such as R000001 | recording_id |

`RecordingCollection.from_source()` accepts a local folder, a downloaded
Dandiset (identified by dandiset.yaml), or a versioned DANDI URL with an explicit
cache directory. `metadata_table()` exposes one row per source asset without
opening waveform data. A catalog-scoped `selection_key` resolves a row
independently of its display order. Opening a selection yields recording groups
for that asset. Iteration opens one asset at a time, and `to_table()` opens all
assets to obtain one row per group. Sweep counts and electrode identities
remain unknown when the catalog cannot supply them without opening the file.
SavedCollection reads those fields from the exported summary.

`RecordingCollection` is a source catalog. Its resolved `get_collection_df()`
has one row per recording group. The catalog position determines `item_id`
before sorting, with a group suffix for additional groups. This key is local
to the collection. Use recording and run IDs for scientific provenance.

A RecordingCollection stores only explicit edits by source entry and recording
group. Use the item ID from get_collection_df(). An edit opens the selected
entry to validate its group and current metadata. It leaves source files alone.
`clear_metadata(item_id)` resets every field in memory, including values copied by
the loader. accept returns to True and the others to null. It opens the entry
only to check a key with a group suffix. Clear before setting fields to be sure
that nothing else remains.
Subsequent opens, worker processes, native saves and NWB exports apply the
overrides. The lightweight metadata_table() lists assets before group resolution. It shows
edits to the first group, but not values that only the file contains.
A CollectionSession takes the edits present when it first opens a recording.
Edit through the session after that.
Existing BatchResults remain snapshots. Save a native collection to retain edits
across sessions. Recreating the catalog from source starts a new session.

Native batches use `AnalysisSettings.all_steps()` for detection, both passive
roles, QC and FI. The collection CLI uses the same factory with
`passive=False` for `--no-passive`. The direct `analyze(recording)` default
remains `AnalysisSettings()` for spike detection alone.

Use `sanpy2.analysis.batch.CollectionAnalyzer` to analyze local collection entries. Serial execution is the default. Opt-in spawn-based processes open and analyze independent recordings inside each worker, so workers never share PyNWB handles. Results are yielded in catalog order in bounded groups. Ordinary recording-level failures produce a result with a diagnostic and allow the batch to continue. Supply output_dir to save native stores and a batch report. Remote downloads remain explicit and can be cached before submitting local analysis jobs.

`CollectionAnalyzer.collect(catalog)` keeps one fragment per analyzed item
(summary, selected run and epochs) and a separate original attempt report.
It releases waveform arrays. `update_metadata(item_id, treatment="Drug")`
and `replace_run(item_id, run)` replace one fragment. Request
`get_pooled_tables(item_id)` for the changed rows or omit the ID for fresh
full snapshots. A GUI can replace that item's rows, including removing
obsolete spikes, without detecting again. Selection keys identify rows only
within a pool. A spike index can denote a different event after reanalysis.

`analyze(..., output_dir=...)` streams a separate batch directly to disk.
It does not consume edits on an earlier in-memory BatchResults. For durable
edits use SavedCollection.update_metadata with the persisted recording ID.
Refresh after independent store edits or to change the selected run.

Batch output uses a new local directory per invocation. Each asset is opened
once and its recording groups are analyzed independently. Complete native
stores are moved into place before the corresponding batch report row is
written. Group indices are zero-based within an asset. The report records
source-level failures separately and locates successful stores by relative
path. Existing batch output directories are preserved.

The batch report describes attempts, including failed jobs. The collection
summary describes saved recordings and their selected runs. These two
indexes serve different purposes from the pooled measurement tables.

### Local copies of a published Dandiset

`RemoteDandiset.from_url(url).download_all(data_dir)` writes the published
layout to `data_dir/<identifier>/`, including `dandiset.yaml` and `assets.yaml`.
The remote cache used by `from_source(url, cache_root=...)` stays separate: it
fetches single assets lazily and names them by asset ID.

`from_url` accepts a web URL or an identifier and resolves the latest published
version when none is given. Drafts are rejected because their files can change.
A browser has no urllib network access. It passes its own `open_url` for the
listing, asks `RecordingCollection.locate_remote(entry)` for the cache path, size
and URL, and writes the file there itself. Opening then finds a complete cached
file, so transfer progress and cancellation stay outside SanPy2.

Each NWB file is verified against the SHA-256 in the published manifest.
A repeated call keeps verified files and fetches the rest. It never overwrites
a differing file or mixes versions. `dandiset.yaml` is written last.

`from_local_dandiset()` uses `assets.yaml` from a released version to restore
the DANDI download URL and asset ID. Remote and local ingest therefore record
the same source. Loading checks the file size, not the SHA-256, so repeated
opens stay fast. A size mismatch logs a warning and keeps the local path.
Drafts can change on the archive and also keep the local path.

## Pooling

`sanpy2.analysis.pooling` reuses the eight run tables and adds epochs
from the recording. An unrequested measurement produces no rows in its
measurement table. Sweep and file rows remain available.

| Table | One row per |
| --- | --- |
| `file` | Recording with its selected run |
| `sweeps` | Sweep, including excluded and silent sweeps |
| `epochs` | Epoch, including pulses without spikes |
| `spikes` | Accepted spike |
| `passive` | Measured pulse identified by sweep and epoch |
| `qc` | Sweep QC result |
| `fi_steps` | Measured stimulus step |
| `fi` | Recording FI summary |
| `issues` | Issue occurrence on its owner |

Native results schema 15 requires both `epoch_id` and `epoch_role` on each
recorded spike. Both come from the epoch containing the threshold time,
even when the peak crosses an epoch boundary. Filter pooled spikes by
`epoch_role` (`stim`, `baseline`, `seal_test`, or `unknown`) without an epoch
join. Regenerate older collections in fresh stores.

Join by `item_id` within a collection. Add `sweep_id` for sweep results
and the local `epoch_id` for pulse comparisons. Joining spikes and passive
rows on sweep alone repeats each spike for every measured pulse. Summarize
each table at the intended observation level before combining them.

A recording UUID persists in storage and validates run ownership. Reimporting
a source can assign a new UUID. Biological identifiers such as `cell_id`
are optional annotations. They never determine collection membership.

## Native persistence

The [native layout](native-zarr-layout.md) defines discovery, storage paths,
schema versions and compatibility. Analysis lives in native Zarr regardless
of which waveform backend is selected. Standalone NWB exports contain
recordings only.

NWB is the shared default for new native waveform stores. Zarr arrays remain
an explicit option for recordings without valid acquisition timing. Readers
follow the stored backend independently of the current writer default.

RecordingCollection.save stages a new directory and publishes it only after
every group is saved. It skips detection and produces no batch report.
SavedCollection.read_run returns None until a run is selected. Appending a
run and selecting it are separate operations. Both save paths use the same
recording writer and collection summary projection.

SavedCollection.update_metadata updates one authoritative store and replaces
the cached and persisted summary. A direct NativeStore edit requires an
explicit refresh. If a summary update is interrupted after a store edit,
refresh from the recording stores. As elsewhere, use one writer at a time.
Each edit rewrites the summary and pooled tables, so set metadata before
`save()` when changing many recordings.

`SavedCollection.clear_analysis(recording_id)` permanently deletes every run of
one recording. A run stores spikes, QC, passive and FI together, so they are
cleared together. The pooled tables are removed with the last run. NicePool
layouts and the original batch report remain.

### Tables added by a script

`SavedCollection.save_file_table(name, model, rows)` adds a table with one row
per analyzed file, for values a manuscript script derives from existing tables.
`get_file_table(name, model)` reads it back. The script defines only its new columns
with `Model` and `field_info`. SanPy2 adds the same shared columns as in the
built-in pooled tables and saves the same three files, so a viewer that follows
`sanpy2.json` can list and plot it. See `scripts/analyze/add_file_table.py`.

```python
from sanpy2.schema import Model, field_info


class ExampleRow(Model):
    """Columns derived for one manuscript."""

    spikes_per_sweep: float | None = field_info("Spike count divided by sweep count.", "Example", default=None)


file = saved.get_pooled_tables().file.dropna(subset="spike_count")
rows = {row.recording_id: ExampleRow(spikes_per_sweep=row.spike_count / row.sweep_count)
        for row in file.itertuples()}
saved.save_file_table("example", ExampleRow, rows)
```

Design decisions:

- `get_file_table` reads like the built-in tables, through a typed row model, so
  pass the model used when saving. Opening, editing or viewing the collection
  does not need it. Each column must be one number, boolean or text type.
- SanPy2 cannot recalculate the values. Metadata edits update the shared
  columns. Clearing or replacing the analysis of a file removes its row. The
  table is removed with its last row. Save the table after the final refresh.
- Built-in table names and shared column names are reserved. Invalid input
  raises an error before anything is written.
- Saving again replaces the rows and columns but keeps the NicePool layout. A
  layout that uses a removed column cannot be shown, so it is replaced by the
  default one with a warning in the log.
- `PooledTables` still holds only the built-in tables.

## Acquisition clocks and standalone NWB export

`write_nwb(recording, path)` exports the current normalized recording. It
uses only runtime values and writes an identifier derived from the contents,
SanPy2 generator version and one electrode. It opens no input path and performs no analysis.
The original NWB can contain other electrodes, processing modules, extensions,
unrelated data, source slices or padding that a Recording does not represent.
Keep the original for archival use. Editing supported fields and exporting a
new recording is distinct from editing an arbitrary NWB document in place.

| Value | Meaning |
| --- | --- |
| `recording.source.ingested_at` | Time SanPy2 opened the source |
| `recording.source.sanpy2_git_commit` | SanPy2 commit that opened the source, if run from a checkout |
| `recording.source.acquired_at` | Original reported session start, potentially missing or naive |
| `recording.acquisition.session_start_time` | Editable experiment start, local time allowed |
| `recording.acquisition.timestamps_reference_time` | Zero of the NWB timestamp clock, defaulting to session start |
| `sweep.acquisition.origin_s` | Offset of response sample zero relative to that clock |
| `trace.time_s` | Seconds relative to the response start for both signals |

The ABF loader reads the header date and uses pyABF absolute sweep timing.
An ABF1 zero date triggers a filesystem fallback inside pyABF, which SanPy2
discards. ABF timestamps without a timezone remain local wall times. An
undated recording remains usable for analysis. Supply documented timing
before export. Never infer acquisition dates from filenames, filesystem timestamps or ingest. When the header provides a
date without a zone, PyNWB warns and applies the exporting machine's local
zone. Supply a verified offset before export if recording elsewhere.

NWB import preserves session fields, subject and apparatus descriptions,
and per-sweep settings while the file is open. Subject ID maps to animal_id.
Both NWB and ABF imports leave experimental cell_id unset. An electrode label
can describe a population. NWB export writes only a cell_id explicitly assigned
in SanPy2. Reimporting an export follows the same rule. Native storage preserves
curated metadata. A session correction leaves source provenance
unchanged. See the [export recipe](development-workflows.md#export-a-standalone-nwb-recording).

The writer preserves a declared rate when it reconstructs the signal clock
within floating-point precision. Otherwise it writes explicit timestamps.
Response and command stimulus descriptions are independent. Preserve explicit
IZeroClampSeries even when other sweeps lack commands. Use NWB conversion
factors 1e-3 and 1e-12 to convert normalized mV and pA to volts and amperes.
Each sweep uses the same ID in the intracellular recordings table and the
series sweep numbers, so both table-based and number-based readers can pair
commands. Missing commands stay absent. Schema validation precedes publication.

### Local Dandiset export

The local Dandiset writer uses the standalone NWB writer for both catalog and
saved native inputs. It stages all recordings in a new directory, runs the
pinned DANDI CLI through uvx by default and checks the organized asset count.
A failed write or organization leaves no published dataset. Validation findings
leave an inspectable dataset with a failed report. The CLI checks assets and
layout. SanPy2 checks the local config and YAML round trip, then passes the
metadata alone to dandischema 0.14.0 in an isolated uv environment. The draft
model checks archive fields too. Registration and upload are separate operations.

The optional identifier belongs to the destination. Known source Dandisets
become related resources. An explicit source URL can identify a release when
a subject folder was opened independently of its parent Dandiset. SanPy2
never derives scientific metadata from a filename. Native-only annotations,
pools and runs stay in native storage.

### Derivative provenance and metadata review

Writing an unchanged recording again gives a byte-identical NWB file, so that
publishing tools can skip it. The identifier is a hash of the contents. Each
object ID is derived from the identifier and the object's path. Any edit to the
samples or NWB metadata gives a new identifier. A different SanPy2, PyNWB or HDF5
version can also change the file.

`file_create_date` repeats the source file's creation history. An ABF source has
none, so it uses the session start. The time and SanPy2 commit that read the
source are in `recording.source` as `ingested_at` and `sanpy2_git_commit`, never
in the NWB file. The commit does not identify uncommitted edits. Standard notes
retain the original notes, NWB identifier, asset name, available DANDI references
and creation history as decoded by PyNWB.
Native stores predating creation-history capture cannot reconstruct those dates.

Only sweeps carrying the loader's inferred_raw_pa flag trigger correction notes.
The original CG562 commands stored pA magnitudes with conversion 1 in amperes.
The exporter preserves command magnitudes and writes conversion 1e-12. The
dataset description counts affected sweeps. No custom NWB scratch payload is used.

## Presentation

The Matplotlib and Plotly backends in `sanpy2.plotting` show raw recordings,
command current and epoch boundaries. An optional native run supplies the
selected sweep's onset, peak and general trough through the native feature
plot schema. Both general and native renderers use
`iter_overlays` from `sanpy2.native_analysis.plotting.data` to read point and
segment coordinates from the measured spikes. The sweep browser calls the
same Matplotlib function.

Use `sanpy2.native_analysis.plotting` for waveform detail, QC, FI and
passive measurements. The passive plot draws sag from the measured minimum
to the steady voltage. Select the seal test or the stimulus by role.

Use `feature_group` to match related parameter fields, result fields and
issues. For example, `fast_ahp` is the key and Fast AHP is its display
category. Identity and diagnostic container fields have no measurement group.
The native field helper supplies both names. Plot colors use result field
keys so changing a label preserves the color.

A point requires x and y only. A segment also requires x2 and y2.
Both renderers accept the same opt-in crossing fields for all five spike
widths and fast AHP HW50. Select `fast_ahp_hw50_falling_s` and
`fast_ahp_hw50_rising_s` to inspect them independently. A point can appear
without a segment if the other crossing is outside the display interval
or was never measured. Check the stored times and issues to distinguish them.

### Native collection browser

The static reader checks the selected run against the collection summary
using [detection outcomes](#detection-outcomes). The browser resolves axis units from the exported schema and labels
pre and post windows separately.

NicePool requires four plot slots regardless of visible panel count. Use
recording groups for FI summaries and stimulus current for FI steps.
The default passive workspace selects seal tests only when present. This
presentation filter leaves all passive rows available. The CG562 launcher
reuses a development export independently of the static build.

The browser maps NicePool's primary row ID to the current pooled CSV row,
then uses item_id to select the recording. Optional sweep and spike IDs
select the trace and highlight one threshold. Recording-level rows open the
first sweep. Rapid clicks retain the latest pending request. The exported
layout doubles as the named restore preset. These are browser interactions
and require no changes to saved scientific results.

### Runner-controlled NicePool layouts

Native plots use shared and plot-type styles in `nicepool/defaults/plots.json`.
The initial layout and named presets use the same definitions in `nicepool/presets.json`.
Each plot specifies its type and axes independently of other tables. Each runtime
collection accepts overrides before export. During initial pooling, the writer
chooses alternate axes for unavailable measurements in default panels while
streaming the rows. An explicit runner layout always wins. Once written,
layouts survive table refreshes. Browser interactions remain session-local.

The writer also looks for metadata that separates the rows into at least two
groups, trying cell type, genotype, condition, treatment, species, then sex.
`fi` shows means for the first such group and `spikes` uses it for color. `file`
gives each of its three spike-count plots the next group. Without one, plots
separate recordings. `spikes` shows no means because spikes from one recording
are not independent. Its default plots avoid height and fast AHP amplitude against
threshold, since both are calculated from it.

`POOL_MODELS` defines menu order for native exports and live sessions, starting
with file. Each table has an initial layout (Default) and optional named
workspaces. Python expands the axes and filters in `nicepool/presets.json`
into complete NicePool states. Spike time is relative to each sweep.
Presentation filters do not change the scientific results.

```python
presets = collection.get_nicepool_presets("spikes")
view = collection.get_nicepool_layout("spikes")
for plot in view["plots"]:
    plot["preFilters"] = {"epoch_role": "stim"}
presets["Stimulus spikes"] = view
collection.update_nicepool_presets("spikes", presets)
```

The setter replaces the ordered mapping. Pass `{}` to clear it. The name
`Default` is reserved for the initial layout. On a saved collection, script
tables support the same calls after creation. Remove or update incompatible
presets before replacing a script table with different columns.

For an existing export, `saved.refresh_nicepool_defaults()` reorders links
and installs absent preset lists, including previously cleared lists.
It preserves named lists and initial layouts already present. To reset
specific built-in initial layouts too, pass
`replace_layouts=("file", "spikes", "passive")`. This explicitly overwrites
those layouts, including any customizations. The operation never opens
waveforms or rewrites measurements.

## Routine collection generation

The standard 001261 workflow uses the batch API default, one NWB file per
recording for waveforms within the native Zarr collection. Zarr waveform
arrays remain an explicit option. Routine generation streams the results
without retaining a second copy for validation. The readback script reuses
the same generator when a full comparison is needed.

## Versioning and dependencies

- Set the package version in `pyproject.toml` at release time. During 0.x,
  use patch releases for compatible fixes and minor releases for substantial
  features or API changes. Record scientific changes in the changelog and
  tag tested releases.
- When changing a preset's parameter values, increment its JSON revision,
  test the new values and explain the change in the changelog. Previously
  saved runs retain their effective values.
- Version the [native representation](native-zarr-layout.md#compatibility-history)
  separately. A calculation fix alone does not change the storage schema.
  A change in a column's definition or units does.

The installed Pydantic models define runtime behavior. Optional descriptive
additions such as `user_1` may use a meaningful default such as None when
absent. These additions alone do not change the analysis results version.
Runtime edits and loads reject unknown keys. A missing required value is
an error. CSV writers emit columns in model field order. Readers match by
name and require every declared column exactly once, in any order, with no
extra columns.

### Independent spike comparison

The [comparison notebook](../examples/notebooks/comparison/native_vs_ipfx.ipynb)
calls native `detect_spikes` and Allen's `SpikeFeatureExtractor.process` on
the same sweep. IPFX remains an optional comparison dependency. Its original
DataFrame stays in the notebook, outside native models, pooling and persistence.
A selected peak sets the display window only. Events appear at their own
times even when counts differ. The comparison uses full sweeps without
filtering or stimulus-start rejection. IPFX's forward differences use the
left sample time, while native gradients use the voltage sample grid.

uv resolves all extras together when building the lockfile. Keep the
Marshmallow constraint and PyNWB override for the IPFX extra.
See `uv.lock` for the resolved PyNWB and HDMF versions. IPFX 2.1.2 declares
PyNWB 3.1.2 exactly. The uv override deliberately bypasses this pin for
the comparison notebook's array-based calls. Use uv for the comparison
extra and verify the notebook on its bundled ABF and NWB after upgrades.

### Native NWB series identity

The exporter returns the names and lengths of the series it actually writes.
NativeStore saves these as sweep-level `nwb_waveforms` references. Original
`nwb_source` provenance may describe a longer trace or a slice of a shared
series and must never be used to locate the exported samples.

### Scientific labels

Pydantic supplies a human-readable field `title` with `units` separate for forms
and inspectors. Set an explicit title on the field when the generated wording
is ambiguous. Spike overlays retain short `gui_axis_label` names. Pooled
schemas provide standalone `gui_axis_label` strings including applicable units.
Both the runtime API and native export use the model schemas.

### Interactive local collections

Use `LoaderRegistry().extensions` for file selection. Pass ordered local paths
to `RecordingCollection.from_paths()` or discover a folder with `from_folder()`.
A `sanpy2.collection_session.CollectionSession` starts with a source-only
`catalog()`. On first open it expands a multi-group source in place. Existing
item keys remain stable across sorting, expansion and cache eviction.

```python
from sanpy2.collection import RecordingCollection
from sanpy2.collection_session import CollectionSession

session = CollectionSession(RecordingCollection.from_paths(paths), cache_limit=2)
item = session.catalog().rows[0].item_id
run = session.open_recording(item).analyze_spikes()
```

For on-demand staging, `required_entry(item)` returns the relative source
path on a miss and None on a hit. Stage at the same location on each miss.
The loader reads all groups of the selected file. The cache limit counts
resident recordings after each open, not transient loader memory. Borrow
the returned AnalysisSession per operation. External references can pin
waveforms beyond eviction and detached sessions no longer update the catalog.

Eviction keeps the row and immutable AnalysisRun. Use `get_run(item)` to
inspect it without reading waveforms. Reopening checks provenance (excluding
ingestion time), sweep identities, epochs, NWB references and sample buffers
against an in-memory digest before restoring the original identity and run.
This avoids a second file read. Snapshots persist only for the session lifetime.
See `scripts/inspect/inspect_collection_session.py` for a two-source eviction exercise.

### Live pooled tables

`CollectionSession.pooled_table_names` uses the native export registry.
`get_pooled_table(name)` returns one JSON-ready snapshot with data, schema
and layout. Unopened sources contribute no rows. Each opened group retains
its epoch annotations alongside its run, so pooling never opens a file or
changes waveform cache order. Native export and live sessions share
`Fragment.rows()`, per-table iteration and data-dependent layout defaults.
Request a fresh snapshot after opening additional recordings or rerunning analysis.

### Interactive annotations and firing analysis

Use `AnalysisSession.update_metadata` on a resident recording. The collection
retains validated annotations with the analysis snapshot across eviction.
Changes are session-local. Request fresh catalog and pooled snapshots after edits.

`AnalysisSession.analyze_firing` applies QC, detection, stimulus passive
measurements and FI through the same ordered steps as batch analysis. The new
snapshot replaces the previous one only after all steps return. Seal tests
remain independent. Stimulus eligibility uses the selected epoch's spike IDs
and requires successful detection. Ambiguous pulses retain the existing issue.

### Independent seal-test controls

Use `session.analyze_passive(SealTestSettings())` before or after firing analysis.
The specialized input inherits passive filter and fit validation. Its fixed role
keeps a parameter editor from redirecting this action to stimulus epochs.
The session retains the same passive result format and independent provenance.

### Collection column presentation

Edit `_COLLECTION_COLUMNS` in `src/sanpy2/recording.py` to set the default
visible keys, titles and order. Only the collection schema receives these
hints. CSV fields retain model order. Use `set_column_visibility` for local
overrides. To reset an existing export to package defaults without reading
waveforms or rewriting measurements, run from the repository root:

```bash
uv run python -c 'import sys; from sanpy2.collection import SavedCollection; SavedCollection.open(sys.argv[1]).reset_column_defaults()' /path/to/sanpy2.json
```

This replaces the collection schema and discards saved visibility overrides.
