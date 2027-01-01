# SanPy2 schema reference

Generated from the Pydantic models on 2027-01-01 16:38:30 UTC.

SanPy2 package version `0.1.0`.

Git source `8bd9e7ba5d4c2e76e1f0872f3d0fb3bb2f490844` (working tree has changes).

## Field metadata

```text
Define a Pydantic field with shared schema presentation metadata.

Category, axis label and initial visibility are presentation hints.
They never control scientific calculations, validation, persistence or
export. Always include hidden fields in a full export.

Args:
    description: Meaning of the field.
    gui_category: Group related fields in a control panel or column chooser.
        This describes fields, not experimental groups of recordings.
    units: Physical units, if applicable.
    gui_axis_label: Suggested plot axis text including units when applicable.
        A shared voltage trace can use a common label instead.
    gui_visible_by_default: Show the column when a viewer first opens. Users
        may reveal hidden identifiers or change their selection.
    **kwargs: Pydantic field options.

Returns:
    Pydantic field definition.
```

## Epoch

Describe a half-open stimulus interval on a sweep-relative time axis.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| epoch_id | Required | — | — | Identity | True | Epoch identifier within the sweep. | `int` |
| start_s | Required | s | Time (s) | Timing | True | Inclusive start time. | `float` |
| stop_s | Required | s | Time (s) | Timing | True | Exclusive stop time. | `float` |
| waveform_type | Required | — | — | Stimulus | True | Stimulus waveform type. | `WaveformType` |
| role | "unknown" | — | — | Stimulus | True | Experimental role of the epoch. | `EpochRole` |
| generated | false | — | — | Source | True | Whether SanPy2 filled uncovered time. | `bool` |
| source_start_sample | null | sample | — | Source | True | Inclusive sample index in the source epoch table. | `int \| None` |
| source_stop_sample | null | sample | — | Source | True | Exclusive sample index in the source epoch table. | `int \| None` |
| source_waveform_type | null | — | — | Source | True | Waveform name reported by the source format. | `str \| None` |
| command_level_pa | null | pA | Current (pA) | Stimulus | True | Command level reported for the epoch. | `float \| None` |

## EpochTable

Store ordered, nonoverlapping sweep epochs and resolve time membership.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| epochs | [] | — | — | Timing | True | Ordered intervals for one sweep. | `tuple[Epoch, ...]` |

## ExperimentalMetadata

User-editable annotations shared by all sweeps of one recording.

These fields become columns in the collection and every pooled table. The
NWB loader copies animal_id (from subject_id), species, age, sex, genotype
and strain as reported. accept starts as True. All other fields start as
None and are set by the user. SanPy2 never infers a value from a path or
free text.

IDs are opaque labels. Within a dataset, identify a slice by animal and
slice, and a cell by animal, slice and cell. Values may repeat across
recordings. Condition and treatment label the experimental state.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| animal_id | null | — | — | Preparation | True | Animal identifier within the dataset. | `str \| None` |
| slice_id | null | — | — | Preparation | True | Slice identifier within the animal. | `str \| None` |
| cell_id | null | — | — | Preparation | True | Cell identifier within the slice. | `str \| None` |
| condition | null | — | — | Grouping | True | User-defined recording group, e.g. baseline. | `str \| None` |
| treatment | null | — | — | Grouping | True | User-defined recording group, e.g. vehicle. | `str \| None` |
| user_1 | null | — | — | Grouping | True | Experimenter-defined recording label 1, no prescribed meaning. | `str \| None` |
| user_2 | null | — | — | Grouping | True | Experimenter-defined recording label 2, no prescribed meaning. | `str \| None` |
| user_3 | null | — | — | Grouping | True | Experimenter-defined recording label 3, no prescribed meaning. | `str \| None` |
| species | null | — | — | Preparation | True | Reported subject species, e.g. Mus musculus. | `str \| None` |
| age | null | — | — | Preparation | True | Age with units, as reported. | `str \| None` |
| sex | null | — | — | Preparation | True | Reported sex. | `str \| None` |
| genotype | null | — | — | Preparation | True | Reported genotype. | `str \| None` |
| strain | null | — | — | Preparation | True | Reported strain. | `str \| None` |
| cell_type | null | — | — | Preparation | True | Reported cell type. | `str \| None` |
| region | null | — | — | Preparation | True | Reported anatomical region. | `str \| None` |
| accept | true | — | — | Grouping | True | User decision to use this recording. SanPy2 does not filter on it. Select files yourself before analysis. | `bool` |

## DandiSource

Retain known Dandiset identity and the asset's relative path.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| dandiset_id | null | — | — | Source | True | Dandiset identifier. | `str \| None` |
| version | null | — | — | Source | True | Known Dandiset version. | `str \| None` |
| asset_path | Required | — | — | Source | True | Path relative to the Dandiset root. | `str` |
| asset_id | null | — | — | Source | True | Archive asset identifier. | `str \| None` |

## SourceProvenance

Retain the original ingest location independently of native storage.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| locator | Required | — | — | Source | True | Original absolute path or stable URL. | `str` |
| format | Required | — | — | Source | True | Original recording format. | `str` |
| loader_version | Required | — | — | Source | True | Version of the source reader. | `str` |
| dandi | null | — | — | DANDI | True | Dandiset association. | `DandiSource \| None` |
| nwb_creation_dates | [] | — | — | NWB Provenance | True | Original NWB file creation history as decoded by PyNWB. | `tuple[datetime.datetime, ...]` |
| acquired_at | null | — | — | Source | True | Unedited acquisition start reported at ingest, with offset if known. | `datetime.datetime \| None` |
| ingested_at | Generated at runtime | — | — | Ingestion | True | UTC ingest time. | `pydantic.types.AwareDatetime` |
| sanpy2_git_commit | null | — | — | Ingestion | True | SanPy2 commit that read the source, if run from a Git checkout. Local edits are not represented. | `str \| None` |

## AcquisitionMetadata

Describe one recording session independently of the source file.

Session start is the experiment clock, never the ingestion clock. ABF
usually supplies local wall time without an offset. A separate timestamp
reference, when present, is the origin of all sweep offsets.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| session_start_time | null | — | — | Timing | True | Original session start, possibly local without timezone. | `datetime.datetime \| None` |
| timestamps_reference_time | null | — | — | NWB Timing | True | Explicit zero of the series clocks. | `pydantic.types.AwareDatetime \| None` |
| session_description | null | — | — | NWB Session | True | Description of the recording session. | `str \| None` |
| session_id | null | — | — | NWB Session | True | Laboratory session identifier. | `str \| None` |
| experimenter | [] | — | — | NWB Session | True | Experimenter names. | `tuple[str, ...]` |
| lab | null | — | — | NWB Session | True | Laboratory. | `str \| None` |
| institution | null | — | — | NWB Session | True | Institution. | `str \| None` |
| experiment_description | null | — | — | NWB Session | True | Experimental design. | `str \| None` |
| protocol | null | — | — | Acquisition | True | Acquisition protocol. | `str \| None` |
| keywords | [] | — | — | NWB Session | True | Session keywords. | `tuple[str, ...]` |
| related_publications | [] | — | — | NWB Session | True | Publication references. | `tuple[str, ...]` |
| notes | null | — | — | NWB Session | True | Session notes. | `str \| None` |
| data_collection | null | — | — | NWB Session | True | Data collection methods. | `str \| None` |
| surgery | null | — | — | NWB Session | True | Surgical procedures. | `str \| None` |
| slices | null | — | — | NWB Session | True | Slice preparation. | `str \| None` |
| stimulus_notes | null | — | — | NWB Session | True | Stimulus notes. | `str \| None` |
| pharmacology | null | — | — | NWB Session | True | Pharmacology notes. | `str \| None` |
| virus | null | — | — | NWB Session | True | Viral constructs. | `str \| None` |
| device_name | null | — | — | NWB Device | True | Acquisition device. | `str \| None` |
| device_description | null | — | — | NWB Device | True | Device description. | `str \| None` |
| device_serial_number | null | — | — | NWB Device | True | Device serial number. | `str \| None` |
| device_manufacturer | null | — | — | NWB Device | True | Device manufacturer. | `str \| None` |
| device_model_name | null | — | — | NWB Device | True | Device model name. | `str \| None` |
| device_model_number | null | — | — | NWB Device | True | Device model number. | `str \| None` |
| device_model_description | null | — | — | NWB Device | True | Device model description. | `str \| None` |
| electrode_slice | null | — | — | NWB Electrode | True | Reported slice description. | `str \| None` |
| electrode_seal | null | — | — | NWB Electrode | True | Reported electrode seal. | `str \| None` |
| electrode_filtering | null | — | — | NWB Electrode | True | Electrode filtering. | `str \| None` |
| electrode_initial_access_resistance | null | — | — | NWB Electrode | True | Initial access resistance. | `str \| None` |
| electrode_name | null | — | — | Acquisition | True | Recording electrode or channel. | `str \| None` |
| electrode_description | null | — | — | NWB Electrode | True | Description of the electrode. | `str \| None` |
| electrode_location | null | — | — | NWB Electrode | True | Reported electrode location. | `str \| None` |
| electrode_resistance | null | — | — | NWB Electrode | True | Reported electrode resistance. | `str \| None` |
| subject_description | null | — | — | NWB Subject | True | Subject description. | `str \| None` |
| date_of_birth | null | — | — | NWB Subject | True | Subject birth date. | `pydantic.types.AwareDatetime \| None` |
| weight | null | — | — | NWB Subject | True | Reported subject weight with units. | `str \| None` |
| age_reference | null | — | — | NWB Subject | True | Reference event for subject age. | `str \| None` |

## SweepAcquisition

Place a sweep on the acquisition clock and retain amplifier settings.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| origin_s | null | s | — | Timing | True | Time of sweep zero from the timestamp reference. | `float \| None` |
| izero | false | — | — | Hardware | True | Explicit zero-current clamp mode, independent of command availability. | `bool` |
| response_rate_hz | null | Hz | — | Timing | True | Declared regular voltage clock. | `float \| None` |
| command_rate_hz | null | Hz | — | Timing | True | Declared regular command clock. | `float \| None` |
| comments | null | — | — | Session | True | Response comments. | `str \| None` |
| resolution | null | V | — | Hardware | True | Voltage resolution (-1 if unknown). | `float \| None` |
| command_comments | null | — | — | Session | True | Command comments. | `str \| None` |
| command_resolution | null | A | — | Hardware | True | Current resolution (-1 if unknown). | `float \| None` |
| command_stimulus_description | null | — | — | Session | True | Command stimulus protocol. | `str \| None` |
| gain | null | — | — | Hardware | True | Response gain. | `float \| None` |
| bias_current | null | A | — | Hardware | True | Bias current. | `float \| None` |
| bridge_balance | null | ohm | — | Hardware | True | Bridge balance. | `float \| None` |
| capacitance_compensation | null | F | — | Hardware | True | Capacitance compensation. | `float \| None` |
| stimulus_description | null | — | — | Session | True | Applied stimulus. | `str \| None` |
| description | null | — | — | Session | True | Voltage series description. | `str \| None` |
| response_name | null | — | — | Session | True | Acquisition series name when available. | `str \| None` |
| command_name | null | — | — | Session | True | Command series name when available. | `str \| None` |
| command_description | null | — | — | Session | True | Command series description. | `str \| None` |
| command_gain | null | — | — | Hardware | True | Command gain. | `float \| None` |

