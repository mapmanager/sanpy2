"""Independent numerical checks for native waveform measurements."""

import numpy as np
import pytest

from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.features import _measure
from sanpy2.native_analysis.models import SpikeResult
from sanpy2.recording import Trace


def test_triangle_and_schema() -> None:
    trace = Trace(np.arange(7) / 1000, np.array([-60, -60, -10, 40, -10, -60, -60]))
    event, = detect_spikes(trace)
    assert (event.upstroke_sample, event.downstroke_sample) == (2, 4)
    assert (event.upstroke_dvdt, event.downstroke_dvdt) == (50, -50)
    assert [issue.code for issue in event.issues] == ["missing_fast_ahp", "missing_dependency"]
    fields = SpikeResult.model_json_schema()["properties"]
    for percent in (10, 20, 50, 80, 90):
        name = f"hw{percent}"
        half = .002 * (1 - percent / 100)
        assert getattr(event, name + "_s") == pytest.approx(2 * half)
        assert getattr(event, name + "_mv") == -60 + percent
        assert getattr(event, name + "_rising_s") == pytest.approx(.003 - half)
        assert getattr(event, name + "_falling_s") == pytest.approx(.003 + half)
        segment, = fields[name + "_s"]["plots"]
        assert segment["geometry"] == "segment"
        assert segment["x2"] == name + "_falling_s"


def test_partial_width_survives_truncation() -> None:
    trace = Trace(np.arange(5) / 1000, np.array([-60, -60, -10, 40, 0]))
    event, = detect_spikes(trace)
    assert event.hw50_rising_s == .002
    assert event.hw50_mv == -10
    assert event.hw50_s is event.hw50_falling_s is None
    assert event.hw90_s is not None
    widths = [issue for issue in event.issues if issue.feature.startswith("hw")]
    assert [issue.feature for issue in widths] == ["hw10_s", "hw20_s", "hw50_s"]
    assert all(issue.code == "missing_falling_crossing" for issue in widths)
    assert SpikeResult.model_validate_json(event.model_dump_json()) == event


def test_next_onset_excluded_and_missing_downstroke() -> None:
    mv = np.array([-60., -60., 0., 20., 20., -60., -90.])
    t = np.arange(len(mv)) / 1000
    event = _measure(t, mv, np.gradient(mv), 0, 1, 3, 2, 4)
    assert event.downstroke_dvdt is None
    assert event.issues[0].code == "missing_downstroke"
    assert all("next threshold" in issue.description for issue in event.issues if issue.code != "missing_dependency")
    assert event.hw90_s is None


def test_nearest_crossings_and_downstroke_limit() -> None:
    mv = np.array([-60., -5., -30., 40., -30., 0., -60., -60., -300.])
    t = np.arange(len(mv)) / 1000
    event = _measure(t, mv, np.gradient(mv), 0, 0, 3, 2, len(t))
    assert .002 < event.hw50_rising_s < .003 < event.hw50_falling_s < .004
    assert event.downstroke_sample <= 6
