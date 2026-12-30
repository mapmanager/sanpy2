"""Project one analysis snapshot into scalar rows with stable parent identifiers.

Measurement rows reuse the field definitions of their source models. Nested
issues become separate rows so diagnostics never multiply measurement rows.
"""

from collections import defaultdict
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
    """Expose an AnalysisRun as independent pandas tables.

    File and FI summaries describe the recording. Sweeps, spikes, passive
    pulses, QC windows grouped by sweep and FI steps have separate tables.
    Issues link back to their owners. Empty tables retain their columns.
    Editing a frame leaves the original snapshot unchanged.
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
    """Link a recording's detection totals to one run.

    The file table contains one such summary even when detection was disabled.
    """

    run_id: str = AnalysisRun.model_fields["run_id"]


class SweepRow(_Identity):
    """Report detection status for each source sweep in a run.

    The sweep remains visible when it has no spike rows. Use detection_status to
    distinguish a successful zero count from an unavailable count.
    """

    sweep_id: int = SweepResult.model_fields["sweep_id"]
    detection_status: DetectionStatus = info("Sweep detection outcome.", "Quality")
    spike_count: int | None = info("Accepted events, null without successful detection.", "Detection")


class IssueRow(_Identity, AnalysisIssue):
    """Locate a diagnostic after flattening the nested results of one run.

    The owner determines which sweep, epoch and spike identifiers apply.
    The issue index is local to that owner and can repeat across results.
    """

    owner: Literal["run", "sweep", "spike", "passive", "qc", "fi", "fi_step"] = info("Object reporting this issue.", "Identity")
    sweep_id: int | None = info("Source sweep, null for run issues.", "Identity")
    epoch_id: int | None = info("Pulse or spike onset epoch.", "Identity")
    spike_id: int | None = info("Event within the sweep, null for sweep issues.", "Identity")
    issue_id: int = info("Zero-based issue index within the owner.", "Identity")


# Retain the authoritative units, groups and plotting coordinates.
def _measurement_row(name: str, model: type[Model], *, per_sweep: bool = True) -> type[Model]:
    """Reuse scientific schema fields, placing nested diagnostics in their own table."""
    fields = {"sweep_id": (int, SweepResult.model_fields["sweep_id"])} if per_sweep else {}
    fields.update({key: (field.annotation, field) for key, field in model.model_fields.items() if key != "issues"})
    scope = "recording, run and sweep" if per_sweep else "recording and run"
    doc = f"One {model.__name__} with {scope} identifiers. See IssueRow for diagnostics."
    return create_model(name, __base__=_Identity, __doc__=doc, **fields)


SpikeRow = _measurement_row("SpikeRow", RecordedSpike)
PassiveRow = _measurement_row("PassiveRow", PassiveResult)
QcRow = _measurement_row("QcRow", QcResult)
FiStepRow = _measurement_row("FiStepRow", FiStepResult)
FiRow = _measurement_row("FiRow", FiResult, per_sweep=False)
ROW_MODELS = {"fi": FiRow, "fi_steps": FiStepRow, "qc": QcRow,
              "file": FileRow, "sweeps": SweepRow, "spikes": SpikeRow, "passive": PassiveRow, "issues": IssueRow}


def analysis_rows(run: AnalysisRun) -> dict[str, list[Model]]:
    """Flatten ownership once, leaving nested diagnostics out of scalar columns.

    Args:
        run: Native recording analysis.

    Returns:
        Typed scalar rows in recording, event and issue order.
    """
    sweeps, spikes, passive, qc, fi_steps = [], [], [], [], []
    fi = []
    issues = [IssueRow(recording_id=run.recording_id, run_id=run.run_id, owner="run",
                       sweep_id=None, spike_id=None, epoch_id=None, issue_id=index, **dict(issue))
              for index, issue in enumerate(run.issues)]
    if run.fi is not None:
        fi.append(FiRow(recording_id=run.recording_id, run_id=run.run_id,
                        **run.fi.model_dump(exclude={"issues"})))
        for index, issue in enumerate(run.fi.issues):
            issues.append(IssueRow(recording_id=run.recording_id, run_id=run.run_id, owner="fi",
                                   sweep_id=None, spike_id=None, epoch_id=None, issue_id=index, **dict(issue)))
    for sweep in run.sweeps:
        ids = dict(recording_id=run.recording_id, run_id=run.run_id, sweep_id=sweep.sweep_id)
        sweeps.append(SweepRow(**ids, detection_status=sweep.detection_status, spike_count=sweep.spike_count))
        for item in (sweep, *(sweep.spikes or ()), sweep.seal_test, sweep.stim_passive, sweep.qc, sweep.fi):
            if item is None:
                continue
            owner = "sweep"
            if isinstance(item, RecordedSpike):
                owner = "spike"
                spikes.append(SpikeRow(**ids, **item.model_dump(exclude={"issues"})))
            elif isinstance(item, FiStepResult):
                owner = "fi_step"
                fi_steps.append(FiStepRow(**ids, **item.model_dump(exclude={"issues"})))
            elif isinstance(item, QcResult):
                owner = "qc"
                qc.append(QcRow(**ids, **item.model_dump(exclude={"issues"})))
            elif isinstance(item, PassiveResult):
                owner = "passive"
                passive.append(PassiveRow(**ids, **item.model_dump(exclude={"issues"})))
            for index, issue in enumerate(item.issues):
                issues.append(IssueRow(**ids, **dict(issue), issue_id=index, owner=owner,
                                       epoch_id=getattr(item, "epoch_id", None),
                                       spike_id=getattr(item, "spike_id", None)))
    summary = FileRow(run_id=run.run_id, **dict(run.file))
    return {"fi": fi, "fi_steps": fi_steps,
            "qc": qc, "file": [summary], "sweeps": sweeps, "spikes": spikes, "passive": passive, "issues": issues}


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
