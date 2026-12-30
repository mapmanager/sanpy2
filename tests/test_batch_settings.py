"""Exercise native batch behavior."""

from pathlib import Path

import numpy as np
import pytest
from pyabf.abfWriter import writeABF1

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.collection import RecordingCollection


@pytest.mark.parametrize("workers", [1, 2])
def test_shared_settings(tmp_path: Path, workers: int) -> None:
    """Pass the same native settings through serial and process workers."""
    from sanpy2.native_analysis.settings import AnalysisSettings, QcSettings
    from sanpy2.native_analysis.parameters import DetectionParameters

    for name in ("one", "two"):
        writeABF1(np.zeros((2, 1600)), str(tmp_path / f"{name}.abf"), 10_000, units="mV")
    collection = RecordingCollection.from_folder(tmp_path)
    settings = AnalysisSettings(detection=DetectionParameters(min_peak_mv=15), qc=QcSettings())
    results = list(CollectionAnalyzer().analyze(collection, settings=settings, workers=workers))
    assert len(results) == 2
    for item in results:
        assert item.error is None
        assert item.run.settings == settings
        assert item.run.file.detection_success_count == 2


def test_failed_run_keeps_recording_and_diagnostics(tmp_path: Path) -> None:
    """Saving succeeds even when detection fails on every sweep."""
    from sanpy2.native_analysis.parameters import DetectionParameters
    from sanpy2.native_analysis.settings import AnalysisSettings
    from sanpy2.native_analysis.tables import analysis_tables
    from sanpy2.collection import SavedCollection

    writeABF1(np.zeros((2, 1600)), str(tmp_path / "quiet.abf"), 10_000, units="mV")
    target = tmp_path / "out"
    item, = CollectionAnalyzer().analyze(
        RecordingCollection.from_folder(tmp_path),
        settings=AnalysisSettings(detection=DetectionParameters(filter_method="butterworth", lowpass_hz=5000)),
        output_dir=target, waveform_backend="zarr",
    )
    assert item.output_path and item.report.batch_status == "saved"
    assert item.report.detection_coverage == "failed" and item.report.error is None
    saved = SavedCollection.open(target)
    row, = saved.to_table().rows
    assert row.run_id == item.run.run_id and row.detection_failure_count == 2
    assert row.detection_success_count == 0 and row.spike_count is None
    assert saved.get_collection_df().spike_count.isna().all()
    assert saved.get_batch_report_df().spike_count.isna().all()
    assert saved.read_recording(row.recording_id).sweeps
    run = saved.read_run(row.recording_id)
    assert run == item.run and "Nyquist" in run.sweeps[0].issues[0].description
    assert analysis_tables(run).file.spike_count.isna().all()