## NwbCurrentCalibration

Record how an NWB stimulus series was converted to runtime pA.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| series_name | Required | — | — | — | — | — | `str` |
| declared_unit | Required | — | — | — | — | — | `str` |
| declared_conversion | Required | — | — | — | — | — | `float` |
| declared_offset | Required | — | — | — | — | — | `float` |
| scale_to_pa | Required | — | — | — | — | — | `float` |
| offset_pa | Required | — | — | — | — | — | `float` |
| inferred_raw_pa | false | — | — | — | — | — | `bool` |

## LoaderIssue

Explain a source defect that excludes a sweep from measurement.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| code | "truncated_voltage_response" | — | — | — | — | — | `Literal['truncated_voltage_response']` |
| severity | "error" | — | — | — | — | — | `Literal['error']` |
| description | Required | — | — | — | — | — | `str` |

## NwbSweepSource

Locate voltage samples and their original NWB session time.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| file_identifier | Required | — | — | — | — | — | `str` |
| electrode_id | Required | — | — | — | — | — | `str` |
| response_name | Required | — | — | — | — | — | `str` |
| response_object_id | Required | — | — | — | — | — | `str` |
| response_start_sample | Required | — | — | — | — | — | `int` |
| response_sample_count | Required | — | — | — | — | — | `int` |
| session_origin_s | Required | — | — | — | — | — | `float` |
| intracellular_row_id | null | — | — | — | — | — | `int \| None` |
| current_calibration | null | — | — | — | — | — | `NwbCurrentCalibration \| None` |

## SavedRecordingRow

Link a recording to its store and optional selected analysis.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| animal_id | null | — | — | Preparation | True | Animal identifier within the dataset. | `str \| None` |
| slice_id | null | — | — | Preparation | True | Slice identifier within the animal. | `str \| None` |
| cell_id | null | — | — | Preparation | True | Cell identifier within the slice. | `str \| None` |
| condition | null | — | — | Grouping | True | User-defined recording group, e.g. baseline. | `str \| None` |
| treatment | null | — | — | Grouping | True | User-defined recording group, e.g. vehicle. | `str \| None` |
| user_1 | null | — | — | Grouping | True | Experimenter-defined recording label 1, no prescribed meaning. | `str \| None` |
| user_2 | null | — | — | Grouping | True | Experimenter-defined recording label 2, no prescribed meaning. | `str \| None` |
| user_3 | null | — | — | Grouping | True | Experimenter-defined recording label 3, no prescribed meaning. | `str \| None` |
| species | null | — | — | Preparation | True | Reported subject species, e.g. Mus musculus. | `str \| None` |
| age | null | — | — | Preparation | True | Age with units, as reported. | `str \| None` |
| sex | null | — | — | Preparation | True | Reported sex. | `str \| None` |
| genotype | null | — | — | Preparation | True | Reported genotype. | `str \| None` |
| strain | null | — | — | Preparation | True | Reported strain. | `str \| None` |
| cell_type | null | — | — | Preparation | True | Reported cell type. | `str \| None` |
| region | null | — | — | Preparation | True | Reported anatomical region. | `str \| None` |
| accept | true | — | — | Grouping | True | User decision to use this recording. SanPy2 does not filter on it. Select files yourself before analysis. | `bool` |
| item_id | null | — | — | Identity | True | Stable collection-local recording key. | `str \| None` |
| detection_coverage | "not_run" | — | — | Analysis | True | Detection coverage across sweeps. | `Literal['complete', 'partial', 'failed', 'not_run']` |
| filename | null | — | — | Source | True | Original file name. | `str \| None` |
| source | Required | — | — | Source | False | Original path or URL retained for provenance. | `str` |
| format | Required | — | — | Source | True | Source file format. | `str` |
| electrode_id | null | — | — | Source | True | NWB electrode identifier. | `str \| None` |
| dandiset_id | null | — | — | Source | True | Dandiset identifier. | `str \| None` |
| dandiset_version | null | — | — | Source | True | Dandiset version. | `str \| None` |
| sweep_count | null | — | — | Recording | True | Number of sweeps in a resolved recording. | `int \| None` |
| spike_count | null | — | — | Analysis | True | Total spikes, null when no sweep completed detection. | `int \| None` |
| detection_success_count | null | — | — | Analysis | True | Sweeps with successful spike detection, including zero spikes. | `int \| None` |
| detection_failure_count | null | — | — | Analysis | True | Sweeps where spike detection failed. | `int \| None` |
| detection_excluded_count | null | — | — | Analysis | True | Sweeps excluded by the loader. | `int \| None` |
| recording_id | Required | — | — | Source | False | Unique recording in this collection. | `str` |
| run_id | Required | — | — | Analysis | False | Selected run, null for an unanalyzed recording. | `str \| None` |
| discovery_path | Required | — | — | Source | False | Recording index relative to the collection index. | `str` |

## RecordingRow

Describe a live catalog entry or a resolved recording before export.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| animal_id | null | — | — | Preparation | True | Animal identifier within the dataset. | `str \| None` |
| slice_id | null | — | — | Preparation | True | Slice identifier within the animal. | `str \| None` |
| cell_id | null | — | — | Preparation | True | Cell identifier within the slice. | `str \| None` |
| condition | null | — | — | Grouping | True | User-defined recording group, e.g. baseline. | `str \| None` |
| treatment | null | — | — | Grouping | True | User-defined recording group, e.g. vehicle. | `str \| None` |
| user_1 | null | — | — | Grouping | True | Experimenter-defined recording label 1, no prescribed meaning. | `str \| None` |
| user_2 | null | — | — | Grouping | True | Experimenter-defined recording label 2, no prescribed meaning. | `str \| None` |
| user_3 | null | — | — | Grouping | True | Experimenter-defined recording label 3, no prescribed meaning. | `str \| None` |
| species | null | — | — | Preparation | True | Reported subject species, e.g. Mus musculus. | `str \| None` |
| age | null | — | — | Preparation | True | Age with units, as reported. | `str \| None` |
| sex | null | — | — | Preparation | True | Reported sex. | `str \| None` |
| genotype | null | — | — | Preparation | True | Reported genotype. | `str \| None` |
| strain | null | — | — | Preparation | True | Reported strain. | `str \| None` |
| cell_type | null | — | — | Preparation | True | Reported cell type. | `str \| None` |
| region | null | — | — | Preparation | True | Reported anatomical region. | `str \| None` |
| accept | true | — | — | Grouping | True | User decision to use this recording. SanPy2 does not filter on it. Select files yourself before analysis. | `bool` |
| item_id | null | — | — | Identity | True | Stable collection-local recording key. | `str \| None` |
| detection_coverage | "not_run" | — | — | Analysis | True | Detection coverage across sweeps. | `Literal['complete', 'partial', 'failed', 'not_run']` |
| filename | null | — | — | Source | True | Original file name. | `str \| None` |
| source | Required | — | — | Source | False | Original path or URL retained for provenance. | `str` |
| format | Required | — | — | Source | True | Source file format. | `str` |
| electrode_id | null | — | — | Source | True | NWB electrode identifier. | `str \| None` |
| dandiset_id | null | — | — | Source | True | Dandiset identifier. | `str \| None` |
| dandiset_version | null | — | — | Source | True | Dandiset version. | `str \| None` |
| sweep_count | null | — | — | Recording | True | Number of sweeps in a resolved recording. | `int \| None` |
| spike_count | null | — | — | Analysis | True | Total spikes, null when no sweep completed detection. | `int \| None` |
| detection_success_count | null | — | — | Analysis | True | Sweeps with successful spike detection, including zero spikes. | `int \| None` |
| detection_failure_count | null | — | — | Analysis | True | Sweeps where spike detection failed. | `int \| None` |
| detection_excluded_count | null | — | — | Analysis | True | Sweeps excluded by the loader. | `int \| None` |
| discovery_path | null | — | — | Source | False | Relative path to the saved recording discovery JSON. | `str \| None` |
| selection_key | null | — | — | Source | False | Catalog selection identifier. | `str \| None` |
| recording_id | null | — | — | Source | False | Loaded recording identifier. | `str \| None` |
| run_id | null | — | — | Analysis | False | Selected analysis run. | `str \| None` |

## FilterSettings

Configure voltage preprocessing for a complete sweep.

DetectionParameters and PassiveSettings inherit these controls and
choose filters independently. Filtering is off by default. Median
windows count samples. The Butterworth cutoff is checked against the
sweep sampling rate when filter_voltage() runs.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| filter_method | "none" | — | — | Filter | True | Voltage preprocessing for both detection and measurement. | `Literal['none', 'median', 'butterworth']` |
| median_filter_points | 3 | samples | — | Filter | True | Odd median window length. | `int` |
| lowpass_hz | 3000 | Hz | — | Filter | True | Second-order Butterworth cutoff before forward-backward filtering. | `float` |

## DetectionParameters

Configure spike detection and waveform measurements for one pass.

Detection and feature extraction share the same analysis voltage.
The derivative crossing and peak criteria select events. The fast AHP
windows bound later measurements relative to each peak. AnalysisSettings
retains these parameters separately from passive filter settings.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| filter_method | "none" | — | — | Filter | True | Voltage preprocessing for both detection and measurement. | `Literal['none', 'median', 'butterworth']` |
| median_filter_points | 3 | samples | — | Filter | True | Odd median window length. | `int` |
| lowpass_hz | 3000 | Hz | — | Filter | True | Second-order Butterworth cutoff before forward-backward filtering. | `float` |
| dvdt_threshold | 10 | mV/ms | — | Detection | True | Positive derivative crossing defining onset. | `float` |
| peak_window_ms | 5 | ms | — | Detection | True | Maximum time from crossing to peak. | `float` |
| min_peak_mv | -20 | mV | — | Detection | True | Minimum peak voltage. | `float` |
| min_height_mv | 10 | mV | — | Detection | True | Minimum peak minus onset voltage. | `float` |
| refractory_ms | 2 | ms | — | Detection | True | Minimum time between accepted onsets. | `float` |
| trough_window_ms | 50 | ms | — | Trough | True | Maximum search time after the peak for the general minimum. | `float` |
| fast_ahp_window_ms | 10 | ms | — | Fast AHP | True | Search for a confirmed trough through this time after peak. | `float` |
| fast_ahp_recovery_window_ms | 20 | ms | — | Fast AHP | True | Search for half recovery through this time after peak. | `float` |

