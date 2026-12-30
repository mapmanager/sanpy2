"""Export one normalized current-clamp recording to a new standalone NWB file.

All input comes from memory. The writer never opens the original acquisition,
copies unrelated NWB objects, or imports analysis and extension packages.
"""

import os
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np
from pynwb import NWBFile, NWBHDF5IO, validate
from pynwb.file import Subject
from pynwb.icephys import IZeroClampSeries, CurrentClampSeries, CurrentClampStimulusSeries, IntracellularElectrode

from sanpy2._nwb_metadata import COMMAND_FIELDS, ELECTRODE_FIELDS, RESPONSE_FIELDS, SESSION_FIELDS, SUBJECT_FIELDS
from sanpy2._provenance import git_commit
from sanpy2.discovery import NwbSeriesLink, NwbWaveformLink
from sanpy2.recording import Recording, Sweep, Trace


CURRENT_CORRECTION = (
    "SanPy2 inferred raw stimulus values in pA despite source units of amperes "
    "with conversion 1 and zero offset. Export uses conversion 1e-12 A per stored unit."
)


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
        if commit := git_commit():
            lines.append(f"SanPy2 Git HEAD: {commit}")
    if corrected := corrected_sweeps(recording):
        lines.append(f"{CURRENT_CORRECTION} Sweep IDs: {corrected}")
    return "\n".join(filter(None, lines))


def _session(recording: Recording) -> NWBFile:
    """Map standard session and subject fields, assigning a new file identifier."""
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
        ("subject_id", metadata.animal_id), ("species", a.species), ("description", a.subject_description),
        ("date_of_birth", a.date_of_birth), ("weight", a.weight),
        ("age__reference", a.age_reference if metadata.age else None),
    ):
        if value is not None:
            subject[name] = value
    return NWBFile(
        **fields, identifier=str(uuid4()), subject=Subject(**subject) if subject else None,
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


def write_nwb(recording: Recording, path: str | Path) -> None:
    """Validate and publish one current-clamp recording without analysis.

    Args:
        recording: Normalized runtime samples, acquisition clocks and annotations.
        path: New NWB file in an existing directory.

    Raises:
        FileExistsError: The destination already exists.
        ValueError: Timing is missing or invalid, or NWB validation fails.
        OSError: The file cannot be written or published.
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
        errors = validate(path=staged)
        if errors:
            raise ValueError(f"NWB validation failed: {errors}")
        # Publish atomically without overwriting a file created during validation.
        os.link(staged, path)
    return nwb.identifier, links
