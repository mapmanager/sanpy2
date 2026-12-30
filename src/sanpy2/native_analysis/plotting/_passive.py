"""Resolve passive measurement metadata into common plotting coordinates."""

from collections.abc import Iterator

import numpy as np

from sanpy2.native_analysis.plotting.data import Series
from sanpy2.native_analysis.filtering import filter_voltage
from sanpy2.native_analysis.passive import PassiveResult, exponential
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.native_analysis.windows import window_slice
from sanpy2.native_analysis.settings import PassiveRole, passive_slot
from sanpy2.epochs import Epoch
from sanpy2.recording import Recording, Sweep


_COLORS = {"baseline_mv": "#008565", "steady_mv": "#008565", "sag_min_mv": "#aa2666",
           "tau_s": "#dc5704", "sag_mv": "#aa2666", "delta_voltage_mv": "#7551a8"}


def display_epoch(sweep: Sweep, run: AnalysisRun, role: PassiveRole) -> Epoch | None:
    """Locate the applied pulse, even if the selected response was ineligible.

    Args:
        sweep: Recording sweep carrying the assigned roles.
        run: Snapshot whose selection and measurements are being inspected.
        role: Pulse family to display.

    Returns:
        One matching pulse, or None for an absent or ambiguous selection.
    """
    slot = passive_slot(role)
    result = getattr(run.get_sweep(sweep.sweep_id), slot)
    if result is not None:
        return next((p for p in sweep.epochs.by_role(role) if p.epoch_id == result.epoch_id), None)
    settings = getattr(run.settings, slot)
    pulses = sweep.epochs.by_role(role, start_s=settings.pulse_start_s if settings else None)
    return pulses[0] if len(pulses) == 1 else None


def passive_series(recording: Recording, run: AnalysisRun, sweep_id: int,
                   role: PassiveRole, *, residuals: bool = False) -> Iterator[Series]:
    """Build the same bounded waveform, command and fit for both renderers.

    Args:
        recording: Source waveforms with independent voltage and current clocks.
        run: Snapshot owning the measurements and filter settings.
        sweep_id: Source sweep identifier.
        role: Passive family to display.
        residuals: Include analysis voltage minus fitted voltage over the fit interval.

    Yields:
        Raw and optional filtered traces followed by available overlays.

    Raises:
        ValueError: Mismatched source or missing or ambiguous pulse.
        KeyError: Unknown sweep.
    """
    run.check_recording(recording)
    slot = passive_slot(role)
    result = getattr(run.get_sweep(sweep_id), slot)
    sweep = next(s for s in recording.sweeps if s.sweep_id == sweep_id)
    epoch = display_epoch(sweep, run, role)
    if epoch is None:
        raise ValueError(f"No unique {role} epoch for sweep {sweep_id}")
    settings = getattr(run.settings, slot)
    start = epoch.start_s - .05
    if result is not None and result.baseline_start_s is not None:
        start = min(start, result.baseline_start_s)
    stop = epoch.stop_s + .05
    trace = sweep.voltage
    region = slice(*trace.time_s.searchsorted([start, stop]))
    t = trace.time_s[region]
    filtered = (result is not None and settings.filter_method != "none"
                and not any(i.code == "filter_failed" for i in result.issues))
    voltage = trace.values[region]
    yield Series("Raw", t, voltage, "#9da5ab" if filtered else "#2864aa")
    if filtered:
        voltage = filter_voltage(trace, settings)[region]
        yield Series(settings.filter_method, t, voltage, "#2864aa")
    if sweep.current is not None:
        current = sweep.current
        selection = slice(*current.time_s.searchsorted([start, stop]))
        yield Series("Command", current.time_s[selection], current.values[selection], "#354656", row=2)
    if result is None:
        return
    for key, field in PassiveResult.model_fields.items():
        for plot in field.json_schema_extra.get("plots", ()):
            if getattr(result, key) is None:
                continue
            label = field.json_schema_extra["gui_axis_label"]
            color = _COLORS[key]
            if plot["geometry"] == "exponential":
                left, right, origin, asymptote, amplitude, tau = (
                    getattr(result, plot[k]) for k in ("start", "stop", "origin", "asymptote", "amplitude", "tau"))
                fit = window_slice(t, left, right)
                x = t[fit]
                predicted = exponential(x - origin, asymptote, amplitude, tau)
                yield Series(label, x, predicted, color)
                if residuals:
                    yield Series("Residual", x, voltage[fit] - predicted, "#8c3676", row=3)
            else:
                point = plot["geometry"] == "point"
                suffixes = ("",) if point else ("", "2")
                x, y = (np.array([getattr(result, plot[axis + suffix]) for suffix in suffixes])
                        for axis in ("x", "y"))
                yield Series(label, x, y, color, "markers" if point else "lines")