## PassiveSettings

Select one square pulse per sweep for passive analysis.

Resolve the role on each sweep, using pulse_start_s to distinguish
repeated pulses. Fit offsets are relative to pulse onset. Each role
filters the sweep independently of spike detection.

Seal tests can run first. A stimulus requires successful detection
and no spike thresholds inside the selected epoch.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| filter_method | "none" | — | — | Filter | True | Voltage preprocessing for both detection and measurement. | `Literal['none', 'median', 'butterworth']` |
| median_filter_points | 3 | samples | — | Filter | True | Odd median window length. | `int` |
| lowpass_hz | 3000 | Hz | — | Filter | True | Second-order Butterworth cutoff before forward-backward filtering. | `float` |
| role | Required | — | — | Passive | True | Pulse role resolved on each sweep. | `Literal['seal_test', 'stim']` |
| pulse_start_s | null | s | — | Passive | True | Optional pulse onset to disambiguate repeated roles. | `float \| None` |
| baseline_window_ms | 20 | ms | — | Passive | True | Final part of the preceding baseline. | `float` |
| steady_fraction | 0.2 | — | — | Passive | True | Final fraction of the pulse for the steady mean. | `float` |
| tau_start_ms | 1 | ms | — | Tau | True | Start of the fit after pulse onset. | `float` |
| tau_stop_ms | 80 | ms | — | Tau | True | Exclusive fit limit after onset, bounded by pulse end. | `float` |

## SealTestSettings

Constrain the shared passive controls to independent seal-test pulses.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| filter_method | "none" | — | — | Filter | True | Voltage preprocessing for both detection and measurement. | `Literal['none', 'median', 'butterworth']` |
| median_filter_points | 3 | samples | — | Filter | True | Odd median window length. | `int` |
| lowpass_hz | 3000 | Hz | — | Filter | True | Second-order Butterworth cutoff before forward-backward filtering. | `float` |
| role | "seal_test" | — | — | Passive | False | Only seal-test epochs are eligible. | `Literal['seal_test']` |
| pulse_start_s | null | s | — | Passive | True | Optional pulse onset to disambiguate repeated roles. | `float \| None` |
| baseline_window_ms | 20 | ms | — | Passive | True | Final part of the preceding baseline. | `float` |
| steady_fraction | 0.2 | — | — | Passive | True | Final fraction of the pulse for the steady mean. | `float` |
| tau_start_ms | 1 | ms | — | Tau | True | Start of the fit after pulse onset. | `float` |
| tau_stop_ms | 80 | ms | — | Tau | True | Exclusive fit limit after onset, bounded by pulse end. | `float` |

## QcSettings

Choose two raw voltage windows for sweep QC.

Offsets move the windows earlier from their respective baseline ends.
For unannotated sweeps the pre offset instead advances from sweep start
and the post offset counts back from sweep end. These settings define
measurements only. They impose no acceptance thresholds.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| pre_window_ms | 100 | ms | — | QC | True | Duration of the initial baseline sample. | `float` |
| post_window_ms | 100 | ms | — | QC | True | Duration of the final baseline sample. | `float` |
| pre_offset_ms | 0 | ms | — | QC | True | Gap from initial baseline end, or from sweep start on fallback. | `float` |
| post_offset_ms | 0 | ms | — | QC | True | Gap before final baseline or sweep end. | `float` |

## FiSettings

Select the stimulus and current range for a recording's FI fit.

Use pulse_start_s to disambiguate repeated stimulus epochs. Each
distinct current increment contributes one mean rate with equal weight.
The default range starts at observed rheobase. Explicit bounds change
the regression range while preserving the full-curve checks.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| pulse_start_s | null | s | — | FI | True | Optional onset for repeated stimulus pulses. | `float \| None` |
| min_fit_levels | 3 | — | — | FI | True | Minimum distinct currents required for regression. | `int` |
| current_range_pa | null | pA | — | FI | True | Inclusive lower and upper fit currents. | `tuple[float, float] \| None` |

## AnalysisSettings

Select the steps to run and retain their effective settings.

A direct analyze() call defaults to spike detection alone. None disables
a step. FI and stimulus passive analysis require detection. QC and seal
tests can run independently, including with detection=None.

Each passive role has separate filter and window settings. A request
applies across the recording, but a sweep may lack the selected pulse.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| detection | Generated at runtime | — | — | Detection | True | Trace settings, or None to skip detection. | `sanpy2.native_analysis.parameters.DetectionParameters \| None` |
| seal_test | null | — | — | Passive | True | Independent seal pulses. | `PassiveSettings \| None` |
| stim_passive | null | — | — | Passive | True | Spike-free stimulus pulses. | `PassiveSettings \| None` |
| qc | null | — | — | QC | True | Raw baseline stability measurements. | `QcSettings \| None` |
| fi | null | — | — | FI | True | Stimulus rates and recording FI fit. | `FiSettings \| None` |

## AnalysisIssue

Record one diagnostic on the result that encountered it.

IssueCode gives the shared definition. The description explains this
occurrence, including relevant search limits or missing prerequisites.
For example, a missing fast AHP can prevent its half-width measurement.

Errors identify failed operations. Warnings flag conditions for review.
Keep independently measured values and inspect the owning result for
context. IssueRow carries that ownership into the issues table.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| code | Required | — | — | Issue | True | Stable machine-readable reason. | `IssueCode` |
| feature | Required | — | — | Issue | True | Affected result field. | `str` |
| description | Required | — | — | Issue | True | Measurement-specific diagnostic. | `str` |
| feature_group | null | — | — | Issue | True | Related measurement family. | `str \| None` |
| boundary | null | — | — | Issue | True | Limit of the measurement search. | `Optional[Literal['next_onset', 'sweep_end', 'measurement_window']]` |
| dependency | null | — | — | Issue | True | Unavailable prerequisite field. | `str \| None` |
| severity | "error" | — | — | Issue | True | Diagnostic severity. | `Literal['warning', 'error']` |

## FeaturePlot

Describe a point or segment overlay using result field names.

Plotters resolve x and y on the same measurement and draw on the
specified signal. A segment requires both second coordinates. For
example, HW50 connects two crossing times at the same voltage.
The stored coordinates let viewers draw the feature without measuring
the waveform again.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| signal | Required | — | — | — | — | — | `Literal['vm', 'dvdt']` |
| geometry | Required | — | — | — | — | — | `Literal['point', 'segment']` |
| x | Required | — | — | — | — | — | `str` |
| y | Required | — | — | — | — | — | `str` |
| x2 | null | — | — | — | — | — | `str \| None` |
| y2 | null | — | — | — | — | — | `str \| None` |

## SpikeResult

Describe one accepted event on the spike analysis waveform.

Times are sweep-relative seconds and sample indices refer to the
original sweep grid. Intervals use consecutive thresholds across epoch
boundaries. The first event in each sweep has no preceding interval.

The general trough is the lowest post-peak voltage within the search
interval. Unlike the fast AHP it may lie above onset or lack recovery.

A missing crossing can leave a width null while preserving the other
crossing and the event. Inspect issues for measurement failures and
field metadata for overlay coordinates. RecordedSpike adds the onset
epoch when the event joins a run.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| spike_id | Required | — | — | Identity | True | Zero-based event index. | `int` |
| isi_s | null | s | — | Timing | True | Threshold interval from previous spike in this sweep, including across epochs. | `float \| None` |
| instantaneous_frequency_hz | null | Hz | — | Timing | True | Reciprocal of isi_s at the later threshold. Missing on the first sweep spike. | `float \| None` |
| threshold_sample | Required | samples | — | Onset | True | Start of the above-threshold interval containing maximum upstroke. | `int` |
| threshold_s | Required | s | — | Onset | True | Time of onset. | `float` |
| threshold_mv | Required | mV | Onset | Onset | True | Voltage at onset. | `float` |
| threshold_dvdt | Required | mV/ms | — | Onset | True | Derivative at the onset sample. | `float` |
| peak_sample | Required | samples | — | Peak | True | Sample of the voltage maximum. | `int` |
| peak_s | Required | s | — | Peak | True | Time of peak. | `float` |
| peak_mv | Required | mV | Peak | Peak | True | Voltage at peak. | `float` |
| height_mv | Required | mV | — | Peak | True | Peak minus onset voltage. | `float` |
| upstroke_sample | Required | samples | — | Upstroke | True | Maximum rising derivative sample. | `int` |
| upstroke_s | Required | s | — | Upstroke | True | Time of maximum upstroke. | `float` |
| upstroke_mv | Required | mV | — | Upstroke | True | Voltage at maximum upstroke. | `float` |
| upstroke_dvdt | Required | mV/ms | Upstroke | Upstroke | True | Maximum derivative before peak. | `float` |
| downstroke_sample | null | samples | — | Downstroke | True | Minimum falling derivative sample. | `int \| None` |
| downstroke_s | null | s | — | Downstroke | True | Time of maximum downstroke. | `float \| None` |
| downstroke_mv | null | mV | — | Downstroke | True | Voltage at maximum downstroke. | `float \| None` |
| downstroke_dvdt | null | mV/ms | Downstroke | Downstroke | True | Most negative derivative through return to onset voltage. | `float \| None` |
| upstroke_downstroke_ratio | null | — | Upstroke/downstroke ratio | Upstroke | True | Maximum upstroke divided by the magnitude of the maximum downstroke. | `float \| None` |
| trough_sample | null | samples | — | Trough | True | First sample at the post-peak minimum. | `int \| None` |
| trough_s | null | s | — | Trough | True | Time of the post-peak minimum. | `float \| None` |
| trough_mv | null | mV | Trough | Trough | True | Lowest voltage in the post-peak search interval. | `float \| None` |
| trough_latency_s | null | s | — | Trough | True | Time from peak to trough. | `float \| None` |
| trough_amplitude_mv | null | mV | Trough amplitude | Trough | True | Onset voltage minus trough voltage. | `float \| None` |
| hw10_s | null | s | HW10 | Widths | True | Width at 10% of threshold-to-peak height. | `float \| None` |
| hw10_rising_s | null | s | HW10 rising | Widths | True | Interpolated HW10 rising crossing. | `float \| None` |
| hw10_falling_s | null | s | HW10 falling | Widths | True | Interpolated HW10 falling crossing. | `float \| None` |
| hw10_mv | null | mV | — | Widths | True | 10% crossing voltage. | `float \| None` |
| hw20_s | null | s | HW20 | Widths | True | Width at 20% of threshold-to-peak height. | `float \| None` |
| hw20_rising_s | null | s | HW20 rising | Widths | True | Interpolated HW20 rising crossing. | `float \| None` |
| hw20_falling_s | null | s | HW20 falling | Widths | True | Interpolated HW20 falling crossing. | `float \| None` |
| hw20_mv | null | mV | — | Widths | True | 20% crossing voltage. | `float \| None` |
| hw50_s | null | s | HW50 | Widths | True | Width at 50% of threshold-to-peak height. | `float \| None` |
| hw50_rising_s | null | s | HW50 rising | Widths | True | Interpolated HW50 rising crossing. | `float \| None` |
| hw50_falling_s | null | s | HW50 falling | Widths | True | Interpolated HW50 falling crossing. | `float \| None` |
| hw50_mv | null | mV | — | Widths | True | 50% crossing voltage. | `float \| None` |
| hw80_s | null | s | HW80 | Widths | True | Width at 80% of threshold-to-peak height. | `float \| None` |
| hw80_rising_s | null | s | HW80 rising | Widths | True | Interpolated HW80 rising crossing. | `float \| None` |
| hw80_falling_s | null | s | HW80 falling | Widths | True | Interpolated HW80 falling crossing. | `float \| None` |
| hw80_mv | null | mV | — | Widths | True | 80% crossing voltage. | `float \| None` |
| hw90_s | null | s | HW90 | Widths | True | Width at 90% of threshold-to-peak height. | `float \| None` |
| hw90_rising_s | null | s | HW90 rising | Widths | True | Interpolated HW90 rising crossing. | `float \| None` |
| hw90_falling_s | null | s | HW90 falling | Widths | True | Interpolated HW90 falling crossing. | `float \| None` |
| hw90_mv | null | mV | — | Widths | True | 90% crossing voltage. | `float \| None` |
| fast_ahp_sample | null | samples | — | Fast AHP | True | First sample of the confirmed trough. | `int \| None` |
| fast_ahp_s | null | s | — | Fast AHP | True | Time of the trough. | `float \| None` |
| fast_ahp_mv | null | mV | Fast AHP | Fast AHP | True | Minimum voltage below onset with subsequent recovery. | `float \| None` |
| fast_ahp_amplitude_mv | null | mV | Fast AHP amplitude | Fast AHP | True | Onset voltage minus trough voltage. | `float \| None` |
| fast_ahp_latency_s | null | s | — | Fast AHP | True | Time from peak to trough. | `float \| None` |
| fast_ahp_hw50_mv | null | mV | — | Fast AHP | True | Midpoint of onset and trough voltages. | `float \| None` |
| fast_ahp_hw50_falling_s | null | s | Fast AHP HW50 falling | Fast AHP | True | Interpolated Fast AHP HW50 falling crossing. | `float \| None` |
| fast_ahp_hw50_rising_s | null | s | Fast AHP HW50 rising | Fast AHP | True | Interpolated Fast AHP HW50 rising crossing. | `float \| None` |
| fast_ahp_hw50_s | null | s | Fast AHP HW50 | Fast AHP | True | Recovery minus descending half crossing time. | `float \| None` |
| issues | [] | — | — | Quality | True | Feature diagnostics for this event. | `tuple[sanpy2.native_analysis.issues.AnalysisIssue, ...]` |

