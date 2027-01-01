"""Open explicitly paired voltage and stimulus sweeps from local NWB files.

PyNWB loads when the first file is opened, so ABF workflows never import it.
"""

from collections import defaultdict
from dataclasses import replace
from importlib.metadata import version
import logging
from pathlib import Path

import numpy as np

from sanpy2._nwb_metadata import COMMAND_FIELDS, ELECTRODE_FIELDS, RESPONSE_FIELDS, SESSION_FIELDS, SUBJECT_FIELDS
from sanpy2._provenance import git_commit
from sanpy2.recording import (
    AcquisitionMetadata, ExperimentalMetadata, NwbCurrentCalibration, NwbSweepSource,
    Recording, SourceProvenance, Sweep, SweepAcquisition, Trace,
)


logger = logging.getLogger(__name__)

# This bound scopes the metadata-repair heuristic to whole-cell commands.
_MAX_COMMAND_PA = 20_000
_PA_PER_AMPERE = 1e12


class NwbLoader:
    """Read single-cell current clamp from PyNWB with explicit series pairing.

    Prefer the intracellular recordings table, which can point to slices of
    shared series. Older files can pair series using their sweep numbers.
    """

    def open(self, path: Path) -> Recording:
        """Open a local NWB file and read current-clamp sweeps.

        Args:
            path: Local NWB filepath.

        Returns:
            Normalized recording with the original NWB path.

        Raises:
            ValueError: If pairing or cell selection is ambiguous.
        """
        recordings = self.open_recordings(path)
        if len(recordings) != 1:
            raise ValueError("NWB contains multiple electrodes; use open_recordings()")
        return recordings[0]

    def open_recordings(self, path: Path) -> tuple[Recording, ...]:
        """Open one analyzed recording group per current-clamp electrode."""
        from pynwb import NWBHDF5IO

        path = Path(path).resolve(strict=True)
        with NWBHDF5IO(str(path), mode="r") as io:
            nwb = io.read()
            groups = self._read_sweeps(nwb, path)
            # Materialize metadata while the HDF5 handle is open.
            return tuple(self._recording(nwb, path, sweeps) for sweeps in groups.values())

    @staticmethod
    def _recording(nwb, path: Path, sweeps: list[Sweep]) -> Recording:
        """Project one electrode and shared session metadata into runtime values."""
        electrode = nwb.objects[sweeps[0].nwb_source.electrode_id]
        subject = nwb.subject
        metadata = ExperimentalMetadata(
            animal_id=getattr(subject, "subject_id", None),
            **{key: getattr(subject, key, None) for key in SUBJECT_FIELDS},
        )
        session = {key: getattr(nwb, key) for key in SESSION_FIELDS if getattr(nwb, key) is not None}
        for key in ("keywords", "related_publications", "experimenter"):
            if key in session:
                value = session[key]
                session[key] = (value,) if isinstance(value, str) else tuple(value)
        device = electrode.device
        model = device.model
        acquisition = AcquisitionMetadata(
            **session, electrode_name=electrode.name, electrode_description=electrode.description,
            **{f"electrode_{k}": getattr(electrode, k) for k in ELECTRODE_FIELDS},
            device_name=device.name, device_description=device.description,
            device_serial_number=device.serial_number,
            device_manufacturer=model.manufacturer if model else device.manufacturer,
            device_model_name=model.name if model else device.model_name,
            device_model_number=model.model_number if model else device.model_number,
            device_model_description=model.description if model else None,
            weight=getattr(subject, "weight", None),
            subject_description=getattr(subject, "description", None),
            date_of_birth=getattr(subject, "date_of_birth", None),
            age_reference=getattr(subject, "age__reference", None),
        )
        source = SourceProvenance(locator=str(path), format="nwb", loader_version=version("pynwb"),
                                  acquired_at=nwb.session_start_time, nwb_creation_dates=tuple(nwb.file_create_date),
                                  sanpy2_git_commit=git_commit())
        return Recording(source, tuple(sweeps), metadata, acquisition=acquisition)

    def _read_sweeps(self, nwb, path: Path) -> dict[str, list[Sweep]]:
        from pynwb.icephys import CurrentClampSeries, CurrentClampStimulusSeries, IZeroClampSeries

        table = nwb.intracellular_recordings
        pairs = []
        has_table = table is not None and len(table) > 0
        if has_table:
            responses = table.category_tables["responses"]["response"]
            stimuli = table.category_tables["stimuli"]["stimulus"]
            for index in range(len(table)):
                response = responses[index]
                if not isinstance(response.timeseries, CurrentClampSeries):
                    continue
                stimulus = stimuli[index]
                pairs.append((int(table.id[index]), response, stimulus))
        else:
            responses = [item for item in nwb.acquisition.values() if isinstance(item, CurrentClampSeries)]
            stimuli = [item for item in nwb.stimulus.values() if isinstance(item, CurrentClampStimulusSeries)]
            by_sweep = {}
            for stimulus in stimuli:
                if stimulus.sweep_number is None:
                    continue
                key = (stimulus.electrode.object_id, stimulus.sweep_number)
                if key in by_sweep:
                    raise ValueError(f"Multiple NWB commands for sweep {stimulus.sweep_number}")
                by_sweep[key] = stimulus
            if any(series.sweep_number is None for series in responses) and (len(responses) > 1 or stimuli):
                raise ValueError("NWB response lacks an explicit sweep association")
            for series in responses:
                sweep_id = int(series.sweep_number) if series.sweep_number is not None else 0
                command = None if isinstance(series, IZeroClampSeries) else by_sweep.get(
                    (series.electrode.object_id, series.sweep_number))
                pairs.append((sweep_id, series, command))
        sweeps = defaultdict(list)
        for sweep_id, response, stimulus in pairs:
            response_series = getattr(response, "timeseries", response)
            electrode_id = response_series.electrode.object_id
            absolute_time, values = self._arrays(response, "volts", 1e3)
            origin = absolute_time[0]
            # Preserve the declared source span below, but omit trailing NaN padding
            # from the response presented to viewers and analysis.
            missing = np.flatnonzero(~np.isfinite(values))
            stop = len(values)
            if missing.size and missing[0] >= 2 and np.isnan(values[missing[0]:]).all():
                stop = int(missing[0])
            voltage = self._trace(
                absolute_time[:stop] - origin, values[:stop], response_series.name, sweep_id,
            )
            if stop < len(values):
                logger.warning(
                    "%s: sweep %s, series %r: trimmed %d trailing NaN voltage samples; "
                    "kept %d of %d response samples",
                    path.name, sweep_id, response_series.name, len(values) - stop, stop, len(values),
                )
            current = calibration = None
            series = getattr(stimulus, "timeseries", stimulus)
            if isinstance(series, CurrentClampStimulusSeries):
                time, values = self._arrays(stimulus, "amperes", _PA_PER_AMPERE)
                current = self._trace(time - origin, values, series.name, sweep_id)
                calibration = NwbCurrentCalibration(
                    series_name=series.name, declared_unit=series.unit,
                    declared_conversion=series.conversion, declared_offset=series.offset,
                    scale_to_pa=series.conversion * _PA_PER_AMPERE,
                    offset_pa=series.offset * _PA_PER_AMPERE,
                )
            source = NwbSweepSource(
                file_identifier=nwb.identifier, electrode_id=electrode_id,
                response_name=response_series.name, response_object_id=response_series.object_id,
                response_start_sample=int(getattr(response, "idx_start", 0)),
                response_sample_count=len(absolute_time), session_origin_s=float(origin),
                intracellular_row_id=sweep_id if has_table else None, current_calibration=calibration,
            )
            settings = {key: getattr(response_series, key) for key in RESPONSE_FIELDS}
            if current is not None:
                settings.update({f"command_{key}": getattr(series, key) for key in COMMAND_FIELDS})
            # Some files encode unavailable amplifier settings as NaN.
            acquisition = SweepAcquisition(
                origin_s=float(origin), response_name=response_series.name,
                izero=isinstance(response_series, IZeroClampSeries),
                response_rate_hz=response_series.rate,
                command_name=series.name if current is not None else None,
                command_rate_hz=series.rate if current is not None else None,
                **{k: v for k, v in settings.items()
                   if isinstance(v, str) or (v is not None and np.isfinite(v))},
            )
            sweeps[electrode_id].append(Sweep(sweep_id, voltage, current, nwb_source=source,
                                               acquisition=acquisition))
        if not sweeps:
            raise ValueError("NWB contains no current-clamp sweeps")
        return {electrode: self._repair_default_current_scale(group)
                for electrode, group in sweeps.items()}

    @staticmethod
    def _repair_default_current_scale(group: list[Sweep]) -> list[Sweep]:
        """Repair default-metadata commands when only pA fits the magnitude bound."""
        suspect = {}
        default_zero = set()
        for sweep in group:
            calibration = sweep.nwb_source.current_calibration
            if calibration is None or calibration.declared_conversion != 1 or calibration.declared_offset != 0:
                continue
            magnitude = float(np.max(np.abs(sweep.current.values)))
            if magnitude > _MAX_COMMAND_PA:
                suspect[sweep.sweep_id] = magnitude / _PA_PER_AMPERE
            elif magnitude == 0:
                default_zero.add(sweep.sweep_id)
        if not suspect:
            return group
        maximum = max(suspect.values())
        if not _MAX_COMMAND_PA / 1000 < maximum <= _MAX_COMMAND_PA:
            raise ValueError(
                f"NWB electrode {group[0].nwb_source.electrode_id}: "
                f"cannot infer stimulus units from default conversion and raw peak {maximum:g}. "
                "Verify the stimulus conversion and offset in the source NWB file."
            )
        repaired = []
        for sweep in group:
            if sweep.sweep_id in suspect or sweep.sweep_id in default_zero:
                source = sweep.nwb_source
                current = Trace(sweep.current.time_s, sweep.current.values / _PA_PER_AMPERE)
                calibration = source.current_calibration.model_copy(
                    update={"scale_to_pa": 1.0, "inferred_raw_pa": True}
                )
                sweep = replace(sweep, current=current, nwb_source=source.model_copy(
                    update={"current_calibration": calibration}
                ))
            repaired.append(sweep)
        return repaired

    @staticmethod
    def _trace(time, values, series_name: str, sweep_id: int) -> Trace:
        try:
            return Trace(time, values)
        except ValueError as exc:
            missing = np.flatnonzero(~np.isfinite(values))
            detail = (f"; {missing.size}/{values.size} non-finite values"
                      f" (first slice index {missing[0]})" if missing.size else "")
            raise ValueError(f"NWB sweep {sweep_id}, series {series_name!r}: {exc}{detail}") from exc

    @staticmethod
    def _arrays(reference, unit: str, scale: float):
        series = getattr(reference, "timeseries", reference)
        if series.unit.lower() != unit:
            raise ValueError(f"Expected NWB unit {unit}, got {series.unit!r}")
        start = getattr(reference, "idx_start", 0)
        count = getattr(reference, "count", len(series.data))
        values = np.asarray(series.data[start:start + count], dtype=float)
        if not len(values):
            raise ValueError("NWB series slice is empty")
        if series.timestamps is not None:
            time = np.asarray(series.timestamps[start:start + count], dtype=float)
        else:
            time = float(series.starting_time) + np.arange(start, start + count) / float(series.rate)
        return time, (values * series.conversion + series.offset) * scale
