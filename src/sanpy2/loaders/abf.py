"""Translate sweep-specific pyABF command epochs into SanPy2 intervals."""

from importlib.metadata import version
from math import isfinite
from pathlib import Path

import numpy as np

from pyabf import ABF

from sanpy2._provenance import git_commit
from sanpy2.epochs import Epoch, EpochTable, WaveformType
from sanpy2.recording import AcquisitionMetadata, Recording, SourceProvenance, Sweep, SweepAcquisition, Trace


_WAVEFORM_TYPES = {
    "step": WaveformType.STEP,
    "ramp": WaveformType.RAMP,
    "cos": WaveformType.SIN,
}
_CURRENT_SCALE = {"a": 1e12, "ma": 1e9, "ua": 1e6, "na": 1e3, "pa": 1.0}


def _current_scale(units: str) -> float | None:
    return _CURRENT_SCALE.get(units.strip().lower().replace("µ", "u").replace("μ", "u"))


def read_epoch_table(abf: ABF, sweep_index: int, channel: int = 0) -> EpochTable:
    """Select a sweep and import its command epochs from pyABF.

    Args:
        abf: Open ABF reader, whose selected sweep and channel will change.
        sweep_index: Zero-based sweep index.
        channel: Zero-based acquisition channel used to select the command.

    Returns:
        The epoch table, empty if pyABF exposes no intervals for the sweep.

    Raises:
        ValueError: If reported epochs fall outside the sweep or are malformed.
    """
    abf.setSweep(sweep_index, channel=channel)
    source = abf.sweepEpochs
    if source is None:
        return EpochTable()

    rate = abf.dataRate
    scale = _current_scale(abf.sweepUnitsC)
    sample_count = len(abf.sweepY)
    epochs = []
    rows = zip(source.p1s, source.p2s, source.levels, source.types, strict=True)
    for index, (start, stop, level, shape) in enumerate(rows):
        if not 0 <= start <= stop <= sample_count:
            raise ValueError(f"ABF epoch {index} is outside sweep {sweep_index}: [{start}, {stop})")
        if start == stop:
            continue
        epochs.append(Epoch(
            epoch_id=index, start_s=start / rate, stop_s=stop / rate,
            waveform_type=_WAVEFORM_TYPES.get(shape.lower(), WaveformType.UNKNOWN),
            source_start_sample=start, source_stop_sample=stop,
            source_waveform_type=shape,
            command_level_pa=level * scale if scale is not None and isfinite(level) else None,
        ))
    return EpochTable(epochs=tuple(epochs))


class AbfLoader:
    """Open pyABF current-clamp recordings on a selected acquisition channel."""

    def open(self, path: Path, *, channel: int = 0) -> Recording:
        """Load all sweeps and preserve their source command epochs.

        Args:
            path: ABF file to open.
            channel: Zero-based voltage acquisition channel.

        Returns:
            Normalized current-clamp recording.

        Raises:
            ValueError: If the selected response is not voltage.
        """
        path = Path(path).resolve(strict=True)
        reader = ABF(str(path))
        sweeps = []
        for index in reader.sweepList:
            epochs = read_epoch_table(reader, index, channel)
            voltage_scale = {"mV": 1.0, "V": 1000.0, "uV": 0.001, "µV": 0.001}
            if reader.sweepUnitsY not in voltage_scale:
                raise ValueError(f"ABF channel {channel} reports {reader.sweepUnitsY!r}, expected voltage")
            time = np.asarray(reader.sweepX)
            voltage = Trace(time, reader.sweepY * voltage_scale[reader.sweepUnitsY])
            scale = _current_scale(reader.sweepUnitsC)
            current = None
            if scale is not None:
                command = reader.sweepC
                if np.isfinite(command).all():
                    current = Trace(time, command.astype(float) * scale)
            # pyABF handles variable-length sweep offsets in absoluteTime mode.
            reader.setSweep(index, channel=channel, absoluteTime=True)
            timing = SweepAcquisition(
                origin_s=float(reader.sweepX[0]), response_rate_hz=reader.dataRate,
                command_rate_hz=reader.dataRate if current is not None else None,
            )
            sweeps.append(Sweep(index, voltage, current, epochs, acquisition=timing))
        # Never derive acquisition dates from filenames or filesystem timestamps.
        # pyABF substitutes filesystem ctime for undated ABF1 headers.
        header = getattr(reader, "_headerV1", None)
        dated = getattr(header, "lFileStartDate", None) != 0 and reader.abfDateTime.year > 1
        acquisition = AcquisitionMetadata(
            session_start_time=reader.abfDateTime if dated else None,
            electrode_name=reader.adcNames[channel].strip("\x00 ") or f"channel_{channel}",
            protocol=reader.protocol if reader.protocol not in ("None", "unknown") else None,
        )
        return Recording(
            SourceProvenance(locator=str(path), format="abf", loader_version=version("pyabf"),
                             acquired_at=acquisition.session_start_time, sanpy2_git_commit=git_commit()),
            tuple(sweeps), acquisition=acquisition,
        )
