"""Generate one native SanPy2 collection using the default NWB waveform backend."""

from collections.abc import Iterator
from pathlib import Path

from sanpy2.analysis.batch import BatchItemResult, CollectionAnalyzer
from sanpy2.collection import RecordingCollection
from sanpy2.discovery import DEFAULT_WAVEFORM_BACKEND, WaveformBackend

SOURCE = Path.home() / "data/nwb/001261-draft"
EXPORT = Path(__file__).resolve().parents[2] / "tmp/native_analysis/001261-nwb"
EXPECTED_FILES = 152


def generate(catalog: RecordingCollection, target: Path, expected_files: int, *, workers: int,
             waveform_backend: WaveformBackend = DEFAULT_WAVEFORM_BACKEND) -> Iterator[BatchItemResult]:
    """Stream all analysis steps to a new native collection.

    Args:
        catalog: NWB sources.
        target: New collection directory.
        expected_files: Number of source files, independent of recording groups.
        workers: Parallel batch workers.
        waveform_backend: Waveform storage for each saved recording.

    Yields:
        Each result in catalog order. Exhaust the iterator to publish sanpy2.json.

    Raises:
        ValueError: The source inventory is unexpected.
        FileExistsError: The output directory already exists.
        RuntimeError: A batch job failed. The batch report remains available.
    """
    if len(catalog.entries) != expected_files or not catalog.entries:
        raise ValueError(f"Expected {expected_files} NWB files, found {len(catalog.entries)}")
    failed = 0
    for count, item in enumerate(CollectionAnalyzer().analyze(catalog, output_dir=target, workers=workers,
                                                                  waveform_backend=waveform_backend), 1):
        if item.error:
            failed += 1
            print(item.entry, item.error)
        if count % 10 == 0:
            print(f"{count} attempts", flush=True)
        yield item
    if failed:
        raise RuntimeError(f"{failed} failures. Inspect {target / 'sanpy2/batch_report.csv'}")
    print(f"Saved {target / 'sanpy2.json'}")


if __name__ == "__main__":
    for _ in generate(RecordingCollection.from_local_dandiset(SOURCE), EXPORT, EXPECTED_FILES, workers=4):
        pass