## ExponentialPlot

Identify PassiveResult fields needed to redraw a fitted response.

The interval uses sweep time. Subtract the pulse origin before evaluating
the stored exponential coefficients, even when the fit starts later.
A viewer can reproduce the curve without refitting the voltage.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| geometry | "exponential" | — | — | — | — | — | `Literal['exponential']` |
| signal | "vm" | — | — | — | — | — | `Literal['vm']` |
| start | "tau_fit_start_s" | — | — | — | — | — | `str` |
| stop | "tau_fit_stop_s" | — | — | — | — | — | `str` |
| origin | "pulse_start_s" | — | — | — | — | — | `str` |
| amplitude | "tau_fit_amplitude_mv" | — | — | — | — | — | `str` |
| asymptote | "tau_fit_asymptote_mv" | — | — | — | — | — | `str` |
| tau | "tau_s" | — | — | — | — | — | `str` |

## PassiveResult

Retain the available measurements for one selected pulse on a sweep.

The role selects the seal_test or stim_passive slot on SweepResult.
Windows use sweep-relative seconds with exclusive stops. Voltage means
use the configured waveform. Resting voltage requires zero holding current.

A zero current increment preserves available baseline and steady means
but leaves resistance and tau undefined. Sag applies to negative steps.
Consult issues for failures affecting individual measurements.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| role | Required | — | — | Identity | True | Selected pulse role. | `Literal['seal_test', 'stim']` |
| epoch_id | Required | — | — | Identity | True | Pulse ID on this sweep. | `int` |
| baseline_epoch_id | null | — | — | Identity | True | Immediately preceding baseline. | `int \| None` |
| pulse_start_s | Required | s | — | Timing | True | Pulse onset. | `float` |
| pulse_stop_s | Required | s | — | Timing | True | Pulse stop. | `float` |
| baseline_start_s | null | s | — | Timing | True | Bounded baseline start. | `float \| None` |
| steady_start_s | Required | s | — | Timing | True | Start of final averaging interval. | `float` |
| holding_current_pa | null | pA | — | Passive | True | Baseline command. | `float \| None` |
| pulse_current_pa | null | pA | — | Passive | True | Pulse command. | `float \| None` |
| delta_current_pa | null | pA | — | Passive | True | Pulse minus baseline current. | `float \| None` |
| baseline_mv | null | mV | Baseline | Passive | True | Pre-pulse mean. | `float \| None` |
| baseline_std_mv | null | mV | — | Passive | True | Population SD before the pulse. | `float \| None` |
| resting_mv | null | mV | — | Passive | True | Baseline mean at zero holding current. | `float \| None` |
| steady_mv | null | mV | Steady | Passive | True | Mean at pulse end. | `float \| None` |
| steady_std_mv | null | mV | — | Passive | True | Population SD in final interval. | `float \| None` |
| delta_voltage_mv | null | mV | ΔVm | Passive | True | Steady minus baseline voltage. | `float \| None` |
| input_resistance_mohm | null | MΩ | — | Passive | True | Signed steady ΔVm divided by ΔI. | `float \| None` |
| tau_s | null | s | Tau fit | Passive | True | Single exponential time constant. | `float \| None` |
| tau_fit_start_s | null | s | — | Tau | True | Requested fit start within pulse. | `float \| None` |
| tau_fit_stop_s | null | s | — | Tau | True | Bounded fit stop. | `float \| None` |
| tau_fit_amplitude_mv | null | mV | — | Tau | True | Fitted offset at pulse onset. | `float \| None` |
| tau_fit_asymptote_mv | null | mV | — | Tau | True | Fitted limiting voltage. | `float \| None` |
| tau_fit_rmse_mv | null | mV | — | Tau | True | Root mean squared fit residual. | `float \| None` |
| sag_min_sample | null | samples | — | Sag | True | First pulse minimum sample. | `int \| None` |
| sag_min_s | null | s | — | Sag | True | Time of pulse minimum. | `float \| None` |
| sag_min_mv | null | mV | Minimum | Passive | True | Minimum on negative pulse. | `float \| None` |
| sag_latency_s | null | s | — | Sag | True | Time from onset to minimum. | `float \| None` |
| sag_mv | null | mV | Sag | Passive | True | Steady minus minimum voltage. | `float \| None` |
| sag_ratio | null | ratio | — | Sag | True | Sag divided by baseline minus minimum. | `float \| None` |
| issues | [] | — | — | Quality | True | Pulse diagnostics. | `tuple[sanpy2.native_analysis.issues.AnalysisIssue, ...]` |

## QcResult

Describe raw voltage variability and drift on one sweep.

The pre and post windows use sweep-relative seconds with exclusive
stops. Each can succeed independently. Paired changes use post minus
pre. Window coordinates and fitted endpoints support visual inspection
without rerunning QC. These measurements do not classify the sweep.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| window_source | Required | — | — | QC | True | Window selection rule. | `Literal['baseline', 'sweep_edges']` |
| pre_epoch_id | null | — | — | QC | True | Local pre baseline ID, absent for sweep edges. | `int \| None` |
| pre_start_s | null | s | — | QC | True | Inclusive pre window start. | `float \| None` |
| pre_stop_s | null | s | — | QC | True | Exclusive pre window stop. | `float \| None` |
| pre_count | 0 | samples | — | QC | True | Number of pre voltage samples. | `int` |
| pre_mean_mv | null | mV | Mean | QC | True | Mean raw pre voltage. | `float \| None` |
| pre_rms_mv | null | mV | RMS | QC | True | RMS around the pre mean. | `float \| None` |
| pre_peak_to_peak_mv | null | mV | Peak to peak | QC | True | Maximum minus minimum pre voltage. | `float \| None` |
| pre_slope_mv_per_s | null | mV/s | Slope | QC | True | Least-squares pre slope. | `float \| None` |
| pre_fit_start_mv | null | mV | — | QC | True | Fitted voltage at pre start. | `float \| None` |
| pre_fit_stop_mv | null | mV | — | QC | True | Fitted voltage at pre stop. | `float \| None` |
| post_epoch_id | null | — | — | QC | True | Local post baseline ID, absent for sweep edges. | `int \| None` |
| post_start_s | null | s | — | QC | True | Inclusive post window start. | `float \| None` |
| post_stop_s | null | s | — | QC | True | Exclusive post window stop. | `float \| None` |
| post_count | 0 | samples | — | QC | True | Number of post voltage samples. | `int` |
| post_mean_mv | null | mV | Mean | QC | True | Mean raw post voltage. | `float \| None` |
| post_rms_mv | null | mV | RMS | QC | True | RMS around the post mean. | `float \| None` |
| post_peak_to_peak_mv | null | mV | Peak to peak | QC | True | Maximum minus minimum post voltage. | `float \| None` |
| post_slope_mv_per_s | null | mV/s | Slope | QC | True | Least-squares post slope. | `float \| None` |
| post_fit_start_mv | null | mV | — | QC | True | Fitted voltage at post start. | `float \| None` |
| post_fit_stop_mv | null | mV | — | QC | True | Fitted voltage at post stop. | `float \| None` |
| delta_vm_mv | null | mV | Mean change | QC | True | Post mean minus pre mean. | `float \| None` |
| delta_rms_mv | null | mV | RMS change | QC | True | Post RMS minus pre RMS. | `float \| None` |
| issues | [] | — | — | — | — | — | `tuple[sanpy2.native_analysis.issues.AnalysisIssue, ...]` |

