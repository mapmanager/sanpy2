"""Prepare the voltage used for both event selection and measurements.

SciPy loads on first use so browsing recordings starts quickly.
"""

from typing import Literal

import numpy as np
from numpy.typing import NDArray

from pydantic import field_validator

from sanpy2.native_analysis.schema import feature_info as info
from sanpy2.schema import Model
from sanpy2.recording import Trace


class FilterSettings(Model):
    """Choose whether to smooth the voltage before measuring it.

    Filtering is off by default, so measurements use the recorded voltage.
    Turn it on when noise creates false spikes or unstable measurements. A
    filter also changes the shape of fast events, so compare the filtered and
    raw voltage before relying on spike widths or dV/dt.

    Only the settings of the selected filter are used. The median filter
    counts samples. The Butterworth cutoff must be below half the sampling
    rate. The saved recording is never changed.

    These settings are part of both DetectionParameters and PassiveSettings.
    Spike detection, seal tests and stimulus responses are each filtered
    independently. Baseline checks always use the raw voltage.
    """

    filter_method: Literal["none", "median", "butterworth"] = info(
        "Filter applied to the voltage: none, median or butterworth.", "filter", default="none")
    median_filter_points: int = info(
        "Odd median window length.", "filter", "samples", default=3, gt=0, title="Median filter window")
    lowpass_hz: float = info(
        "Second-order Butterworth cutoff before forward-backward filtering.", "filter", "Hz",
        default=3000, gt=0, title="Low-pass cutoff")

    @field_validator("median_filter_points")
    @classmethod
    def _odd_window(cls, value: int) -> int:
        """Require a centered median window."""
        if value % 2 == 0:
            raise ValueError("Median window must be odd")
        return value


def filter_voltage(trace: Trace, parameters: FilterSettings) -> NDArray[np.float64]:
    """Apply at most one filter without modifying the source.

    Args:
        trace: Voltage in mV with timestamps in seconds.
        parameters: Native filter settings.

    Returns:
        Sample-aligned voltage in mV. With no filter this shares the input array.

    Raises:
        ValueError: Butterworth timing, cutoff or padding requirements fail.
    """
    if parameters.filter_method == "none":
        return trace.values
    if parameters.filter_method == "median":
        from scipy.ndimage import median_filter

        return median_filter(trace.values, size=parameters.median_filter_points, mode="nearest")

    dt = np.diff(trace.time_s)
    interval = dt.mean()
    if not np.allclose(dt, interval, rtol=1e-6, atol=1e-12):
        raise ValueError("Butterworth filtering requires uniform sampling")
    nyquist = 0.5 / interval
    if parameters.lowpass_hz >= nyquist or np.isclose(parameters.lowpass_hz, nyquist, rtol=1e-12, atol=0):
        raise ValueError("lowpass_hz must be below the Nyquist frequency, half the sampling rate")
    from scipy.signal import butter, sosfiltfilt

    sos = butter(2, parameters.lowpass_hz, fs=1 / interval, output="sos")
    return sosfiltfilt(sos, trace.values)


def compute_dvdt(trace: Trace, *, voltage_mv: NDArray[np.float64] | None = None) -> NDArray[np.float64]:
    """Differentiate raw or already filtered voltage on the original time axis.

    Args:
        trace: Voltage trace with timestamps in seconds.
        voltage_mv: Optional sample-aligned output of filter_voltage(). Omit
            for the raw derivative. Reusing filtered samples avoids a second pass.

    Returns:
        dV/dt in mV/ms with first-order endpoints, including on irregular grids.

    Raises:
        ValueError: Supplied voltage does not match the trace shape.
    """
    mv = trace.values if voltage_mv is None else voltage_mv
    if mv.shape != trace.time_s.shape:
        raise ValueError("Voltage must match the trace time axis")
    return np.gradient(mv, trace.time_s) / 1000
