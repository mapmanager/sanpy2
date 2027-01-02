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
from sanpy2._filenames import find_row, row_filenames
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
    """Results of analyzing a collection, kept in memory instead of saved.

    Use this to review an analysis before you save it:

    ```python
    results = CollectionAnalyzer().collect(collection)
    print(results.filenames)  # the names you can use below
    results.update_metadata("cell1.abf", condition="control")
    spikes = results.get_pooled_tables().spikes
    ```

    Note:
        The voltage and current are not kept. Changes you make here do not reach
        the collection or a saved copy of it.
    """

    def __init__(self, items: Iterable[BatchItemResult]) -> None:
        self._reports = []
        self._items: dict[str, Fragment] = {}
        for item in items:
            self._reports.append(item.report)
            if item.fragment:
                self._items[item.fragment.row.item_id] = item.fragment

    @property
    def filenames(self) -> list[str]:
        """The name of every file that was analyzed.

        Each name is one you can use to choose a recording. If two folders have a
        file with the same name, the folder is included, as in `"day1/cell1.abf"`.
        Files that could not be opened are only in get_batch_report_df().
        """
        return row_filenames(f.row for f in self._items.values())

    def _item_id(self, filename: str | Path, recording_index: int | None) -> str:
        """Find the table key of the one recording that a filename and index refer to."""
        return find_row((f.row for f in self._items.values()), filename, recording_index).item_id

    def get_batch_report_df(self) -> pd.DataFrame:
        """Return the original attempts, including load errors."""
        return model_frame(BatchReportRow, self._reports)

    def get_collection_df(self) -> pd.DataFrame:
        """Return current summaries in catalog order."""
        return model_frame(RecordingRow, [f.row for f in self._items.values()])

    def get_pooled_tables(self, filename: str | Path | None = None, *,
                          recording_index: int | None = None) -> PooledTables:
        """Get the results as tables, for every recording or only one.

        Args:
            filename: File of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list. The default returns every recording.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Returns:
            The same tables as SavedCollection.get_pooled_tables().

        Raises:
            KeyError: The results have no such recording.
            ValueError: Several recordings match, or recording_index is missing or
                too large.
        """
        if filename is None:
            if recording_index is not None:
                raise ValueError("recording_index needs a filename")
            return PooledTables.from_fragments(self._items.values())
        return PooledTables.from_fragments([self._items[self._item_id(filename, recording_index)]])

    def update_metadata(self, filename: str | Path, *, recording_index: int | None = None,
                        **changes: str | bool | None) -> None:
        """Set experimental metadata for one recording in these results.

        Args:
            filename: File of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.
            **changes: Fields of
                [ExperimentalMetadata][sanpy2.recording.ExperimentalMetadata] to set, such
                as condition. Use None to clear a field.

        Raises:
            KeyError: The results have no such recording.
            ValueError: Several recordings match, recording_index is missing or too
                large, ExperimentalMetadata has no such field, or the value is
                invalid.
        """
        item_id = self._item_id(filename, recording_index)
        fragment = self._items[item_id]
        metadata = ExperimentalMetadata.model_validate({
            **fragment.row.model_dump(include=set(ExperimentalMetadata.model_fields)), **changes})
        self._items[item_id] = replace(fragment, row=fragment.row.model_copy(update=metadata.model_dump()))

    def replace_run(self, filename: str | Path, run: AnalysisRun, *, recording_index: int | None = None) -> None:
        """Use a new AnalysisRun of one recording in place of its current one.

        Args:
            filename: File of the recording, such as `"cell1.abf"`. Use a
                name from the filenames list.
            run: New AnalysisRun of the same recording.
            recording_index: Which recording to use when an NWB file contains
                several, one for each electrode. The first is 0.

        Raises:
            KeyError: The results have no such recording.
            TypeError: run is not an AnalysisRun.
            ValueError: The AnalysisRun belongs to another recording, several recordings
                match, or recording_index is missing or too large.
        """
        item_id = self._item_id(filename, recording_index)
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
    """Analyze every recording in a RecordingCollection, and save the results.

    ```python
    folder = "my-data"  # a folder of ABF and NWB files
    collection = RecordingCollection.from_folder(folder)
    for item in CollectionAnalyzer().analyze(collection, output_dir="my-analysis"):
        print(item.entry, item.error or "done")
    ```

    Then open the results with
    [SavedCollection][sanpy2.collection.SavedCollection].
    """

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
        """Analyze the recordings, and return each result as it is ready.

        Args:
            collection: Recordings to analyze.
            settings: Analysis steps to run, as
                [AnalysisSettings][sanpy2.native_analysis.settings.AnalysisSettings].
                The default is AnalysisSettings.all_steps().
            workers: How many recordings to analyze at the same time. The default
                is 1. Each worker is a separate Python process.
            output_dir: Folder to create for the saved collection. Without it,
                nothing is saved.
            waveform_backend: File format for the voltage and current. Used only
                with output_dir. Choose one:

                - `"nwb"` (default): [Neurodata Without Borders](https://www.nwb.org),
                  a standard format that other software can open.
                - `"zarr"`: SanPy2's own format, which stores the samples as
                  [Zarr](https://zarr.dev) arrays.

        Yields:
            One result per recording. Its entry is the file, its run is the AnalysisRun,
            and its error is None or the reason it failed. A failed
                recording does not stop the others.

        Raises:
            FileExistsError: output_dir already exists.
            TypeError: settings is not an AnalysisSettings.
            ValueError: workers is less than 1, or the format is unknown.

        Note:
            Nothing runs until you loop over the results, as in the example above.
            Finish the loop, because the collection cannot be opened until every
            recording is done.

            In a script that uses more than one worker, put your code under
            `if __name__ == "__main__":`.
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