## FiStepResult

Measure firing in one sweep's selected stimulus epoch.

Count thresholds from the inclusive start to the exclusive stop.
Only intervals with both thresholds inside the stimulus contribute
to instantaneous rates. One spike gives latency, two give an interval
and three allow frequency ratios. Silent steps retain a zero rate.
The recording's FiResult summarizes these steps across currents.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| epoch_id | Required | — | — | FI | True | Local stimulus ID. | `int` |
| start_s | Required | s | — | FI | True | Inclusive stimulus onset. | `float` |
| stop_s | Required | s | — | FI | True | Exclusive stimulus end. | `float` |
| duration_s | Required | s | — | FI | True | Stimulus length. | `float` |
| holding_current_pa | Required | pA | — | FI | True | Adjacent baseline current. | `float \| None` |
| delta_current_pa | Required | pA | — | FI | True | Stimulus minus holding current. | `float \| None` |
| spike_count | Required | — | — | FI | True | Thresholds in this stimulus. | `int` |
| frequency_hz | Required | Hz | — | FI | True | Spike count divided by stimulus duration. | `float` |
| first_spike_latency_s | null | s | — | FI | True | First threshold minus stimulus onset. | `float \| None` |
| first_isi_s | null | s | — | FI | True | First complete stimulus interval. | `float \| None` |
| second_isi_s | null | s | — | FI | True | Second complete stimulus interval. | `float \| None` |
| last_isi_s | null | s | — | FI | True | Last complete stimulus interval. | `float \| None` |
| mean_isi_s | null | s | — | FI | True | Arithmetic mean of complete intervals. | `float \| None` |
| first_frequency_hz | null | Hz | — | FI | True | Reciprocal of first ISI. | `float \| None` |
| second_frequency_hz | null | Hz | — | FI | True | Reciprocal of second ISI. | `float \| None` |
| last_frequency_hz | null | Hz | — | FI | True | Reciprocal of last ISI. | `float \| None` |
| mean_instantaneous_frequency_hz | null | Hz | — | FI | True | Mean of reciprocal ISIs. | `float \| None` |
| max_instantaneous_frequency_hz | null | Hz | — | FI | True | Largest reciprocal ISI. | `float \| None` |
| first_second_frequency_ratio | null | ratio | — | FI | True | First divided by second frequency. | `float \| None` |
| first_last_frequency_ratio | null | ratio | — | FI | True | First divided by last frequency. | `float \| None` |
| included_in_fi_fit | false | — | — | FI | True | Contributed to a fitted current-level mean. | `bool` |
| issues | [] | — | — | — | — | — | `tuple[sanpy2.native_analysis.issues.AnalysisIssue, ...]` |

## FiResult

Summarize a recording's firing rates and fitted FI relationship.

Observed rheobase and monotonicity use the full set of eligible steps.
Regression uses only selected current levels, averaging repeated rates
at each level. A decrease in mean rate produces a warning and does not
prevent fitting. If the fit fails, independent summaries remain available.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| observed_rheobase_pa | null | pA | — | FI | True | Lowest positive increment with spikes. | `float \| None` |
| rheobase_sweep_id | null | — | — | FI | True | First firing sweep at observed rheobase. | `int \| None` |
| max_frequency_hz | null | Hz | — | FI | True | Maximum individual step rate. | `float \| None` |
| fi_monotonic | null | — | — | FI | True | Nondecreasing mean rates across all tested levels. | `bool \| None` |
| fi_decrease_count | null | — | — | FI | True | Adjacent current levels with decreasing rate. | `int \| None` |
| fi_max_decrease_hz | null | Hz | — | FI | True | Largest adjacent decrease magnitude. | `float \| None` |
| fi_fit_point_count | 0 | — | — | FI | True | Distinct levels selected for fitting. | `int` |
| fi_fit_current_min_pa | null | pA | — | FI | True | Lowest selected level. | `float \| None` |
| fi_fit_current_max_pa | null | pA | — | FI | True | Highest selected level. | `float \| None` |
| fi_slope_hz_per_pa | null | Hz/pA | — | FI | True | OLS slope of current-level mean rates. | `float \| None` |
| fi_intercept_hz | null | Hz | — | FI | True | Fitted rate at zero current increment. | `float \| None` |
| fi_r_squared | null | — | — | FI | True | Fraction of variance explained, null for constant rates. | `float \| None` |
| fi_x_intercept_pa | null | pA | — | FI | True | Extrapolated current at zero fitted rate. | `float \| None` |
| issues | [] | — | — | — | — | — | `tuple[sanpy2.native_analysis.issues.AnalysisIssue, ...]` |

## StepProvenance

Record when one analysis step started and which software ran it.

The stamp travels with retained measurements across reruns of other
steps. The Git commit can be absent outside a source checkout.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| started_at | Required | — | — | — | — | — | `pydantic.types.AwareDatetime` |
| sanpy2_version | Required | — | — | — | — | — | `str` |
| sanpy2_git_commit | Required | — | — | — | — | — | `str \| None` |

## AnalysisProvenance

Link a recording source to the execution history of a single snapshot.

Each enabled step in AnalysisSettings has a matching StepProvenance.
A missing stamp means the step is absent from this snapshot. A stamp
records execution even when measurements failed on individual sweeps.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| analyzer | "native" | — | — | — | — | — | `Literal['native']` |
| source | Required | — | — | — | — | — | `sanpy2.recording.SourceProvenance` |
| detection | null | — | — | — | — | — | `StepProvenance \| None` |
| seal_test | null | — | — | — | — | — | `StepProvenance \| None` |
| stim_passive | null | — | — | — | — | — | `StepProvenance \| None` |
| qc | null | — | — | — | — | — | `StepProvenance \| None` |
| fi | null | — | — | — | — | — | `StepProvenance \| None` |

## RecordedSpike

Attach a detected SpikeResult to its sweep-local onset epoch.

The threshold time determines membership even if the peak falls in a
later epoch. FI and stimulus passive analysis use this assignment.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| spike_id | Required | — | — | Identity | True | Zero-based event index. | `int` |
| isi_s | null | s | — | Timing | True | Threshold interval from previous spike in this sweep, including across epochs. | `float \| None` |
| instantaneous_frequency_hz | null | Hz | — | Timing | True | Reciprocal of isi_s at the later threshold. Missing on the first sweep spike. | `float \| None` |
| threshold_sample | Required | samples | — | Onset | True | Start of the above-threshold interval containing maximum upstroke. | `int` |
| threshold_s | Required | s | — | Onset | True | Time of onset. | `float` |
| threshold_mv | Required | mV | Onset | Onset | True | Voltage at onset. | `float` |
| threshold_dvdt | Required | mV/ms | — | Onset | True | Derivative at the onset sample. | `float` |
| peak_sample | Required | samples | — | Peak | True | Sample of the voltage maximum. | `int` |
| peak_s | Required | s | — | Peak | True | Time of peak. | `float` |
| peak_mv | Required | mV | Peak | Peak | True | Voltage at peak. | `float` |
| height_mv | Required | mV | — | Peak | True | Peak minus onset voltage. | `float` |
| upstroke_sample | Required | samples | — | Upstroke | True | Maximum rising derivative sample. | `int` |
| upstroke_s | Required | s | — | Upstroke | True | Time of maximum upstroke. | `float` |
| upstroke_mv | Required | mV | — | Upstroke | True | Voltage at maximum upstroke. | `float` |
| upstroke_dvdt | Required | mV/ms | Upstroke | Upstroke | True | Maximum derivative before peak. | `float` |
| downstroke_sample | null | samples | — | Downstroke | True | Minimum falling derivative sample. | `int \| None` |
| downstroke_s | null | s | — | Downstroke | True | Time of maximum downstroke. | `float \| None` |
| downstroke_mv | null | mV | — | Downstroke | True | Voltage at maximum downstroke. | `float \| None` |
| downstroke_dvdt | null | mV/ms | Downstroke | Downstroke | True | Most negative derivative through return to onset voltage. | `float \| None` |
| upstroke_downstroke_ratio | null | — | Upstroke/downstroke ratio | Upstroke | True | Maximum upstroke divided by the magnitude of the maximum downstroke. | `float \| None` |
| trough_sample | null | samples | — | Trough | True | First sample at the post-peak minimum. | `int \| None` |
| trough_s | null | s | — | Trough | True | Time of the post-peak minimum. | `float \| None` |
| trough_mv | null | mV | Trough | Trough | True | Lowest voltage in the post-peak search interval. | `float \| None` |
| trough_latency_s | null | s | — | Trough | True | Time from peak to trough. | `float \| None` |
| trough_amplitude_mv | null | mV | Trough amplitude | Trough | True | Onset voltage minus trough voltage. | `float \| None` |
| hw10_s | null | s | HW10 | Widths | True | Width at 10% of threshold-to-peak height. | `float \| None` |
| hw10_rising_s | null | s | HW10 rising | Widths | True | Interpolated HW10 rising crossing. | `float \| None` |
| hw10_falling_s | null | s | HW10 falling | Widths | True | Interpolated HW10 falling crossing. | `float \| None` |
| hw10_mv | null | mV | — | Widths | True | 10% crossing voltage. | `float \| None` |
| hw20_s | null | s | HW20 | Widths | True | Width at 20% of threshold-to-peak height. | `float \| None` |
| hw20_rising_s | null | s | HW20 rising | Widths | True | Interpolated HW20 rising crossing. | `float \| None` |
| hw20_falling_s | null | s | HW20 falling | Widths | True | Interpolated HW20 falling crossing. | `float \| None` |
| hw20_mv | null | mV | — | Widths | True | 20% crossing voltage. | `float \| None` |
| hw50_s | null | s | HW50 | Widths | True | Width at 50% of threshold-to-peak height. | `float \| None` |
| hw50_rising_s | null | s | HW50 rising | Widths | True | Interpolated HW50 rising crossing. | `float \| None` |
| hw50_falling_s | null | s | HW50 falling | Widths | True | Interpolated HW50 falling crossing. | `float \| None` |
| hw50_mv | null | mV | — | Widths | True | 50% crossing voltage. | `float \| None` |
| hw80_s | null | s | HW80 | Widths | True | Width at 80% of threshold-to-peak height. | `float \| None` |
| hw80_rising_s | null | s | HW80 rising | Widths | True | Interpolated HW80 rising crossing. | `float \| None` |
| hw80_falling_s | null | s | HW80 falling | Widths | True | Interpolated HW80 falling crossing. | `float \| None` |
| hw80_mv | null | mV | — | Widths | True | 80% crossing voltage. | `float \| None` |
| hw90_s | null | s | HW90 | Widths | True | Width at 90% of threshold-to-peak height. | `float \| None` |
| hw90_rising_s | null | s | HW90 rising | Widths | True | Interpolated HW90 rising crossing. | `float \| None` |
| hw90_falling_s | null | s | HW90 falling | Widths | True | Interpolated HW90 falling crossing. | `float \| None` |
| hw90_mv | null | mV | — | Widths | True | 90% crossing voltage. | `float \| None` |
| fast_ahp_sample | null | samples | — | Fast AHP | True | First sample of the confirmed trough. | `int \| None` |
| fast_ahp_s | null | s | — | Fast AHP | True | Time of the trough. | `float \| None` |
| fast_ahp_mv | null | mV | Fast AHP | Fast AHP | True | Minimum voltage below onset with subsequent recovery. | `float \| None` |
| fast_ahp_amplitude_mv | null | mV | Fast AHP amplitude | Fast AHP | True | Onset voltage minus trough voltage. | `float \| None` |
| fast_ahp_latency_s | null | s | — | Fast AHP | True | Time from peak to trough. | `float \| None` |
| fast_ahp_hw50_mv | null | mV | — | Fast AHP | True | Midpoint of onset and trough voltages. | `float \| None` |
| fast_ahp_hw50_falling_s | null | s | Fast AHP HW50 falling | Fast AHP | True | Interpolated Fast AHP HW50 falling crossing. | `float \| None` |
| fast_ahp_hw50_rising_s | null | s | Fast AHP HW50 rising | Fast AHP | True | Interpolated Fast AHP HW50 rising crossing. | `float \| None` |
| fast_ahp_hw50_s | null | s | Fast AHP HW50 | Fast AHP | True | Recovery minus descending half crossing time. | `float \| None` |
| issues | [] | — | — | Quality | True | Feature diagnostics for this event. | `tuple[sanpy2.native_analysis.issues.AnalysisIssue, ...]` |
| epoch_id | Required | — | Onset epoch ID | Identity | True | Sweep-local ID of the epoch containing the spike threshold time (threshold_s). | `int` |
| epoch_role | Required | — | Onset epoch role | Identity | True | Experimental role of the epoch containing threshold_s, even if the peak occurs later in another epoch. | `sanpy2.epochs.EpochRole` |

