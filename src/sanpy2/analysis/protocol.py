"""Assign and validate experimental epoch roles without relying on epoch indices."""

from dataclasses import replace
from math import isclose

from sanpy2.epochs import Epoch, EpochRole, EpochTable, WaveformType
from sanpy2.recording import Recording


def assign_epoch_role(
    recording: Recording, role: EpochRole, *, start_s: float, stop_s: float,
) -> Recording:
    """Label an existing interval across the sweeps of a known protocol.

    Args:
        recording: Recording with acquisition epoch boundaries.
        role: Experimental role confirmed by the protocol or user.
        start_s: Sweep-relative interval start in seconds.
        stop_s: Sweep-relative interval stop in seconds.

    Returns:
        Recording with the same samples and updated epoch roles.

    Raises:
        ValueError: If a sweep lacks a unique matching interval or a seal
            assignment does not form a fixed hyperpolarizing pulse family.
    """
    updated = []
    for sweep in recording.sweeps:
        matches = [epoch for epoch in sweep.epochs.epochs
                   if isclose(epoch.start_s, start_s, rel_tol=0, abs_tol=1e-9)
                   and isclose(epoch.stop_s, stop_s, rel_tol=0, abs_tol=1e-9)]
        if len(matches) != 1:
            raise ValueError(f"Sweep {sweep.sweep_id} lacks a unique epoch at ({start_s}, {stop_s})")
        match, = matches
        epochs = tuple(epoch.model_copy(update={"role": EpochRole(role)}) if epoch is match else epoch
                       for epoch in sweep.epochs.epochs)
        updated.append(replace(sweep, epochs=EpochTable(epochs=epochs)))
    result = replace(recording, sweeps=tuple(updated))
    if role == EpochRole.SEAL_TEST:
        seal_test_families(result)
    return result


def seal_test_families(recording: Recording) -> tuple[dict[int, tuple[Epoch, Epoch]], ...]:
    """Validate every labeled seal family independently across the recording."""
    families = []
    eligible = [s for s in recording.sweeps if s.loader_issue is None]
    if not eligible:
        return ()
    reference = [epoch for epoch in eligible[0].epochs.epochs if epoch.role is EpochRole.SEAL_TEST]
    by_sweep = {sweep.sweep_id: [epoch for epoch in sweep.epochs.epochs
                                if epoch.role is EpochRole.SEAL_TEST] for sweep in eligible}
    if any(len(pulses) != len(reference) for pulses in by_sweep.values()):
        raise ValueError("Each seal_test family needs one pulse per sweep")
    for index in range(len(reference)):
        pairs = {}
        signature = None
        for sweep in eligible:
            pulse = by_sweep[sweep.sweep_id][index]
            baselines = [epoch for epoch in sweep.epochs.epochs
                         if epoch.role is EpochRole.BASELINE and epoch.stop_s <= pulse.start_s
                         and epoch.command_level_pa is not None]
            if not baselines or pulse.waveform_type is not WaveformType.STEP:
                raise ValueError(f"Sweep {sweep.sweep_id}: seal_test needs a preceding baseline and square pulse")
            baseline = baselines[-1]
            if pulse.command_level_pa is None or pulse.command_level_pa >= baseline.command_level_pa:
                raise ValueError(f"Sweep {sweep.sweep_id}: seal_test needs a known negative current increment")
            row = (pulse.start_s, pulse.stop_s, pulse.command_level_pa - baseline.command_level_pa)
            if signature is not None and any(
                not isclose(value, expected, rel_tol=0, abs_tol=tol)
                for value, expected, tol in zip(row, signature, (1e-9, 1e-9, 1e-3), strict=True)
            ):
                raise ValueError("seal_test timing and current increment must be fixed across sweeps")
            signature = row
            pairs[sweep.sweep_id] = (baseline, pulse)
        families.append(pairs)
    return tuple(families)
