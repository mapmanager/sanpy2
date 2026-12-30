"""Standard NWB fields shared by ingestion and normalized recording export."""

# These session fields have identical names on AcquisitionMetadata and NWBFile.
SESSION_FIELDS = (
    "session_description", "session_id", "session_start_time", "timestamps_reference_time",
    "experimenter", "lab", "institution", "experiment_description", "protocol", "keywords",
    "related_publications", "notes", "data_collection", "surgery", "slices", "stimulus_notes",
    "pharmacology", "virus",
)
SUBJECT_FIELDS = ("species", "age", "sex", "genotype", "strain")
RESPONSE_FIELDS = ("gain", "bias_current", "bridge_balance", "capacitance_compensation",
                   "stimulus_description", "description", "comments", "resolution")
COMMAND_FIELDS = ("gain", "stimulus_description", "description", "comments", "resolution")
ELECTRODE_FIELDS = ("location", "resistance", "seal", "slice", "filtering", "initial_access_resistance")