## SweepResult

Collect measurements and diagnostics for one source sweep.

Detection status is 'ok' for a completed pass, including a quiet sweep
with spikes=(). When spikes is None, detection_status distinguishes 'not_requested',
'failed' and 'excluded'. An incomplete voltage response excludes the
sweep from measurement.

Seal tests and QC can exist without detection. Stimulus passive results
require a spike-free selected epoch. FI steps can include firing or
silent stimuli. Each result retains its own measurement issues.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sweep_id | Required | — | — | Identity | True | Source sweep identifier. | `int` |
| fi | null | — | — | — | — | — | `sanpy2.native_analysis.fi.FiStepResult \| None` |
| qc | null | — | — | — | — | — | `sanpy2.native_analysis.qc.QcResult \| None` |
| seal_test | null | — | — | — | — | — | `sanpy2.native_analysis.passive.PassiveResult \| None` |
| stim_passive | null | — | — | — | — | — | `sanpy2.native_analysis.passive.PassiveResult \| None` |
| spikes | null | — | — | — | — | — | `tuple[RecordedSpike, ...] \| None` |
| issues | [] | — | — | — | — | — | `tuple[sanpy2.native_analysis.issues.AnalysisIssue, ...]` |

## FileResult

Summarize spike detection coverage for one recording.

AnalysisRun.file counts successful and failed sweeps separately.
Excluded and unrequested sweeps contribute to neither count. The total
is zero for successful silent sweeps and null if none succeeded.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| detection_success_count | Required | — | — | Quality | True | Sweeps with successful spike detection, including zero spikes. | `int` |
| detection_failure_count | Required | — | — | Quality | True | Sweeps where spike detection failed. | `int` |
| detection_excluded_count | Required | — | — | Quality | True | Sweeps excluded by the loader. | `int` |
| spike_count | Required | — | — | Detection | True | Total detections, null if no sweep completed detection. | `int \| None` |

## RunMetadata

Identify a snapshot and describe how its measurements were produced.

The recording ID links snapshots from the same recording. Each rerun
gets a fresh run ID. Settings describe the retained requests and
provenance identifies the source and execution of each step.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |
| settings | Required | — | — | — | — | — | `sanpy2.native_analysis.settings.AnalysisSettings` |
| provenance | Required | — | — | — | — | — | `AnalysisProvenance` |

## AnalysisRun

Represent an immutable snapshot of one recording's analysis.

Each SweepResult owns its events, passive responses, QC and FI step.
The run owns the recording-wide FI summary and derives file totals
from sweep outcomes. RunMetadata links these results to the effective
settings and the software used for each retained step.

Use get_sweep() with a source sweep ID or to_tables() for scalar rows.
Waveforms remain on the Recording. Call check_recording() before
combining a loaded snapshot with its source traces.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |
| settings | Required | — | — | — | — | — | `sanpy2.native_analysis.settings.AnalysisSettings` |
| provenance | Required | — | — | — | — | — | `AnalysisProvenance` |
| issues | [] | — | — | — | — | — | `tuple[sanpy2.native_analysis.issues.AnalysisIssue, ...]` |
| fi | null | — | — | — | — | — | `sanpy2.native_analysis.fi.FiResult \| None` |
| sweeps | Required | — | — | Results | True | Results in recording order. | `tuple[SweepResult, ...]` |

## BatchReportRow

Report one attempted group or a source failure, including unsuccessful jobs.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| detection_coverage | Required | — | — | Analysis | True | Detection coverage independent of storage. | `Literal['complete', 'partial', 'failed', 'not_run']` |
| entry | Required | — | — | Source | True | Source catalog entry. | `str` |
| source | Required | — | — | Source | True | Original path or URL when known. | `str \| None` |
| group_index | Required | — | — | Source | True | Zero-based group within the source. | `int \| None` |
| batch_status | Required | — | — | Batch | True | Execution outcome independent of spike detection coverage. | `Literal['analyzed', 'saved', 'failed']` |
| output_path | Required | — | — | Batch | True | Relative store directory when published. | `str \| None` |
| recording_id | Required | — | — | Identity | False | Recording ID, available before saving. | `str \| None` |
| run_id | Required | — | — | Identity | False | Run created by this job. | `str \| None` |
| detection_success_count | Required | — | — | Analysis | True | Sweeps with successful spike detection, including zero spikes. | `int \| None` |
| detection_failure_count | Required | — | — | Analysis | True | Sweeps where spike detection failed. | `int \| None` |
| detection_excluded_count | Required | — | — | Analysis | True | Sweeps excluded by the loader. | `int \| None` |
| spike_count | Required | — | — | Analysis | True | Total for successful sweeps, null if none succeeded. | `int \| None` |
| error | Required | — | — | Batch | True | Batch execution failure. Detection diagnostics are in the issues table. | `str \| None` |

## TableLink

Relative links to a CSV, its row schema and optional NicePool workspace.

Large pooled tables also have a gzip copy of the same CSV for faster
downloads. The CSV is always present and remains authoritative.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| path | Required | — | — | — | — | — | `str` |
| gzip_path | null | — | — | — | — | — | `str \| None` |
| schema_path | Required | — | — | — | — | — | `str` |
| nicepool_state_path | null | — | — | — | — | — | `str \| None` |
| nicepool_presets_path | null | — | — | — | — | — | `str \| None` |

## CollectionIndex

Open the collection table for browsing or the batch report for job diagnostics.

Table names are restricted because SanPy2 builds file paths from them.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| format | "sanpy2" | — | — | — | — | — | `Literal['sanpy2']` |
| layout_version | 2 | — | — | — | — | — | `Literal[2]` |
| sanpy2_version | Generated at runtime | — | — | — | — | — | `str` |
| schema_path | "sanpy2/schemas/collection_index.json" | — | — | — | — | — | `str` |
| csv_null | "" | — | — | — | — | — | `Literal['']` |
| kind | "collection" | — | — | — | — | — | `Literal['collection']` |
| tables | Required | — | — | — | — | — | `dict[TableName, TableLink]` |

## NwbSeriesLink

Identify a complete series in the generated recording.nwb.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| name | Required | — | — | — | — | — | `str` |
| sample_count | Required | — | — | — | — | — | `int` |

## NwbWaveformLink

Locate the exported acquisition and optional stimulus for one sweep.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| response | Required | — | — | — | — | — | `NwbSeriesLink` |
| command | Required | — | — | — | — | — | `NwbSeriesLink \| None` |

## ArrayLink

A one-dimensional Zarr array and its physical unit.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| path | Required | — | — | — | — | — | `str` |
| units | Required | — | — | — | — | — | `str` |

## SweepIndex

Locate a sweep's group metadata and available signal arrays.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sweep_id | Required | — | — | — | — | — | `int` |
| attributes_path | Required | — | — | — | — | — | `str` |
| arrays | Required | — | — | — | — | — | `dict[str, ArrayLink]` |

## RunIndex

Locate run attributes, settings schemas and result tables.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| run_id | Required | — | — | — | — | — | `str` |
| results_schema_version | Required | — | — | — | — | — | `int` |
| attributes_path | Required | — | — | — | — | — | `str` |
| schema_paths | Required | — | — | — | — | — | `dict[str, str]` |
| tables | Required | — | — | — | — | — | `dict[str, TableLink]` |

## RecordingIndex

Locate recording and sweep attributes, arrays and all published runs.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| format | "sanpy2" | — | — | — | — | — | `Literal['sanpy2']` |
| layout_version | 2 | — | — | — | — | — | `Literal[2]` |
| sanpy2_version | Generated at runtime | — | — | — | — | — | `str` |
| schema_path | "sanpy2/schemas/recording/recording_index.json" | — | — | — | — | — | `str` |
| csv_null | "" | — | — | — | — | — | `Literal['']` |
| kind | "recording" | — | — | — | — | — | `Literal['recording']` |
| recording_id | Required | — | — | — | — | — | `str` |
| attributes_path | "sanpy2/recording/zarr.json" | — | — | — | — | — | `str` |
| waveform_backend | Required | — | — | — | — | — | `Literal['zarr', 'nwb']` |
| nwb_path | Required | — | — | — | — | — | `str \| None` |
| nwb_identifier | Required | — | — | — | — | — | `str \| None` |
| schema_paths | Required | — | — | — | — | — | `dict[str, str]` |
| sweeps | Required | — | — | — | — | — | `tuple[SweepIndex, ...]` |
| runs | Required | — | — | — | — | — | `tuple[RunIndex, ...]` |

## Contributor

