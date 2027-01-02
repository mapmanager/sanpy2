"""Export one normalized current-clamp recording to a new standalone NWB file.

All input comes from memory. The writer never opens the original acquisition,
copies unrelated NWB objects, or imports analysis and extension packages.
Equal recordings give byte-identical files with the same SanPy2, PyNWB and HDF5
versions, so that publishing tools can skip unchanged files.
"""

from hashlib import file_digest
import os
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid5

import h5py
import numpy as np
from pynwb import NWBFile, NWBHDF5IO, validate
from pynwb.file import Subject
from pynwb.icephys import IZeroClampSeries, CurrentClampSeries, CurrentClampStimulusSeries, IntracellularElectrode

from sanpy2._nwb_metadata import COMMAND_FIELDS, ELECTRODE_FIELDS, RESPONSE_FIELDS, SESSION_FIELDS, SUBJECT_FIELDS
from sanpy2.discovery import NwbSeriesLink, NwbWaveformLink
from sanpy2.recording import Recording, Sweep, Trace


CURRENT_CORRECTION = (
    "SanPy2 inferred raw stimulus values in pA despite source units of amperes "
    "with conversion 1 and zero offset. Export uses conversion 1e-12 A per stored unit."
)


_NO_ID = UUID(int=0)


def corrected_sweeps(recording: Recording) -> list[int]:
    """Identify commands whose physical scale was inferred during NWB ingest."""
    return [s.sweep_id for s in recording.sweeps if s.current is not None and s.nwb_source
            and s.nwb_source.current_calibration and s.nwb_source.current_calibration.inferred_raw_pa]


def _source_notes(recording: Recording) -> str:
    """Retain laboratory notes and append source evidence to derivative NWB files."""
    source = recording.source
    lines = [recording.acquisition.notes or ""]
    ids = sorted({s.nwb_source.file_identifier for s in recording.sweeps if s.nwb_source})
    if ids:
        filename = source.dandi.asset_path if source.dandi else Path(source.locator).name
        lines.append(f"SanPy2 source NWB: {filename} (identifier: {', '.join(ids)})")
        if source.dandi:
            for key in ("dandiset_id", "version", "asset_id"):
                if value := getattr(source.dandi, key):
                    lines.append(f"DANDI {key}: {value}")
        if source.nwb_creation_dates:
            lines.append("Source file_create_date: " + ", ".join(d.isoformat() for d in source.nwb_creation_dates))
    if corrected := corrected_sweeps(recording):
        lines.append(f"{CURRENT_CORRECTION} Sweep IDs: {corrected}")
    return "\n".join(filter(None, lines))


def _session(recording: Recording) -> NWBFile:
    """Map standard session and subject fields without a final file identifier.

    The creation date is the source file's history, or the session start when the
    source has none. SourceProvenance.ingested_at holds the time SanPy2 read it.
    """
    a = recording.acquisition
    metadata = recording.metadata
    # PyNWB attaches local timezone information to naive header times and warns.
    if a.session_start_time is None:
        raise ValueError("Supply session_start_time via recording.update_acquisition()")
    fields = a.model_dump(include=set(SESSION_FIELDS), exclude_none=True)
    if notes := _source_notes(recording):
        fields["notes"] = notes
    fields.setdefault("session_description", "Intracellular current-clamp recording")
    for key in ("keywords", "experimenter", "related_publications"):
        if not fields[key]:
            del fields[key]
    subject = metadata.model_dump(include=set(SUBJECT_FIELDS), exclude_none=True)
    for name, value in (
        ("subject_id", metadata.animal_id), ("description", a.subject_description),
        ("date_of_birth", a.date_of_birth), ("weight", a.weight),
        ("age__reference", a.age_reference if metadata.age else None),
    ):
        if value is not None:
            subject[name] = value
    return NWBFile(
        **fields, identifier=str(_NO_ID), subject=Subject(**subject) if subject else None,
        file_create_date=list(recording.source.nwb_creation_dates) or a.session_start_time,
        was_generated_by=[["SanPy2", version("sanpy2")]],
    )


def _clock(trace: Trace, origin: float, rate: float | None) -> dict:
    """Reject loss of sample ordering when restoring a session clock."""
    times = trace.time_s + origin
    if not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
        raise ValueError("Session timestamps must remain finite and strictly increasing")
    if rate is not None:
        expected = times[0] + np.arange(len(times)) / rate
        # Allow floating point roundoff only, never resample an irregular trace.
        if np.allclose(times, expected, rtol=0, atol=4 * np.spacing(max(1., np.max(np.abs(times))))):
            return {"starting_time": float(times[0]), "rate": rate}
    return {"timestamps": times}


def _series_name(name: str | None, prefix: str, sweep_id: int, existing) -> str:
    """Keep unique series names, splitting slices of shared source series."""
    candidate = name or f"{prefix}_{sweep_id}"
    if candidate in existing:
        candidate = f"{candidate}_{sweep_id}"
    if candidate in existing:
        raise ValueError(f"Duplicate series name: {candidate}")
    return candidate


