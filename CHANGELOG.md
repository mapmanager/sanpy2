# SanPy2 changelog

## Unreleased

**Regenerate every saved collection and native store made before this version.**
The `species` and `accept` columns changed the stored tables and metadata. Older
files do not open, and `reset_column_defaults()` does not convert them.

- Start every pooled table with the filename and the columns specific to that
  table, such as code, feature and description in the issues table. The other file
  columns, experimental metadata and internal IDs follow. A saved collection gets
  the new order, in its tables and schemas, the next time its tables are written.

- Issue descriptions name a setting without its value, so the same problem reads
  the same in every run. The value is in the settings of the run. Saved runs keep
  their descriptions until they are analyzed again.

- Choose a recording by its filename, such as "cell1.abf" or "day1/cell1.abf", in
  update_metadata and clear_metadata of RecordingCollection. They no longer accept
  an item_id such as R000001, which changed when files were added to the folder.
  Add recording_index for a file that contains several recordings.
  SavedCollection methods also accept a filename, and still accept a recording_id.
  Both classes list the names to use in filenames.
  BatchResults works the same way in update_metadata, replace_run and get_pooled_tables,
  and CollectionSession in open_recording, required_entry and get_run. Its locate method
  finds the filename of a table row.
- Add RecordingCollection.read_recording(filename). It replaces open(entry) and
  open_selection(selection_key). Remove the selection_key column.

- Add SavedCollection.clear_all_analysis(), which deletes every analysis and writes the
  tables once. Use it to analyze a saved collection again without saving the
  recordings again.

- Add an Epochs page that explains epoch roles with an example recording.
- Name things in the documentation as the code does, such as detection parameters,
  experimental metadata, epochs, FI and QC. Rename the Settings page to Detection
  parameters.
- Rewrite How each measurement is calculated and the guide to reading a saved collection
  from other software. Remove the Analysis guide, which Get started replaces, and keep
  the maintainer notes in the repository instead of on the site.

- Explain the purpose of each setting, issue code and data model in its docstring,
  which the documentation now shows above each table. The site builds these tables
  from the source code. Remove presets.write_preset_table and the
  native_analysis.reference module, which only wrote documentation files.

- Write identical NWB files for an unchanged recording, so that uploads can skip
  them. The identifier and object IDs are derived from the contents, and the
  creation date comes from the source file. The SanPy2 commit that read a recording
  moves from the NWB notes to source.sanpy2_git_commit.

- Change the default detection settings to a 10 mV/ms dV/dt threshold, a 5 ms peak
  window and a 10 ms fast AHP window. Saved runs keep their own settings. The slow
  preset is unchanged. In Dandiset 001261, fast AHPs rise from 58% to 79% of spikes.

- RemoteDandiset.from_url also accepts 001261 and DANDI:001261/0.250917.2023, and
  uses the latest published version when none is given. Its open_url argument
  replaces urllib for the listing. RecordingCollection.from_dandiset catalogs a
  listing, and locate_remote reports where a file is cached before it is downloaded.

- Load SciPy and PyNWB on first use. Opening and browsing an ABF file no longer
  imports either, which shortens startup in the browser Editor.

- Add SavedCollection.save_file_table and get_file_table. A script can add a
  table with one row per analyzed file, saved and plotted like a built-in table.

- Add ExperimentalMetadata.accept, a user decision that starts as True.
  SanPy2 never filters on it.

- Add RecordingCollection.clear_metadata and SavedCollection.clear_analysis.

- Move species from AcquisitionMetadata to ExperimentalMetadata, adding it to
  the collection table and all pooled tables. Set it with update_metadata.

- Download a complete published Dandiset with RemoteDandiset.download_all,
  verified by SHA-256 and resumable. Local copies of a released version with
  assets.yaml now record each DANDI asset URL and ID instead of a local path.

- Retire the IPFX runtime, settings and tables. The optional comparison
  notebook calls Allen IPFX directly. Use native analysis for all saved runs.

- Default native waveforms to NWB. Pass `waveform_backend="zarr"` for arrays.
- Package five editable NicePool layouts and publish their state with pooled tables.

- Preserve original NWB identity and inferred current corrections in standard
  notes. Initialize derivative descriptions from reviewed Dandiset metadata.
  Report DANDI asset and draft metadata validation separately.

- Edit a catalog item before analysis with RecordingCollection.update_metadata.
- Export local Dandisets from source or saved collections with isolated DANDI
  organization and validation, plus an offline PyNWB-only mode.

- Enable passive measurements by default on eligible steps. Separate detection
  coverage from batch status. Regenerate development collections for the new
  summary columns, item IDs, display preferences and five pooled tables.
- Add interactive batch results, per-item updates and a NicePool browser view.

- Native results v8 preserve a null file spike count when every sweep
  fails. Successful zero-spike runs still report 0. Regenerate v7 batches.
- RecordingCollection.save writes Zarr or NWB waveforms without detection.
  SavedCollection.read_run returns None when no analysis is selected.
  Added get_collection_df and collection-level update_metadata.
- BatchReportRow and batch_report.csv replace the job manifest. Use
  get_batch_report_df to review attempts in memory or after reopening.

- Added Open Local for layout 2 collections with Zarr or NWB signals.
  The static browser reuses the sibling NWB reader.
- Native layout 2 supports Zarr arrays or a standard recording.nwb.
  Regenerate development stores to use the new sanpy2/ paths.
- Adopted PyNWB 4.3.0 via uv override. Preserve separate stimulus descriptions,
  device and electrode information, zero-current clamp and regular clocks.
  Naive ABF dates use local timezone at export. Missing dates require user input.

- Added standalone, validated current-clamp NWB export from a runtime
  Recording. Import and native storage now preserve session and sweep
  clocks separately from ingestion time. See the [recipe](docs/development-workflows.md#export-a-standalone-nwb-recording).

- Saved collection rows require a recording ID and a relative
  discovery path. The live selection key stays in memory. Added a
  standalone TypeScript browser (`sanpy2-web`) for
  browsing summaries and plotting sweeps with saved spike thresholds.

- Batch exports include a typed batch report, scientific collection CSV,
  schemas and JSON discovery at both batch and individual recording level.
  SavedCollection supports lazy opening and explicit summary refresh.
- Recording.update_metadata replaces with_metadata. NativeStore accepts
  a complete replacement or selected annotation fields. Added user_1,
  user_2 and user_3 for experiment-specific grouping.
- Presentation keys now use gui_category, gui_axis_label and
  gui_visible_by_default. Plotting accepts SagSource.STIMULUS, SEAL_TEST
  or MANUAL. Regenerate older development exports for the new indexes.

- New analyses record the SanPy2 package version and Git commit when available.
- The local NWB extension is installed by uv. NWB exports preserve source
  locations and recording annotations alongside the per-recording runs.
- Added editable animal, slice, cell, condition and treatment annotations,
  collection columns and native metadata updates.
- Added Matplotlib and Plotly figures for sweeps, f–I, passive windows and sag.
  Epoch and analysis fields now share the same presentation conventions.
- Single and collection analyzers accept the same `AnalysisSettings` request.
  Batch callers can configure QC, passive, seal-test and manual sag measurements.
- Added separate Matplotlib and Plotly installation extras. The generated
  schema reference now includes model descriptions and field types.
