"""Shared synthetic inputs for recording and native analysis tests."""

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from pynwb import NWBFile, NWBHDF5IO
from pynwb.icephys import CurrentClampSeries, CurrentClampStimulusSeries

from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace


def _write_nwb(path: Path, levels=(50, 50), conversion=1e-12, *, multi=False, pulse=False, missing_at=None) -> None:
    """Write a two-sweep NWB file with configurable current and voltage padding."""
    nwb = NWBFile("test", "sample", datetime.now(UTC))
    device = nwb.create_device(name="device")
    electrode = nwb.create_icephys_electrode(name="cell", description="test", device=device)
    for index, size in enumerate((100, 200)):
        if multi and index:
            electrode = nwb.create_icephys_electrode(name="cell2", description="test", device=device)
        voltage = np.full(size, -70.)
        if missing_at is not None and index == 0:
            voltage[missing_at] = np.nan
        response = CurrentClampSeries(
            name=f"response{index}", data=voltage, electrode=electrode,
            starting_time=1., rate=10_000., conversion=.001, offset=.001,
        )
        current = np.full(size, levels[index])
        if pulse:
            current[:20] = current[60:] = 0
        command = CurrentClampStimulusSeries(
            name=f"stimulus{index}", data=current, electrode=electrode,
            starting_time=1., rate=10_000., conversion=conversion,
        )
        nwb.add_acquisition(response)
        nwb.add_stimulus(command)
        nwb.add_intracellular_recording(electrode=electrode, stimulus=command, response=response)
    with NWBHDF5IO(str(path), "w") as io:
        io.write(nwb)


@pytest.fixture
def write_test_nwb():
    """Provide a synthetic NWB writer for loader and command-line tests."""
    return _write_nwb


def _recording(*pulse_lists: list[tuple[int, int, float]]) -> Recording:
    """Build one sweep per list of current pulses with a linear voltage response."""
    time = np.arange(1000) / 10_000
    sweeps = []
    for index, pulses in enumerate(pulse_lists):
        command = np.zeros_like(time)
        for start, stop, amplitude in pulses:
            command[start:stop] = amplitude
        sweeps.append(Sweep(index, Trace(time, -70 + command * .1), Trace(time, command)))
    return Recording(SourceProvenance(locator="/test.nwb", format="nwb", loader_version="test"), tuple(sweeps))


@pytest.fixture
def pulse_recording():
    """Provide identical current pulses for role inference and passive analysis tests."""
    return _recording