DANDI attribution. Preserve additional standard fields such as affiliations.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| name | Required | — | — | Attribution | True | Person or organization credited. | `str` |
| schemaKey | "Person" | — | — | Attribution | True | Person or Organization. | `str` |
| roleName | [] | — | — | Attribution | True | DataCite roles for this derivative. | `tuple[str, ...]` |
| email | null | — | — | Attribution | True | Required for the designated contact. | `str \| None` |
| identifier | null | — | — | Attribution | True | Contributor identifier such as ORCID. | `str \| None` |

## DandisetExportConfig

Local dataset description. Supply investigator-approved attribution and rights.

Each recording supplies its own subject fields and acquisition time. A shared
species may fill missing experimental metadata without changing the recording.
Leave identifier unset for a new derivative, even when the source has an ID.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| name | Required | — | — | Dataset | True | Dataset title. | `str` |
| description | Required | — | — | Dataset | True | Dataset description. | `str` |
| license | Required | — | — | Dataset | True | Explicit license, e.g. spdx:CC0-1.0. | `str` |
| identifier | null | — | — | Dataset | True | Existing target DANDI identifier, six digits. | `str \| None` |
| keywords | [] | — | — | Dataset | True | Search keywords. | `tuple[str, ...]` |
| study_target | [] | — | — | Dataset | True | Study objectives. | `tuple[str, ...]` |
| acknowledgement | null | — | — | Attribution | True | Funding and other credit. | `str \| None` |
| protocol | [] | — | — | Dataset | True | Protocol links. | `tuple[str, ...]` |
| ethics_approval | [] | — | — | Dataset | True | Source ethics approvals to review. | `tuple[dict, ...]` |
| related_resources | [] | — | — | Attribution | True | Publication and other resource links. | `tuple[dict, ...]` |
| contributors | [] | — | — | Attribution | True | People and organizations to credit. | `tuple[Contributor, ...]` |
| source_urls | [] | — | — | Attribution | True | Additional source dataset or DOI links. | `tuple[pydantic.networks.AnyHttpUrl, ...]` |
| species | null | — | — | Subject | True | Species for recordings missing it. | `str \| None` |

## FiRow

One FiResult with recording and run identifiers. See IssueRow for diagnostics.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |
| observed_rheobase_pa | null | pA | — | FI | True | Lowest positive increment with spikes. | `float \| None` |
| rheobase_sweep_id | null | — | — | FI | True | First firing sweep at observed rheobase. | `int \| None` |
| max_frequency_hz | null | Hz | — | FI | True | Maximum individual step rate. | `float \| None` |
| fi_monotonic | null | — | — | FI | True | Nondecreasing mean rates across all tested levels. | `bool \| None` |
| fi_decrease_count | null | — | — | FI | True | Adjacent current levels with decreasing rate. | `int \| None` |
| fi_max_decrease_hz | null | Hz | — | FI | True | Largest adjacent decrease magnitude. | `float \| None` |
| fi_fit_point_count | 0 | — | — | FI | True | Distinct levels selected for fitting. | `int` |
| fi_fit_current_min_pa | null | pA | — | FI | True | Lowest selected level. | `float \| None` |
| fi_fit_current_max_pa | null | pA | — | FI | True | Highest selected level. | `float \| None` |
| fi_slope_hz_per_pa | null | Hz/pA | — | FI | True | OLS slope of current-level mean rates. | `float \| None` |
| fi_intercept_hz | null | Hz | — | FI | True | Fitted rate at zero current increment. | `float \| None` |
| fi_r_squared | null | — | — | FI | True | Fraction of variance explained, null for constant rates. | `float \| None` |
| fi_x_intercept_pa | null | pA | — | FI | True | Extrapolated current at zero fitted rate. | `float \| None` |

## FiStepRow

One FiStepResult with recording, run and sweep identifiers. See IssueRow for diagnostics.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |
| sweep_id | Required | — | — | Identity | True | Source sweep identifier. | `int` |
| epoch_id | Required | — | — | FI | True | Local stimulus ID. | `int` |
| start_s | Required | s | — | FI | True | Inclusive stimulus onset. | `float` |
| stop_s | Required | s | — | FI | True | Exclusive stimulus end. | `float` |
| duration_s | Required | s | — | FI | True | Stimulus length. | `float` |
| holding_current_pa | Required | pA | — | FI | True | Adjacent baseline current. | `float \| None` |
| delta_current_pa | Required | pA | — | FI | True | Stimulus minus holding current. | `float \| None` |
| spike_count | Required | — | — | FI | True | Thresholds in this stimulus. | `int` |
| frequency_hz | Required | Hz | — | FI | True | Spike count divided by stimulus duration. | `float` |
| first_spike_latency_s | null | s | — | FI | True | First threshold minus stimulus onset. | `float \| None` |
| first_isi_s | null | s | — | FI | True | First complete stimulus interval. | `float \| None` |
| second_isi_s | null | s | — | FI | True | Second complete stimulus interval. | `float \| None` |
| last_isi_s | null | s | — | FI | True | Last complete stimulus interval. | `float \| None` |
| mean_isi_s | null | s | — | FI | True | Arithmetic mean of complete intervals. | `float \| None` |
| first_frequency_hz | null | Hz | — | FI | True | Reciprocal of first ISI. | `float \| None` |
| second_frequency_hz | null | Hz | — | FI | True | Reciprocal of second ISI. | `float \| None` |
| last_frequency_hz | null | Hz | — | FI | True | Reciprocal of last ISI. | `float \| None` |
| mean_instantaneous_frequency_hz | null | Hz | — | FI | True | Mean of reciprocal ISIs. | `float \| None` |
| max_instantaneous_frequency_hz | null | Hz | — | FI | True | Largest reciprocal ISI. | `float \| None` |
| first_second_frequency_ratio | null | ratio | — | FI | True | First divided by second frequency. | `float \| None` |
| first_last_frequency_ratio | null | ratio | — | FI | True | First divided by last frequency. | `float \| None` |
| included_in_fi_fit | false | — | — | FI | True | Contributed to a fitted current-level mean. | `bool` |

## QcRow

One QcResult with recording, run and sweep identifiers. See IssueRow for diagnostics.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |
| sweep_id | Required | — | — | Identity | True | Source sweep identifier. | `int` |
| window_source | Required | — | — | QC | True | Window selection rule. | `Literal['baseline', 'sweep_edges']` |
| pre_epoch_id | null | — | — | QC | True | Local pre baseline ID, absent for sweep edges. | `int \| None` |
| pre_start_s | null | s | — | QC | True | Inclusive pre window start. | `float \| None` |
| pre_stop_s | null | s | — | QC | True | Exclusive pre window stop. | `float \| None` |
| pre_count | 0 | samples | — | QC | True | Number of pre voltage samples. | `int` |
| pre_mean_mv | null | mV | Mean | QC | True | Mean raw pre voltage. | `float \| None` |
| pre_rms_mv | null | mV | RMS | QC | True | RMS around the pre mean. | `float \| None` |
| pre_peak_to_peak_mv | null | mV | Peak to peak | QC | True | Maximum minus minimum pre voltage. | `float \| None` |
| pre_slope_mv_per_s | null | mV/s | Slope | QC | True | Least-squares pre slope. | `float \| None` |
| pre_fit_start_mv | null | mV | — | QC | True | Fitted voltage at pre start. | `float \| None` |
| pre_fit_stop_mv | null | mV | — | QC | True | Fitted voltage at pre stop. | `float \| None` |
| post_epoch_id | null | — | — | QC | True | Local post baseline ID, absent for sweep edges. | `int \| None` |
| post_start_s | null | s | — | QC | True | Inclusive post window start. | `float \| None` |
| post_stop_s | null | s | — | QC | True | Exclusive post window stop. | `float \| None` |
| post_count | 0 | samples | — | QC | True | Number of post voltage samples. | `int` |
| post_mean_mv | null | mV | Mean | QC | True | Mean raw post voltage. | `float \| None` |
| post_rms_mv | null | mV | RMS | QC | True | RMS around the post mean. | `float \| None` |
| post_peak_to_peak_mv | null | mV | Peak to peak | QC | True | Maximum minus minimum post voltage. | `float \| None` |
| post_slope_mv_per_s | null | mV/s | Slope | QC | True | Least-squares post slope. | `float \| None` |
| post_fit_start_mv | null | mV | — | QC | True | Fitted voltage at post start. | `float \| None` |
| post_fit_stop_mv | null | mV | — | QC | True | Fitted voltage at post stop. | `float \| None` |
| delta_vm_mv | null | mV | Mean change | QC | True | Post mean minus pre mean. | `float \| None` |
| delta_rms_mv | null | mV | RMS change | QC | True | Post RMS minus pre RMS. | `float \| None` |

## FileRow

Link a recording's detection totals to one run.

The file table contains one such summary even when detection was disabled.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| detection_success_count | Required | — | — | Quality | True | Sweeps with successful spike detection, including zero spikes. | `int` |
| detection_failure_count | Required | — | — | Quality | True | Sweeps where spike detection failed. | `int` |
| detection_excluded_count | Required | — | — | Quality | True | Sweeps excluded by the loader. | `int` |
| spike_count | Required | — | — | Detection | True | Total detections, null if no sweep completed detection. | `int \| None` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |

## SweepRow

Report detection status for each source sweep in a run.

The sweep remains visible when it has no spike rows. Use detection_status to
distinguish a successful zero count from an unavailable count.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |
| sweep_id | Required | — | — | Identity | True | Source sweep identifier. | `int` |
| detection_status | Required | — | — | Quality | True | Sweep detection outcome. | `Literal['ok', 'failed', 'excluded', 'not_requested']` |
| spike_count | Required | — | — | Detection | True | Accepted events, null without successful detection. | `int \| None` |

## SpikeRow

