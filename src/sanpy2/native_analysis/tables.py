"""Project one analysis snapshot into scalar rows with stable parent identifiers.

Measurement rows reuse the field definitions of their source models. Nested
issues become separate rows so diagnostics never multiply measurement rows.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal

import pandas as pd
from pydantic import create_model

from sanpy2.native_analysis.fi import FiResult, FiStepResult
from sanpy2.native_analysis.issues import AnalysisIssue
from sanpy2.native_analysis.qc import QcResult
from sanpy2.native_analysis.passive import PassiveResult
from sanpy2.native_analysis.settings import passive_slot
from sanpy2.native_analysis.run import AnalysisRun, FileResult, RecordedSpike, RunMetadata, SweepResult
from sanpy2.schema import DetectionStatus, Model, field_info as info
from sanpy2.tables import model_frame


@dataclass(frozen=True)
class AnalysisTables:
    """The results of one recording, as pandas tables.

    A measurement you did not request gives an empty table. Combine tables with
    the sweep_id column.

    Attributes:
        spikes: One row for each spike, with its threshold, height, width and
            other features.
        fi_steps: One row for each current step, with its firing rate and
            adaptation.
        fi: One row for the recording, with the rheobase and f-I slope.
        passive: One row for each seal test and each stimulus without spikes,
            with input resistance, time constant and sag.
        qc: One row for each sweep, with the noise and drift of its baseline.
        sweeps: One row for each sweep, with its number of spikes and whether
            detection worked.
        file: One row for the recording, with its total number of spikes.
        issues: One row for each thing that could not be measured, and why.
    """

    file: pd.DataFrame
    sweeps: pd.DataFrame
    spikes: pd.DataFrame
    fi: pd.DataFrame
    fi_steps: pd.DataFrame
    qc: pd.DataFrame
    passive: pd.DataFrame
    issues: pd.DataFrame


class _Identity(Model):
    """Link scalar rows to the recording and the specific run that produced them.

    Include both identifiers when combining tables from different snapshots.
    """

    recording_id: str = AnalysisRun.model_fields["recording_id"]
    run_id: str = AnalysisRun.model_fields["run_id"]


class FileRow(FileResult):
    """Count the sweeps and spikes detected in a recording, one row per recording.

    The row is present even when spike detection was not run.
    """

    run_id: str = AnalysisRun.model_fields["run_id"]


class SweepRow(_Identity):
    """List every sweep of a recording, one row per sweep.

    Use it to find sweeps without spikes, which have no rows in the spikes
    table. The detection status tells a sweep with no spikes from one that
    was not measured.
    """

    sweep_id: int = SweepResult.model_fields["sweep_id"]
    detection_status: DetectionStatus = info("Sweep detection outcome.", "Quality")
    spike_count: int | None = info("Accepted events, null without successful detection.", "Detection")


class IssueRow(_Identity, AnalysisIssue):
    """List every problem found in a run, one row per problem.

    The columns are the fields of AnalysisIssue, plus the result it belongs to.
    The owner says what kind of result that is, such as a spike or a sweep, and
    so which identifiers apply. The issue index starts at zero for each result.
    """

    owner: Literal["run", "sweep", "spike", "passive", "qc", "fi", "fi_step"] = info("Object reporting this issue.", "Identity")
    sweep_id: int | None = info("Source sweep, null for run issues.", "Identity")
    epoch_id: int | None = info("Pulse or spike onset epoch.", "Identity")
    spike_id: int | None = info("Event within the sweep, null for sweep issues.", "Identity")
    issue_id: int = info("Zero-based issue index within the owner.", "Identity")


# Retain the authoritative units, groups and plotting coordinates.
def _measurement_row(name: str, model: type[Model], purpose: str, *, per_sweep: bool = True) -> type[Model]:
    """Reuse scientific schema fields, placing nested diagnostics in their own table."""
    fields = {"sweep_id": (int, SweepResult.model_fields["sweep_id"])} if per_sweep else {}
    fields.update({key: (field.annotation, field) for key, field in model.model_fields.items() if key != "issues"})
    scope = "recording, run and sweep" if per_sweep else "recording and run"
    doc = (f"{purpose}\n\nThe columns are the fields of {model.__name__}, plus the {scope} they belong to.\n"
           "Problems with a measurement are listed in the issues table.")
    return create_model(name, __base__=_Identity, __doc__=doc, **fields)


SpikeRow = _measurement_row("SpikeRow", RecordedSpike, "List every detected spike, one row per spike.")
PassiveRow = _measurement_row("PassiveRow", PassiveResult, "List the passive measurements, one row per seal-test or stimulus pulse.")
QcRow = _measurement_row("QcRow", QcResult, "List the baseline checks, one row per sweep.")
FiStepRow = _measurement_row("FiStepRow", FiStepResult, "List the firing during each current step, one row per sweep.")
FiRow = _measurement_row("FiRow", FiResult, "Summarize firing versus current, one row per recording.", per_sweep=False)
ROW_MODELS = {"fi": FiRow, "fi_steps": FiStepRow, "qc": QcRow,
              "file": FileRow, "sweeps": SweepRow, "spikes": SpikeRow, "passive": PassiveRow, "issues": IssueRow}


def analysis_rows(run: AnalysisRun) -> dict[str, list[Model]]:
    """Collect all native tables using the same projections as single-table reads.

    Args:
        run: Native recording analysis.

    Returns:
        Typed scalar rows in recording, event and issue order.
    """
    return {name: list(iter_rows(run, name)) for name in ROW_MODELS}


def iter_rows(run: AnalysisRun, name: str, *, sweep_id: int | None = None) -> Iterator[Model]:
    """Project only the requested table, preserving native row and issue order.

    Args:
        run: Native recording analysis.
        name: Native result table name.
        sweep_id: Optional source identifier. Scoped issues exclude run and FI summaries.

    Yields:
        Typed rows suitable for native export or interactive use.

    Raises:
        KeyError: Unknown table or sweep.
        ValueError: A recording-wide table was requested for a single sweep.
    """
    model = ROW_MODELS[name]
    if sweep_id is not None and name in ("file", "fi"):
        raise ValueError(f"{name} is a recording-wide table")
    identity = dict(recording_id=run.recording_id, run_id=run.run_id)
    if name == "file":
        yield FileRow(run_id=run.run_id, **dict(run.file))
        return
    if name == "fi":
        if run.fi is not None:
            yield FiRow(**identity, **run.fi.model_dump(exclude={"issues"}))
        return
    if name == "issues" and sweep_id is None:
        for owner, result in (("run", run), ("fi", run.fi)):
            if result is not None:
                for index, issue in enumerate(result.issues):
                    yield IssueRow(**identity, owner=owner, sweep_id=None, spike_id=None,
                                   epoch_id=None, issue_id=index, **dict(issue))

    sweeps = run.sweeps if sweep_id is None else (run.get_sweep(sweep_id),)
    for sweep in sweeps:
        ids = dict(**identity, sweep_id=sweep.sweep_id)
        if name == "sweeps":
            yield SweepRow(**ids, detection_status=sweep.detection_status, spike_count=sweep.spike_count)
            continue
        groups = {
            "spikes": sweep.spikes or (),
            "passive": (sweep.seal_test, sweep.stim_passive),
            "qc": (sweep.qc,),
            "fi_steps": (sweep.fi,),
        }
        if name != "issues":
            for item in groups[name]:
                if item is not None:
                    yield model(**ids, **item.model_dump(exclude={"issues"}))
            continue
        for owner, items in (("sweep", (sweep,)), ("spike", groups["spikes"]),
                             ("passive", groups["passive"]), ("qc", groups["qc"]),
                             ("fi_step", groups["fi_steps"])):
            for item in items:
                if item is None:
                    continue
                for index, issue in enumerate(item.issues):
                    yield IssueRow(**ids, **dict(issue), issue_id=index, owner=owner,
                                   epoch_id=getattr(item, "epoch_id", None),
                                   spike_id=getattr(item, "spike_id", None))


def analysis_tables(run: AnalysisRun) -> AnalysisTables:
    """Materialize independent DataFrames from the shared storage rows."""
    return AnalysisTables(**{key: model_frame(ROW_MODELS[key], rows)
                             for key, rows in analysis_rows(run).items()})


def restore_run(metadata: RunMetadata, *, file: tuple[FileRow, ...], sweeps: tuple[SweepRow, ...],
                spikes: tuple[SpikeRow, ...], passive: tuple[PassiveRow, ...],
                fi: tuple[FiRow, ...], fi_steps: tuple[FiStepRow, ...],
                qc: tuple[QcRow, ...], issues: tuple[IssueRow, ...]) -> AnalysisRun:
    """Reattach issues and events by identity, checking every relationship.

    Args:
        metadata: Run attributes excluding physical storage information.
        file: One derived summary.
        sweeps: Outcomes in source order.
        spikes: Events in detection order.
        passive: Measurements identified by role and local epoch.
        fi: Optional recording FI summary.
        fi_steps: Per-stimulus timing and fit participation.
        qc: Raw voltage measurements by sweep.
        issues: Diagnostics in owner-local order.

    Returns:
        Reconstructed native snapshot without reading waveform samples.

    Raises:
        ValueError: Invalid links, ordering or inconsistent summaries.
    """
    for rows in (file, sweeps, spikes, passive, qc, fi, fi_steps, issues):
        for row in rows:
            if row.run_id != metadata.run_id or row.recording_id != metadata.recording_id:
                raise ValueError("Table row belongs to another recording or run")

    diagnostics = defaultdict(list)
    for issue in issues:
        key = (issue.owner, issue.sweep_id, issue.epoch_id, issue.spike_id)
        if issue.issue_id != len(diagnostics[key]):
            raise ValueError("Invalid owner-local issue index")
        diagnostics[key].append(AnalysisIssue(**issue.model_dump(include=set(AnalysisIssue.model_fields))))

    events = defaultdict(list)
    for spike in spikes:
        key = ("spike", spike.sweep_id, spike.epoch_id, spike.spike_id)
        values = spike.model_dump(include=set(RecordedSpike.model_fields))
        events[spike.sweep_id].append(RecordedSpike(**values, issues=diagnostics.pop(key, ())))

    pulses = defaultdict(dict)
    for pulse in passive:
        key = ("passive", pulse.sweep_id, pulse.epoch_id, None)
        values = pulse.model_dump(include=set(PassiveResult.model_fields))
        slot = passive_slot(pulse.role)
        if slot in pulses[pulse.sweep_id]:
            raise ValueError("Duplicate passive result")
        pulses[pulse.sweep_id][slot] = PassiveResult(**values, issues=diagnostics.pop(key, ()))

    if len(fi) > 1:
        raise ValueError("Duplicate FI summary")
    summary = None
    if fi:
        summary = FiResult(**fi[0].model_dump(include=set(FiResult.model_fields)),
                           issues=diagnostics.pop(("fi", None, None, None), ()))
    steps = {}
    for step in fi_steps:
        if step.sweep_id in steps:
            raise ValueError("Duplicate FI step")
        key = ("fi_step", step.sweep_id, step.epoch_id, None)
        steps[step.sweep_id] = FiStepResult(**step.model_dump(include=set(FiStepResult.model_fields)),
                                            issues=diagnostics.pop(key, ()))

    quality = {}
    for row in qc:
        key = ("qc", row.sweep_id, None, None)
        if row.sweep_id in quality:
            raise ValueError("Duplicate sweep QC")
        values = row.model_dump(include=set(QcResult.model_fields))
        quality[row.sweep_id] = QcResult(**values, issues=diagnostics.pop(key, ()))

    results = []
    for row in sweeps:
        key = ("sweep", row.sweep_id, None, None)
        accepted = events.pop(row.sweep_id, ())
        if accepted and row.detection_status != "ok":
            raise ValueError("Spikes require a successful detection")
        result = SweepResult(sweep_id=row.sweep_id, fi=steps.pop(row.sweep_id, None), qc=quality.pop(row.sweep_id, None),
                             issues=diagnostics.pop(key, ()),
                             spikes=accepted if row.detection_status == "ok" else None, **pulses.pop(row.sweep_id, {}))
        if (row.detection_status, row.spike_count) != (result.detection_status, result.spike_count):
            raise ValueError("Inconsistent sweep summary")
        results.append(result)
    run_issues = diagnostics.pop(("run", None, None, None), ())
    if events or diagnostics or pulses or quality or steps:
        raise ValueError("Unmatched spike or issue owner")
    run = AnalysisRun(**dict(metadata), sweeps=results, fi=summary, issues=run_issues)
    if file != (FileRow(run_id=run.run_id, **dict(run.file)),):
        raise ValueError("Inconsistent file summary")
    return run
