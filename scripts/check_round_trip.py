"""Analyze a current-clamp recording and verify its saved outputs reopen."""

import argparse
from pathlib import Path

import numpy as np

from sanpy2.native_analysis.analyzer import analyze_spikes
from sanpy2.loading import load_recording
from sanpy2.discovery import DEFAULT_WAVEFORM_BACKEND, WaveformBackend
from sanpy2.native import NativeStore
from sanpy2.recording import Recording


def compare_recordings(expected: Recording, reopened: Recording, backend: WaveformBackend) -> None:
    """Check metadata and samples using the waveform storage contract.

    Args:
        expected: Recording before serialization.
        reopened: Recording read from the new store.
        backend: NWB permits clock and unit conversion roundoff. Zarr is exact.

    Raises:
        ValueError: Recording metadata or available signals changed.
        AssertionError: A waveform differs beyond the backend tolerance.
    """
    if expected.acquisition != reopened.acquisition:
        raise ValueError("Acquisition metadata changed")
    if expected.metadata != reopened.metadata or len(expected.sweeps) != len(reopened.sweeps):
        raise ValueError("Experimental metadata or sweep count changed")
    for original, restored in zip(expected.sweeps, reopened.sweeps, strict=True):
        if original.acquisition != restored.acquisition:
            raise ValueError(f"Sweep {original.sweep_id} acquisition changed")
        if (original.sweep_id, original.epochs, original.nwb_source) != (
            restored.sweep_id, restored.epochs, restored.nwb_source,
        ):
            raise ValueError(f"Sweep {original.sweep_id} identity, epochs, or NWB source changed")
        for signal in ("voltage", "current"):
            left, right = getattr(original, signal), getattr(restored, signal)
            if left is None or right is None:
                if left is not right:
                    raise ValueError(f"Sweep {original.sweep_id} {signal} availability changed")
                continue
            if backend == "nwb":
                np.testing.assert_allclose(left.time_s, right.time_s, atol=1e-12, rtol=0)
                np.testing.assert_allclose(left.values, right.values, atol=1e-12, rtol=1e-12)
            else:
                np.testing.assert_array_equal(left.time_s, right.time_s)
                np.testing.assert_array_equal(left.values, right.values)


def main() -> None:
    """Write and verify two native runs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Input ABF or NWB")
    parser.add_argument("store", type=Path, help="New native Zarr destination")
    parser.add_argument("--recording-index", type=int, help="Recording group for multi-group NWB")
    parser.add_argument("--waveform-backend", choices=("zarr", "nwb"), default=DEFAULT_WAVEFORM_BACKEND)
    args = parser.parse_args()

    recording = load_recording(args.source, recording_index=args.recording_index)
    run = analyze_spikes(recording)
    parameters = run.settings.detection
    alternative = parameters.model_copy(update={"min_peak_mv": parameters.min_peak_mv + 5})
    second_run = analyze_spikes(recording, alternative)
    store = NativeStore(args.store)
    store.create(recording, waveform_backend=args.waveform_backend)
    for result in (run, second_run):
        store.append_run(result)
    reopened = store.read_recording()
    compare_recordings(recording, reopened, args.waveform_backend)
    if (reopened.recording_id, reopened.source) != (recording.recording_id, recording.source):
        raise ValueError("Recording ID or ingest provenance changed")
    if tuple(map(store.read_run, store.run_ids())) != (run, second_run):
        raise ValueError("Saved runs differ from the original analyses")
    print(f"Verified Zarr: {len(recording.sweeps)} sweeps, {run.file.spike_count} spikes, two runs")


if __name__ == "__main__":
    main()