def _add_sweep(nwb: NWBFile, electrode: IntracellularElectrode, sweep: Sweep) -> NwbWaveformLink:
    """Write paired series with independent clocks and the runtime sweep ID."""
    a = sweep.acquisition
    origin = a.origin_s
    if origin is None:
        raise ValueError(f"Missing acquisition origin_s for sweep {sweep.sweep_id}")
    if sweep.voltage.time_s[0] != 0:
        raise ValueError("Sweep-relative response time must begin at zero")
    if not 0 <= sweep.sweep_id <= np.iinfo(np.int64).max:
        raise ValueError("NWB requires a nonnegative sweep ID within the table integer range")
    common = dict(electrode=electrode, sweep_number=np.uint64(sweep.sweep_id))
    response_fields = a.model_dump(include=set(RESPONSE_FIELDS), exclude_none=True)
    if a.izero:
        if sweep.current is not None:
            raise ValueError("IZeroClampSeries cannot have a stimulus")
        for key in ("bias_current", "bridge_balance", "capacitance_compensation"):
            if response_fields.pop(key, 0) != 0:
                raise ValueError(f"IZeroClampSeries requires zero {key}")
    response_type = IZeroClampSeries if a.izero else CurrentClampSeries
    response = response_type(
        name=_series_name(a.response_name, "response", sweep.sweep_id, nwb.acquisition), **common,
        data=sweep.voltage.values, conversion=1e-3, unit="volts",
        **_clock(sweep.voltage, origin, a.response_rate_hz), **response_fields,
    )
    stimulus = None
    if sweep.current is not None:
        stimulus = CurrentClampStimulusSeries(
            name=_series_name(a.command_name, "command", sweep.sweep_id, nwb.stimulus), **common,
            data=sweep.current.values, conversion=1e-12, unit="amperes",
            **_clock(sweep.current, origin, a.command_rate_hz),
            **{k: getattr(a, f"command_{k}") for k in COMMAND_FIELDS if getattr(a, f"command_{k}") is not None},
        )
    nwb.add_intracellular_recording(id=sweep.sweep_id, electrode=electrode,
                                    stimulus=stimulus, response=response)
    return NwbWaveformLink(
        response=NwbSeriesLink(name=response.name, sample_count=len(response.data)),
        command=NwbSeriesLink(name=stimulus.name, sample_count=len(stimulus.data))
        if stimulus is not None else None,
    )


def _assign_ids(path: Path, namespace: UUID) -> None:
    """Replace the file identifier and PyNWB's random object IDs.

    Each object ID depends on the namespace and the object's path in the file.
    """
    def assign(name: str, item: h5py.Group | h5py.Dataset) -> None:
        if "object_id" in item.attrs:
            item.attrs.modify("object_id", str(uuid5(namespace, name)))

    with h5py.File(path, "r+") as file:
        file["identifier"][()] = str(namespace)
        assign("/", file)
        file.visititems(assign)


def _identify_by_content(path: Path) -> str:
    """Give a new file an identifier that changes only with its contents."""
    _assign_ids(path, _NO_ID)
    with path.open("rb") as stream:
        identifier = uuid5(_NO_ID, file_digest(stream, "sha256").hexdigest())
    _assign_ids(path, identifier)
    return str(identifier)


def write_nwb(recording: Recording, path: str | Path) -> None:
    """Save one recording as an NWB file.

    [Neurodata Without Borders](https://www.nwb.org) (NWB) is a standard format
    that other software can open. The file has the voltage, the current, the acquisition
    metadata and some of the experimental metadata. It does not have any AnalysisRun.

    ```python
    write_nwb(recording, "my-recording.nwb")
    ```

    Args:
        recording: Recording to save, with any changes you have made to it.
        path: File to create. Its folder must exist.

    Raises:
        FileExistsError: The file already exists.
        ValueError: The recording has no acquisition time, or the file does not
            meet the NWB standard.

    Note:
        NWB requires the time the recording was acquired. If it is missing, set
        session_start_time with Recording.update_acquisition().

        NWB has no place for some fields of
        [ExperimentalMetadata][sanpy2.recording.ExperimentalMetadata], such as
        condition and treatment. To keep every field, save the recording with
        [NativeStore][sanpy2.native.NativeStore] as well.
    """
    _write_nwb(recording, Path(path))


def _write_nwb(recording: Recording, path: Path) -> tuple[str, dict[int, NwbWaveformLink]]:
    """Return the generated identifier and final series references by sweep ID."""
    if path.exists():
        raise FileExistsError(path)
    nwb = _session(recording)
    a = recording.acquisition
    model = None
    if a.device_model_name and a.device_manufacturer:
        model = nwb.create_device_model(name=a.device_model_name, manufacturer=a.device_manufacturer,
                                        model_number=a.device_model_number, description=a.device_model_description)
    device = nwb.create_device(name=a.device_name or "device", description=a.device_description,
                               serial_number=a.device_serial_number, model=model)
    electrode = nwb.create_icephys_electrode(
        name=a.electrode_name or "electrode", device=device,
        description=a.electrode_description or "Intracellular electrode",
        **{k: getattr(a, f"electrode_{k}") for k in ELECTRODE_FIELDS},
        cell_id=recording.metadata.cell_id,
    )
    links = {s.sweep_id: _add_sweep(nwb, electrode, s) for s in recording.sweeps}
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "recording.nwb"
        with NWBHDF5IO(staged, "w") as io:
            io.write(nwb)
        identifier = _identify_by_content(staged)
        errors = validate(path=staged)
        if errors:
            raise ValueError(f"NWB validation failed: {errors}")
        # Publish atomically without overwriting a file created during validation.
        os.link(staged, path)
    return identifier, links
