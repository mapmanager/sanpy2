"""Analyze independent recordings sequentially or in isolated worker processes."""

from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
import csv
from dataclasses import dataclass, replace
from functools import partial
from itertools import batched
from multiprocessing import get_context
from pathlib import Path

import pandas as pd

from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.run import AnalysisRun
from sanpy2.native_analysis.settings import AnalysisSettings
from sanpy2._collection_writer import collection_row, publish_collection, save_group, table_link
from sanpy2.collection import RecordingCollection
from sanpy2.discovery import DEFAULT_WAVEFORM_BACKEND, BatchReportRow, WaveformBackend
from sanpy2.tables import model_frame
from sanpy2.recording import SourceProvenance, RecordingRow, ExperimentalMetadata, detection_coverage
from sanpy2.analysis.pooling import Fragment, PooledTables, item_key


@dataclass(frozen=True)
class BatchItemResult:
    """Report one collection entry's run or an isolated load/analysis failure."""

    entry: Path
    source: SourceProvenance | None = None
    run: AnalysisRun | None = None
    error: str | None = None
    group_index: int | None = None
    output_path: Path | None = None
    _output_root: Path | None = None
    fragment: Fragment | None = None

    @property
    def report(self) -> BatchReportRow:
        """Summarize this attempt in memory, whether or not it was saved."""
        summary = self.run.file if self.run else None
        status = "saved" if self.output_path else "analyzed"
        error = self.error
        coverage = detection_coverage(summary.detection_success_count, summary.detection_failure_count) if summary else "not_run"
        return BatchReportRow(
            detection_coverage=coverage,
            entry=self.entry.as_posix(), source=self.source.locator if self.source else None,
            group_index=self.group_index, batch_status="failed" if error else status, error=error,
            output_path=self.output_path.relative_to(self._output_root).as_posix() if self.output_path else None,
            recording_id=summary.recording_id if summary else None,
            run_id=self.run.run_id if self.run else None,
            detection_success_count=summary.detection_success_count if summary else None,
            detection_failure_count=summary.detection_failure_count if summary else None,
            detection_excluded_count=summary.detection_excluded_count if summary else None,
            spike_count=summary.spike_count if summary else None,
        )


def get_batch_report_df(results: Iterable[BatchItemResult]) -> pd.DataFrame:
    """Consume results into a report without retaining waveform or spike arrays.

    Args:
        results: An analysis iterator or previously collected batch items.

    Returns:
        One row per recording group or source failure in input order.
    """
    return model_frame(BatchReportRow, [item.report for item in results])


def _analyze_entry(
    job: tuple[int, Path],
    *,
    collection: RecordingCollection,
    settings: AnalysisSettings,
    output_dir: Path | None,
    waveform_backend: WaveformBackend,
) -> tuple[BatchItemResult, ...]:
    entry_index, entry = job
    try:
        recordings = collection.open_groups(entry)
    except Exception as exc:
        return (BatchItemResult(entry, error=f"{type(exc).__name__}: {exc}"),)
    results = []
    for group_index, recording in enumerate(recordings):
        try:
            run = analyze(recording, settings=settings)
            path = None
            if output_dir is not None:
                path = save_group(output_dir, entry_index, group_index, recording, waveform_backend, run)
        except Exception as exc:
            results.append(BatchItemResult(
                entry, source=recording.source, group_index=group_index,
                error=f"{type(exc).__name__}: {exc}",
            ))
        else:
            results.append(BatchItemResult(
                entry, source=recording.source, run=run, group_index=group_index,
                output_path=path, _output_root=output_dir,
                fragment=Fragment(
                    recording.to_row(run=run).model_copy(update={"item_id": item_key(entry_index, group_index)}),
                    run, {s.sweep_id: s.epochs for s in recording.sweeps}),
            ))
    return tuple(results)


