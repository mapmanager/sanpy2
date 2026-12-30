"""Check voltage preprocessing independently of candidate selection."""

import numpy as np
import pytest

from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.filtering import filter_voltage
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.recording import Trace


def test_median_and_raw_measurements() -> None:
    raw = np.array([-60, -60, -60, 0, 40, 0, -60, -60, -60], dtype=float)
    trace = Trace(np.arange(raw.size) / 10000, raw.copy())
    assert detect_spikes(trace)[0].peak_mv == 40
    assert detect_spikes(trace, DetectionParameters(filter_method="median"))[0].peak_mv == 0
    np.testing.assert_array_equal(trace.values, raw)


def test_butterworth_preserves_alignment_and_reduces_high_frequency_noise() -> None:
    t = np.arange(1000) / 10000
    clean = np.sin(2 * np.pi * 100 * t)
    raw = clean + np.sin(2 * np.pi * 4000 * t)
    trace = Trace(t, raw.copy())
    filtered = filter_voltage(trace, DetectionParameters(filter_method="butterworth", lowpass_hz=1000))
    np.testing.assert_allclose(filtered[50:-50], clean[50:-50], atol=.002)
    np.testing.assert_array_equal(trace.values, raw)


def test_butterworth_limits_only_when_selected() -> None:
    params = DetectionParameters(filter_method="butterworth", lowpass_hz=500)
    trace = Trace(np.arange(20) / 1000, np.zeros(20))
    assert not detect_spikes(trace)
    with pytest.raises(ValueError, match="Nyquist"):
        detect_spikes(trace, params)
    with pytest.raises(ValueError, match="uniform"):
        detect_spikes(Trace(np.array([0, .001, .003]), np.zeros(3)), params)


def test_parameters() -> None:
    with pytest.raises(ValueError, match="odd"):
        DetectionParameters(median_filter_points=2)
    with pytest.raises(ValueError):
        DetectionParameters(dvdt_threshold=0)
    assert DetectionParameters.model_json_schema()["properties"]["dvdt_threshold"]["units"] == "mV/ms"