One RecordedSpike with recording, run and sweep identifiers. See IssueRow for diagnostics.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |
| sweep_id | Required | — | — | Identity | True | Source sweep identifier. | `int` |
| spike_id | Required | — | — | Identity | True | Zero-based event index. | `int` |
| isi_s | null | s | — | Timing | True | Threshold interval from previous spike in this sweep, including across epochs. | `float \| None` |
| instantaneous_frequency_hz | null | Hz | — | Timing | True | Reciprocal of isi_s at the later threshold. Missing on the first sweep spike. | `float \| None` |
| threshold_sample | Required | samples | — | Onset | True | Start of the above-threshold interval containing maximum upstroke. | `int` |
| threshold_s | Required | s | — | Onset | True | Time of onset. | `float` |
| threshold_mv | Required | mV | Onset | Onset | True | Voltage at onset. | `float` |
| threshold_dvdt | Required | mV/ms | — | Onset | True | Derivative at the onset sample. | `float` |
| peak_sample | Required | samples | — | Peak | True | Sample of the voltage maximum. | `int` |
| peak_s | Required | s | — | Peak | True | Time of peak. | `float` |
| peak_mv | Required | mV | Peak | Peak | True | Voltage at peak. | `float` |
| height_mv | Required | mV | — | Peak | True | Peak minus onset voltage. | `float` |
| upstroke_sample | Required | samples | — | Upstroke | True | Maximum rising derivative sample. | `int` |
| upstroke_s | Required | s | — | Upstroke | True | Time of maximum upstroke. | `float` |
| upstroke_mv | Required | mV | — | Upstroke | True | Voltage at maximum upstroke. | `float` |
| upstroke_dvdt | Required | mV/ms | Upstroke | Upstroke | True | Maximum derivative before peak. | `float` |
| downstroke_sample | null | samples | — | Downstroke | True | Minimum falling derivative sample. | `int \| None` |
| downstroke_s | null | s | — | Downstroke | True | Time of maximum downstroke. | `float \| None` |
| downstroke_mv | null | mV | — | Downstroke | True | Voltage at maximum downstroke. | `float \| None` |
| downstroke_dvdt | null | mV/ms | Downstroke | Downstroke | True | Most negative derivative through return to onset voltage. | `float \| None` |
| upstroke_downstroke_ratio | null | — | Upstroke/downstroke ratio | Upstroke | True | Maximum upstroke divided by the magnitude of the maximum downstroke. | `float \| None` |
| trough_sample | null | samples | — | Trough | True | First sample at the post-peak minimum. | `int \| None` |
| trough_s | null | s | — | Trough | True | Time of the post-peak minimum. | `float \| None` |
| trough_mv | null | mV | Trough | Trough | True | Lowest voltage in the post-peak search interval. | `float \| None` |
| trough_latency_s | null | s | — | Trough | True | Time from peak to trough. | `float \| None` |
| trough_amplitude_mv | null | mV | Trough amplitude | Trough | True | Onset voltage minus trough voltage. | `float \| None` |
| hw10_s | null | s | HW10 | Widths | True | Width at 10% of threshold-to-peak height. | `float \| None` |
| hw10_rising_s | null | s | HW10 rising | Widths | True | Interpolated HW10 rising crossing. | `float \| None` |
| hw10_falling_s | null | s | HW10 falling | Widths | True | Interpolated HW10 falling crossing. | `float \| None` |
| hw10_mv | null | mV | — | Widths | True | 10% crossing voltage. | `float \| None` |
| hw20_s | null | s | HW20 | Widths | True | Width at 20% of threshold-to-peak height. | `float \| None` |
| hw20_rising_s | null | s | HW20 rising | Widths | True | Interpolated HW20 rising crossing. | `float \| None` |
| hw20_falling_s | null | s | HW20 falling | Widths | True | Interpolated HW20 falling crossing. | `float \| None` |
| hw20_mv | null | mV | — | Widths | True | 20% crossing voltage. | `float \| None` |
| hw50_s | null | s | HW50 | Widths | True | Width at 50% of threshold-to-peak height. | `float \| None` |
| hw50_rising_s | null | s | HW50 rising | Widths | True | Interpolated HW50 rising crossing. | `float \| None` |
| hw50_falling_s | null | s | HW50 falling | Widths | True | Interpolated HW50 falling crossing. | `float \| None` |
| hw50_mv | null | mV | — | Widths | True | 50% crossing voltage. | `float \| None` |
| hw80_s | null | s | HW80 | Widths | True | Width at 80% of threshold-to-peak height. | `float \| None` |
| hw80_rising_s | null | s | HW80 rising | Widths | True | Interpolated HW80 rising crossing. | `float \| None` |
| hw80_falling_s | null | s | HW80 falling | Widths | True | Interpolated HW80 falling crossing. | `float \| None` |
| hw80_mv | null | mV | — | Widths | True | 80% crossing voltage. | `float \| None` |
| hw90_s | null | s | HW90 | Widths | True | Width at 90% of threshold-to-peak height. | `float \| None` |
| hw90_rising_s | null | s | HW90 rising | Widths | True | Interpolated HW90 rising crossing. | `float \| None` |
| hw90_falling_s | null | s | HW90 falling | Widths | True | Interpolated HW90 falling crossing. | `float \| None` |
| hw90_mv | null | mV | — | Widths | True | 90% crossing voltage. | `float \| None` |
| fast_ahp_sample | null | samples | — | Fast AHP | True | First sample of the confirmed trough. | `int \| None` |
| fast_ahp_s | null | s | — | Fast AHP | True | Time of the trough. | `float \| None` |
| fast_ahp_mv | null | mV | Fast AHP | Fast AHP | True | Minimum voltage below onset with subsequent recovery. | `float \| None` |
| fast_ahp_amplitude_mv | null | mV | Fast AHP amplitude | Fast AHP | True | Onset voltage minus trough voltage. | `float \| None` |
| fast_ahp_latency_s | null | s | — | Fast AHP | True | Time from peak to trough. | `float \| None` |
| fast_ahp_hw50_mv | null | mV | — | Fast AHP | True | Midpoint of onset and trough voltages. | `float \| None` |
| fast_ahp_hw50_falling_s | null | s | Fast AHP HW50 falling | Fast AHP | True | Interpolated Fast AHP HW50 falling crossing. | `float \| None` |
| fast_ahp_hw50_rising_s | null | s | Fast AHP HW50 rising | Fast AHP | True | Interpolated Fast AHP HW50 rising crossing. | `float \| None` |
| fast_ahp_hw50_s | null | s | Fast AHP HW50 | Fast AHP | True | Recovery minus descending half crossing time. | `float \| None` |
| epoch_id | Required | — | Onset epoch ID | Identity | True | Sweep-local ID of the epoch containing the spike threshold time (threshold_s). | `int` |
| epoch_role | Required | — | Onset epoch role | Identity | True | Experimental role of the epoch containing threshold_s, even if the peak occurs later in another epoch. | `sanpy2.epochs.EpochRole` |

## PassiveRow

One PassiveResult with recording, run and sweep identifiers. See IssueRow for diagnostics.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |
| sweep_id | Required | — | — | Identity | True | Source sweep identifier. | `int` |
| role | Required | — | — | Identity | True | Selected pulse role. | `Literal['seal_test', 'stim']` |
| epoch_id | Required | — | — | Identity | True | Pulse ID on this sweep. | `int` |
| baseline_epoch_id | null | — | — | Identity | True | Immediately preceding baseline. | `int \| None` |
| pulse_start_s | Required | s | — | Timing | True | Pulse onset. | `float` |
| pulse_stop_s | Required | s | — | Timing | True | Pulse stop. | `float` |
| baseline_start_s | null | s | — | Timing | True | Bounded baseline start. | `float \| None` |
| steady_start_s | Required | s | — | Timing | True | Start of final averaging interval. | `float` |
| holding_current_pa | null | pA | — | Passive | True | Baseline command. | `float \| None` |
| pulse_current_pa | null | pA | — | Passive | True | Pulse command. | `float \| None` |
| delta_current_pa | null | pA | — | Passive | True | Pulse minus baseline current. | `float \| None` |
| baseline_mv | null | mV | Baseline | Passive | True | Pre-pulse mean. | `float \| None` |
| baseline_std_mv | null | mV | — | Passive | True | Population SD before the pulse. | `float \| None` |
| resting_mv | null | mV | — | Passive | True | Baseline mean at zero holding current. | `float \| None` |
| steady_mv | null | mV | Steady | Passive | True | Mean at pulse end. | `float \| None` |
| steady_std_mv | null | mV | — | Passive | True | Population SD in final interval. | `float \| None` |
| delta_voltage_mv | null | mV | ΔVm | Passive | True | Steady minus baseline voltage. | `float \| None` |
| input_resistance_mohm | null | MΩ | — | Passive | True | Signed steady ΔVm divided by ΔI. | `float \| None` |
| tau_s | null | s | Tau fit | Passive | True | Single exponential time constant. | `float \| None` |
| tau_fit_start_s | null | s | — | Tau | True | Requested fit start within pulse. | `float \| None` |
| tau_fit_stop_s | null | s | — | Tau | True | Bounded fit stop. | `float \| None` |
| tau_fit_amplitude_mv | null | mV | — | Tau | True | Fitted offset at pulse onset. | `float \| None` |
| tau_fit_asymptote_mv | null | mV | — | Tau | True | Fitted limiting voltage. | `float \| None` |
| tau_fit_rmse_mv | null | mV | — | Tau | True | Root mean squared fit residual. | `float \| None` |
| sag_min_sample | null | samples | — | Sag | True | First pulse minimum sample. | `int \| None` |
| sag_min_s | null | s | — | Sag | True | Time of pulse minimum. | `float \| None` |
| sag_min_mv | null | mV | Minimum | Passive | True | Minimum on negative pulse. | `float \| None` |
| sag_latency_s | null | s | — | Sag | True | Time from onset to minimum. | `float \| None` |
| sag_mv | null | mV | Sag | Passive | True | Steady minus minimum voltage. | `float \| None` |
| sag_ratio | null | ratio | — | Sag | True | Sag divided by baseline minus minimum. | `float \| None` |

## IssueRow

Locate a diagnostic after flattening the nested results of one run.

The owner determines which sweep, epoch and spike identifiers apply.
The issue index is local to that owner and can repeat across results.

| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| code | Required | — | — | Issue | True | Stable machine-readable reason. | `sanpy2.native_analysis.issues.IssueCode` |
| feature | Required | — | — | Issue | True | Affected result field. | `str` |
| description | Required | — | — | Issue | True | Measurement-specific diagnostic. | `str` |
| feature_group | null | — | — | Issue | True | Related measurement family. | `str \| None` |
| boundary | null | — | — | Issue | True | Limit of the measurement search. | `Optional[Literal['next_onset', 'sweep_end', 'measurement_window']]` |
| dependency | null | — | — | Issue | True | Unavailable prerequisite field. | `str \| None` |
| severity | "error" | — | — | Issue | True | Diagnostic severity. | `Literal['warning', 'error']` |
| recording_id | Required | — | — | Identity | True | Source recording identifier. | `str` |
| run_id | Generated at runtime | — | — | Identity | True | Unique analysis identifier. | `str` |
| owner | Required | — | — | Identity | True | Object reporting this issue. | `Literal['run', 'sweep', 'spike', 'passive', 'qc', 'fi', 'fi_step']` |
| sweep_id | Required | — | — | Identity | True | Source sweep, null for run issues. | `int \| None` |
| epoch_id | Required | — | — | Identity | True | Pulse or spike onset epoch. | `int \| None` |
| spike_id | Required | — | — | Identity | True | Event within the sweep, null for sweep issues. | `int \| None` |
| issue_id | Required | — | — | Identity | True | Zero-based issue index within the owner. | `int` |
