# Recordings

Open an ABF or NWB file, look at its sweeps and set details such as the cell type.
To work with many files at once, see [Collections](collections.md).

| To | Use |
| --- | --- |
| Open a file | [load_recording](#sanpy2.loading.load_recording), or [load_recordings](#sanpy2.loading.load_recordings) for a file with several electrodes |
| Get the voltage and current | [Recording](#sanpy2.recording.Recording), [Sweep](#sanpy2.recording.Sweep) and [Trace](#sanpy2.recording.Trace) |
| Find the baseline, seal test and stimulus | [EpochTable](#sanpy2.epochs.EpochTable), [Epoch](#sanpy2.epochs.Epoch) and [EpochRole](#sanpy2.epochs.EpochRole) |
| Correct a pulse that was identified wrongly | [assign_epoch_role](#sanpy2.analysis.protocol.assign_epoch_role) |
| Save a recording and its analysis | [NativeStore](#sanpy2.native.NativeStore) |

::: sanpy2.loading.load_recording

::: sanpy2.loading.load_recordings

::: sanpy2.recording.Recording
    options:
      members: [get_sweep, epoch_table, update_metadata, update_acquisition]

::: sanpy2.recording.Sweep
    options:
      members: false

::: sanpy2.recording.Trace
    options:
      members: false

::: sanpy2.epochs.EpochTable
    options:
      members: [by_role, epoch_at]

::: sanpy2.epochs.Epoch
    options:
      members: false

<!-- generated: fields sanpy2.epochs.Epoch -->

::: sanpy2.epochs.EpochRole
    options:
      members: false

::: sanpy2.epochs.WaveformType
    options:
      members: false

::: sanpy2.analysis.protocol.assign_epoch_role

::: sanpy2.native.NativeStore
    options:
      members: [create, append_run, read_recording, run_ids, read_run, update_metadata, clear_analysis]

::: sanpy2.recording.AcquisitionMetadata
    options:
      members: false

<!-- generated: fields sanpy2.recording.AcquisitionMetadata -->
