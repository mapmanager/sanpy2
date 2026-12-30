"""Prepare the voltage used for both event selection and measurements."""

from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import median_filter
from scipy.signal import butter, sosfiltfilt

from pydantic import field_validator

from sanpy2.native_analysis.schema import feature_info as info
from sanpy2.schema import Model
from sanpy2.recording import Trace


class FilterSettings(Model):
    """Configure voltage preprocessing for a complete sweep.

    DetectionParameters and PassiveSettings inherit these controls and
    choose filters independently. Filtering is off by default. Median
    windows count samples. The Butterworth cutoff is checked against the
    sweep sampling rate when filter_voltage() runs.
    """

    filter_method: Literal["none", "median", "butterworth"] = info(
        "Voltage preprocessing for both detection and measurement.", "filter", default="none")
    median_filter_points: int = info(
        "Odd median window length.", "filter", "samples", default=3, gt=0)
    lowpass_hz: float = info(
        "Second-order Butterworth cutoff before forward-backward filtering.", "filter", "Hz",
        default=3000, gt=0)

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
        return median_filter(trace.values, size=parameters.median_filter_points, mode="nearest")

    dt = np.diff(trace.time_s)
    interval = dt.mean()
    if not np.allclose(dt, interval, rtol=1e-6, atol=1e-12):
        raise ValueError("Butterworth filtering requires uniform sampling")
    nyquist = 0.5 / interval
    if parameters.lowpass_hz >= nyquist or np.isclose(parameters.lowpass_hz, nyquist, rtol=1e-12, atol=0):
        raise ValueError(f"Butterworth cutoff must be below Nyquist ({nyquist:g} Hz)")
    sos = butter(2, parameters.lowpass_hz, fs=1 / interval, output="sos")
    return sosfiltfilt(sos, trace.values)
