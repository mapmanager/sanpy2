# Collections

A collection is a group of recordings that you analyze and save together. Work
through these classes in order:

| Class | Use it to |
| --- | --- |
| [RecordingCollection](#sanpy2.collection.RecordingCollection) | Open your original ABF and NWB files and set their experimental metadata |
| [CollectionAnalyzer](#sanpy2.analysis.batch.CollectionAnalyzer) | Analyze the recordings and save the results |
| [SavedCollection](#sanpy2.collection.SavedCollection) | Open the saved results later |

[ExperimentalMetadata](#sanpy2.recording.ExperimentalMetadata) lists the fields you
can set for a recording, such as its animal, cell type and condition.

::: sanpy2.collection.RecordingCollection
    options:
      members: [from_folder, from_paths, from_source, filenames, get_collection_df, update_metadata, clear_metadata, read_recording, save]

::: sanpy2.analysis.batch.CollectionAnalyzer
    options:
      members: [analyze]

::: sanpy2.collection.SavedCollection
    options:
      members: [open, filenames, get_collection_df, get_pooled_tables, read_recording, read_run, get_batch_report_df, update_metadata, clear_analysis, clear_all_analysis]

::: sanpy2.recording.ExperimentalMetadata
    options:
      members: false

<!-- generated: fields sanpy2.recording.ExperimentalMetadata -->
