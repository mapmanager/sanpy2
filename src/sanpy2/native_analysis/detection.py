"""Find onset and peak pairs, then select and measure accepted events."""

from collections.abc import Iterator

import numpy as np
from numpy.typing import NDArray

from sanpy2.native_analysis.features import _measure, _with_intervals
from sanpy2.native_analysis.filtering import compute_dvdt, filter_voltage
from sanpy2.native_analysis.models import SpikeResult
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.recording import Trace


def _dvdt_candidates(time_s: NDArray[np.float64], mv: NDArray[np.float64],
                     dvdt: NDArray[np.float64], params: DetectionParameters) -> Iterator[tuple[int, int, int]]:
    """Refine the earliest candidate per peak to the main upstroke crossing."""
    above = dvdt >= params.dvdt_threshold
    crossings = np.flatnonzero(~above[:-1] & above[1:]) + 1
    stops = time_s.searchsorted(time_s[crossings] + params.peak_window_ms / 1000, side="right")
    seen = set()
    for onset, stop in zip(crossings, stops):
        peak = onset + np.argmax(mv[onset:stop])
        # A rising window edge is not a confirmed voltage maximum.
        if peak <= onset or peak in seen or peak + 1 == mv.size or mv[peak + 1] > mv[peak]:
            continue
        seen.add(peak)
        # Ignore earlier excursions that fell below threshold before the main rise.
        upstroke = threshold = onset + np.argmax(dvdt[onset:peak])
        while threshold > onset and above[threshold - 1]:
            threshold -= 1
        yield int(threshold), int(peak), int(upstroke)


def detect_spikes(trace: Trace, parameters: DetectionParameters = DetectionParameters(),
                  *, current: Trace | None = None) -> tuple[SpikeResult, ...]:
    """Detect spikes in one voltage trace using sample-aligned dV/dt crossings.

    Args:
        trace: Sweep voltage in mV, with time in seconds.
        parameters: Filter, onset, peak and refractory settings.
        current: Optional command trace for post-peak transition warnings only.

    Returns:
        Chronological events with zero-based IDs. An empty tuple means no
        qualifying events. Voltages refer to the selected analysis waveform.

    Raises:
        ValueError: The selected filter cannot be applied to this trace.
    """
    t = trace.time_s
    mv = filter_voltage(trace, parameters)
    dvdt = compute_dvdt(trace, voltage_mv=mv)
    accepted: list[tuple[int, int, int]] = []
    for onset, peak, upstroke in _dvdt_candidates(t, mv, dvdt, parameters):
        height = mv[peak] - mv[onset]
        if height <= 0 or mv[peak] < parameters.min_peak_mv or height < parameters.min_height_mv:
            continue
        if accepted:
            previous, previous_peak, _ = accepted[-1]
            if t[onset] < t[previous] + parameters.refractory_ms / 1000:
                if height <= mv[previous_peak] - mv[previous]:
                    continue
                accepted.pop()
        accepted.append((onset, peak, upstroke))

    # Wait for refractory selection before assigning the next-onset boundary.
    changes = None
    if current is not None and accepted:
        changes = current.time_s[1:][np.diff(current.values) != 0]
    measured = tuple(
        _measure(t, mv, dvdt, i, onset, peak, upstroke,
                 accepted[i + 1][0] if i + 1 < len(accepted) else len(t), parameters, changes)
        for i, (onset, peak, upstroke) in enumerate(accepted)
    )
    return _with_intervals(measured)
