"""Exercise native batch analysis and saved collection readback on local 001261."""

from pathlib import Path
from time import perf_counter

import pandas as pd

from sanpy2.analysis.batch import BatchResults, CollectionAnalyzer
from sanpy2.analysis.pooling import POOL_MODELS, PooledTables
from sanpy2.collection import RecordingCollection, SavedCollection
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.native_analysis.settings import AnalysisSettings
from sanpy2.recording import Recording

SOURCE = Path.home() / "data/nwb/001261-draft"
EXPORT = Path(__file__).resolve().parents[2] / "tmp/native_analysis/001261-zarr"
EXPECTED_FILES = 152


def _check_epochs(recording: Recording, run: AnalysisRun) -> None:
    """Resolve each onset and pulse against its own sweep, including flat stimuli."""
    for sweep in recording.sweeps:
        result = run.get_sweep(sweep.sweep_id)
        for spike in result.spikes or ():
            epoch = sweep.epochs.epoch_at(spike.threshold_s)
            if epoch is None or (epoch.epoch_id, epoch.role) != (spike.epoch_id, spike.epoch_role):
                raise ValueError(f"Incorrect onset epoch in {run.recording_id}, sweep {sweep.sweep_id}")
        for role, pulse in (
            ("seal_test", result.seal_test), ("stim", result.stim_passive), ("stim", result.fi)
        ):
            if pulse is None:
                continue
            if pulse.epoch_id not in {e.epoch_id for e in sweep.epochs.by_role(role)}:
                raise ValueError(f"Incorrect {role} epoch in {run.recording_id}, sweep {sweep.sweep_id}")
            if role == "seal_test" and pulse.delta_current_pa == 0:
                raise ValueError(f"Zero-current seal test in {run.recording_id}, sweep {sweep.sweep_id}")


def _check_pools(memory: PooledTables, disk: PooledTables) -> None:
    """Compare every exported value and check recording, sweep and epoch links."""
    files = disk.file.set_index("item_id")
    if not files.index.is_unique:
        raise ValueError("Duplicate collection item")
    sweeps = ["item_id", "sweep_id"]
    epochs = [*sweeps, "epoch_id"]
    spikes = [*sweeps, "spike_id"]
    links = [
        (sweeps, disk.sweeps.set_index(sweeps).index),
        (epochs, disk.epochs.set_index(epochs).index),
        (spikes, disk.spikes.set_index(spikes).index),
    ]
    for name in POOL_MODELS:
        frame = getattr(disk, name)
        pd.testing.assert_frame_equal(getattr(memory, name), frame, check_exact=True, obj=name)
        if not frame.row_id.is_unique:
            raise ValueError(f"Duplicate row ID in {name}")
        for key in ("recording_id", "run_id"):
            if not frame[key].equals(frame.item_id.map(files[key])):
                raise ValueError(f"Invalid {key} in {name}")
        for keys, index in links:
            if keys[-1] in frame:
                children = frame[keys].dropna(subset=[keys[-1]])
                if not pd.MultiIndex.from_frame(children).isin(index).all():
                    raise ValueError(f"Unresolved {keys[-1]} in {name}")
        print(f"{name}: {len(frame)} rows")


def _summarize(pool: PooledTables) -> None:
    """Report measurement availability without judging physiological plausibility."""
    print("Detection:", pool.sweeps.detection_status.value_counts().to_dict())
    print("Epoch roles:", pool.epochs.role.value_counts().to_dict())
    print("Zero-current FI steps:", int(pool.fi_steps.delta_current_pa.eq(0).sum()))
    for frame, fields in (
        (pool.spikes, ["hw50_s", "fast_ahp_mv", "fast_ahp_hw50_s"]),
        (pool.qc, ["pre_rms_mv", "post_rms_mv"]),
        (pool.fi, ["observed_rheobase_pa", "fi_slope_hz_per_pa"]),
    ):
        print(f"Available among {len(frame)} rows:", frame[fields].count().to_dict())
    fields = ["epoch_id", "resting_mv", "input_resistance_mohm", "tau_s", "sag_mv"]
    print(pool.passive.groupby("role")[fields].count().to_string())
    print(pool.issues.groupby(["feature_group", "code"], dropna=False).size().to_string())


def validate(source: Path, target: Path, expected_files: int, *, workers: int = 1) -> None:
    """Analyze every NWB asset, then verify saved runs and all pooled tables.

    Args:
        source: Local Dandiset directory.
        target: New collection directory. Existing exports are never overwritten.
        expected_files: Required number of NWB source files, independent of groups.
        workers: Number of native batch workers.

    Raises:
        ValueError: Unexpected inventory or inconsistent saved data.
        RuntimeError: A batch job or sweep detection failed.
        AssertionError: Saved tables differ from runtime results.
    """
    catalog = RecordingCollection.from_local_dandiset(source)
    if len(catalog.entries) != expected_files or not catalog.entries:
        raise ValueError(f"Expected {expected_files} NWB files, found {len(catalog.entries)}")
    start = perf_counter()
    jobs = CollectionAnalyzer().analyze(
        catalog, settings=AnalysisSettings.all_steps(), output_dir=target,
        waveform_backend="zarr", workers=workers,
    )
    items = []
    for item in jobs:
        items.append(item)
        if item.error:
            print(item.entry, item.error)
        if len(items) % 10 == 0:
            print(f"{len(items)} attempts in {perf_counter() - start:.1f} s", flush=True)
    print(f"Analysis and export: {perf_counter() - start:.1f} s")
    batch = BatchResults(items)
    saved = SavedCollection.open(target)
    report = batch.get_batch_report_df()
    pd.testing.assert_frame_equal(report, saved.get_batch_report_df(), check_exact=True)
    if set(report.entry) != {entry.as_posix() for entry in catalog.entries}:
        raise ValueError("Batch report does not cover the source catalog")
    fragments = {item.run.recording_id: item.fragment for item in items if item.run is not None}
    for row in saved.to_table().rows:
        recording = saved.read_recording(row.recording_id)
        run = saved.read_run(row.recording_id)
        fragment = fragments.pop(row.recording_id)
        if run is None or run != fragment.run:
            raise ValueError(f"Selected run mismatch for {row.filename}")
        run.check_recording(recording)
        _check_epochs(recording, run)
        if fragment.epochs != {s.sweep_id: s.epochs for s in recording.sweeps}:
            raise ValueError(f"Epoch mismatch for {row.filename}")
    if fragments:
        raise ValueError(f"Missing recordings: {list(fragments)}")
    pool = saved.get_pooled_tables()
    _check_pools(batch.get_pooled_tables(), pool)
    _summarize(pool)
    print(f"{expected_files} files, {len(pool.file)} recordings, {perf_counter() - start:.1f} s total")
    if report.batch_status.eq("failed").any() or pool.sweeps.detection_status.eq("failed").any():
        raise RuntimeError("Inspect batch_report.csv and pooled issues for failures")


if __name__ == "__main__":
    validate(SOURCE, EXPORT, EXPECTED_FILES, workers=4)
