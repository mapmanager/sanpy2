"""Build aligned DC epoch families from imported tables or calibrated commands."""

from dataclasses import replace
from math import isclose

import numpy as np

from sanpy2.epochs import Epoch, EpochRole, EpochTable, WaveformType
from sanpy2.recording import Recording, Sweep

_TIME_TOL_S = 1e-9
_SEAL_TOL_PA = 1e-3


def _same_time(a: float, b: float) -> bool:
    return isclose(a, b, rel_tol=0, abs_tol=_TIME_TOL_S)


def _command_epochs(sweep: Sweep, tolerance: float, minimum_duration: float) -> tuple[Epoch, ...]:
    epochs = sweep.epochs.epochs
    if any(not epoch.generated for epoch in epochs):
        return epochs
    command = sweep.current
    if command is None or not _same_time(command.time_s[0], sweep.voltage.time_s[0]):
        return epochs
    if not _same_time(command.stop_s, sweep.voltage.stop_s):
        return epochs
    edges = np.flatnonzero(np.abs(np.diff(command.values)) > tolerance) + 1
    bounds = [0, *edges, len(command.values)]
    intervals = []
    for index, (first, last) in enumerate(zip(bounds, bounds[1:])):
        start = float(command.time_s[first])
        stop = float(command.time_s[last]) if last < len(command.values) else sweep.voltage.stop_s
        values = command.values[first:last]
        if stop - start < minimum_duration or np.ptp(values) > tolerance:
            return epochs
        intervals.append(Epoch(
            epoch_id=index, start_s=start, stop_s=stop,
            waveform_type=WaveformType.CONSTANT if index == 0 else WaveformType.STEP,
            command_level_pa=float(np.median(values)),
        ))
    return tuple(intervals)


def _matching_epoch(
    epochs: tuple[Epoch, ...], start: float, stop: float, holding: float, tolerance: float,
) -> Epoch | None:
    for epoch in epochs:
        if epoch.command_level_pa is None or epoch.waveform_type not in (
            WaveformType.STEP, WaveformType.CONSTANT,
        ):
            continue
        if _same_time(epoch.start_s, start) and _same_time(epoch.stop_s, stop):
            return epoch
        if (epoch.start_s <= start and epoch.stop_s >= stop
                and abs(epoch.command_level_pa - holding) <= tolerance
                and epoch.role in (EpochRole.UNKNOWN, EpochRole.BASELINE)):
            return epoch
    return None


def _apply_window(epochs: tuple[Epoch, ...], start: float, stop: float,
                  epoch: Epoch, role: EpochRole) -> tuple[Epoch, ...]:
    if _same_time(epoch.start_s, start) and _same_time(epoch.stop_s, stop):
        return tuple(e.model_copy(update={"role": role, "waveform_type": WaveformType.STEP})
                     if e == epoch else e for e in epochs)
    next_id = max(e.epoch_id for e in epochs) + 1
    pieces = []
    for first, last, purpose in ((epoch.start_s, start, epoch.role), (start, stop, role),
                                  (stop, epoch.stop_s, epoch.role)):
        if first < last:
            pieces.append(epoch.model_copy(update={
                "epoch_id": next_id,
                "start_s": first,
                "stop_s": last,
                "waveform_type": WaveformType.STEP if purpose is role else epoch.waveform_type,
                "role": purpose,
            }))
            next_id += 1
    return tuple(part for e in epochs for part in (pieces if e == epoch else [e]))


def infer_epoch_roles(
    recording: Recording, *, edge_tolerance_pa: float = 0.1, min_plateau_s: float = 0.001,
) -> Recording:
    """Label shared DC pulse families using imported epochs or calibrated pA commands.

    A fixed negative pulse is a seal test even when it is the only family.
    A unique variable family is stimulus, including an aligned flat sweep.
    Unresolved or non-DC intervals retain their existing roles.
    """
    if not np.isfinite(edge_tolerance_pa) or edge_tolerance_pa <= 0:
        raise ValueError("edge_tolerance_pa must be finite and positive")
    if not np.isfinite(min_plateau_s) or min_plateau_s <= 0:
        raise ValueError("min_plateau_s must be finite and positive")

    eligible = tuple(s for s in recording.sweeps if s.loader_issue is None)
    if not eligible:
        return recording
    classified = _classify(eligible, edge_tolerance_pa, min_plateau_s)
    by_id = {s.sweep_id: s for s in classified}
    return replace(recording, sweeps=tuple(by_id.get(s.sweep_id, s) for s in recording.sweeps))


def _classify(sweeps: tuple[Sweep, ...], edge_tolerance_pa: float, min_plateau_s: float) -> tuple[Sweep, ...]:
    """Assign common pulse families across only the eligible source sweeps."""
    all_epochs = [_command_epochs(sweep, edge_tolerance_pa, min_plateau_s) for sweep in sweeps]
    holdings = [epochs[0].command_level_pa for epochs in all_epochs]
    if any(holding is None for holding in holdings):
        return tuple(
            replace(sweep, epochs=EpochTable(epochs=epochs))
            for sweep, epochs in zip(sweeps, all_epochs, strict=True)
        )

    windows = sorted({(epoch.start_s, epoch.stop_s)
                      for epochs, holding in zip(all_epochs, holdings, strict=True)
                      for epoch in epochs
                      if epoch.waveform_type is WaveformType.STEP
                      and epoch.role is EpochRole.UNKNOWN
                      and epoch.stop_s - epoch.start_s >= min_plateau_s
                      and epoch.command_level_pa is not None
                      and abs(epoch.command_level_pa - holding) > edge_tolerance_pa})
    families = []
    for start, stop in windows:
        matches = [_matching_epoch(epochs, start, stop, holding, edge_tolerance_pa)
                   for epochs, holding in zip(all_epochs, holdings, strict=True)]
        if any(e is None or e.role not in (EpochRole.UNKNOWN, EpochRole.BASELINE) for e in matches):
            continue
        levels = [e.command_level_pa - holding for e, holding in zip(matches, holdings, strict=True)]
        spread = max(levels) - min(levels)
        if len(levels) >= 2 and max(levels) < -edge_tolerance_pa and spread <= _SEAL_TOL_PA:
            families.append((start, stop, EpochRole.SEAL_TEST))
        elif spread > edge_tolerance_pa:
            families.append((start, stop, EpochRole.STIM))
    variable_count = sum(role is EpochRole.STIM for _, _, role in families)

    updated = []
    for sweep, epochs, holding in zip(sweeps, all_epochs, holdings, strict=True):
        epochs = tuple(e.model_copy(update={"role": EpochRole.BASELINE})
                       if e.role is EpochRole.UNKNOWN and e.command_level_pa is not None
                       and abs(e.command_level_pa - holding) <= edge_tolerance_pa
                       and e.waveform_type in (WaveformType.STEP, WaveformType.CONSTANT)
                       else e for e in epochs)
        for start, stop, role in families:
            if role is EpochRole.STIM and variable_count != 1:
                continue
            match = _matching_epoch(epochs, start, stop, holding, edge_tolerance_pa)
            if match is not None and match.role in (EpochRole.UNKNOWN, EpochRole.BASELINE):
                epochs = _apply_window(epochs, start, stop, match, role)
        updated.append(replace(sweep, epochs=EpochTable(epochs=epochs)))
    return tuple(updated)