class BatchResults:
    """Retain per-recording fragments without waveforms and the original execution report."""

    def __init__(self, items: Iterable[BatchItemResult]) -> None:
        self._reports = []
        self._items: dict[str, Fragment] = {}
        for item in items:
            self._reports.append(item.report)
            if item.fragment:
                self._items[item.fragment.row.item_id] = item.fragment

    def get_batch_report_df(self) -> pd.DataFrame:
        """Return the original attempts, including load errors."""
        return model_frame(BatchReportRow, self._reports)

    def get_collection_df(self) -> pd.DataFrame:
        """Return current summaries in catalog order."""
        return model_frame(RecordingRow, [f.row for f in self._items.values()])

    def get_pooled_tables(self, item_id: str | None = None) -> PooledTables:
        """Return all rows, or only a changed item for an incremental GUI update."""
        return PooledTables.from_fragments(self._items.values() if item_id is None else [self._items[item_id]])

    def update_metadata(self, item_id: str, **changes: str | bool | None) -> None:
        """Replace validated annotations for one item in memory."""
        fragment = self._items[item_id]
        metadata = ExperimentalMetadata.model_validate({
            **fragment.row.model_dump(include=set(ExperimentalMetadata.model_fields)), **changes})
        self._items[item_id] = replace(fragment, row=fragment.row.model_copy(update=metadata.model_dump()))

    def replace_run(self, item_id: str, run: AnalysisRun) -> None:
        """Select a new analysis of the same recording without rebuilding other items."""
        fragment = self._items[item_id]
        if not isinstance(run, AnalysisRun):
            raise TypeError("Expected a native AnalysisRun")
        summary = run.file
        if summary.recording_id != fragment.row.recording_id or {s.sweep_id for s in run.sweeps} != set(fragment.epochs):
            raise ValueError("Run does not match the recording")
        fields = summary.model_dump(include=set(RecordingRow.model_fields))
        fields.update(run_id=run.run_id, detection_coverage=detection_coverage(summary.detection_success_count, summary.detection_failure_count))
        self._items[item_id] = replace(fragment, run=run, row=fragment.row.model_copy(update=fields))


class CollectionAnalyzer:
    """Dispatch one complete open-and-analyze job per local collection entry."""

    def collect(self, collection: RecordingCollection, *, settings: AnalysisSettings | None = None,
                workers: int = 1) -> BatchResults:
        """Collect interactive results. Use analyze for streaming to disk."""
        return BatchResults(self.analyze(collection, settings=settings, workers=workers))

    def analyze(
        self,
        collection: RecordingCollection,
        *,
        settings: AnalysisSettings | None = None,
        workers: int = 1,
        output_dir: Path | None = None,
        waveform_backend: WaveformBackend = DEFAULT_WAVEFORM_BACKEND,
    ) -> Iterator[BatchItemResult]:
        """Yield group results in collection order and optionally save them.

        Args:
            collection: Local recording paths and their loaders.
            settings: Native analysis settings. Defaults to all native steps.
            waveform_backend: Waveform storage for each saved recording.
            workers: One for serial analysis. A higher number spawns processes
                and requires pickleable loaders and a guarded Python entry point.
            output_dir: New directory for stores, batch report and collection.
                Exhaust the iterator to publish the final collection index.

        Returns:
            Iterator of per-group results and any source-level failures.

        Raises:
            ValueError: If options conflict or the worker count is less than one.
            FileExistsError: If the requested output directory already exists.
        """
        if settings is None:
            settings = AnalysisSettings.all_steps()
        elif not isinstance(settings, AnalysisSettings):
            raise TypeError("Expected native AnalysisSettings")
        if workers < 1:
            raise ValueError("workers must be at least one")
        if waveform_backend not in ("zarr", "nwb"):
            raise ValueError("Expected zarr or nwb waveform backend")
        if output_dir is not None:
            output_dir = Path(output_dir).resolve()
            output_dir.mkdir(parents=True, exist_ok=False)
            (output_dir / "recordings").mkdir()
        analyze_entry = partial(
            _analyze_entry, collection=collection, settings=settings, output_dir=output_dir,
            waveform_backend=waveform_backend,
        )
        results = self._results(collection, workers, analyze_entry)
        if output_dir is None:
            yield from results
            return
        rows = []
        path = output_dir / table_link("batch_report").path
        path.parent.mkdir()
        with path.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(BatchReportRow.model_fields))
            writer.writeheader()
            stream.flush()
            for item in results:
                report = item.report
                writer.writerow(report.model_dump())
                stream.flush()
                if item.output_path is not None:
                    row = collection_row(output_dir, item.output_path, report.run_id)
                    rows.append(row.model_copy(update={"item_id": item.fragment.row.item_id}))
                yield item
        publish_collection(output_dir, rows, visibility=collection._visibility, layouts=collection._layouts,
                           presets=collection._presets, batch=True)

    @staticmethod
    def _results(
        collection: RecordingCollection, workers: int,
        analyze_entry: Callable[[tuple[int, Path]], tuple[BatchItemResult, ...]],
    ) -> Iterator[BatchItemResult]:
        jobs = enumerate(collection.entries)
        if workers == 1 or len(collection.entries) < 2:
            for result in map(analyze_entry, jobs):
                yield from result
            return
        worker_count = min(workers, len(collection.entries))
        with ProcessPoolExecutor(max_workers=worker_count, mp_context=get_context("spawn")) as pool:
            for entries in batched(jobs, worker_count):
                for result in pool.map(analyze_entry, entries):
                    yield from result
