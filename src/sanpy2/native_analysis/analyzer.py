"""Run independent native measurements and refresh only dependent results."""

from datetime import UTC, datetime
from importlib.metadata import version

from pydantic import ValidationError

from sanpy2._provenance import git_commit
from sanpy2.epochs import WaveformType
from sanpy2.native_analysis.fi import fi_issue, measure_step, summarize_fi
from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.issues import AnalysisIssue, IssueCode
from sanpy2.native_analysis.parameters import DetectionParameters
from sanpy2.native_analysis.run import AnalysisProvenance, AnalysisRun, RecordedSpike, StepProvenance, SweepResult
from sanpy2.native_analysis.qc import measure_qc
from sanpy2.native_analysis.settings import AnalysisSettings, FiSettings, PassiveSettings, QcSettings
from sanpy2.native_analysis.passive import measure_passive
from sanpy2.recording import Recording, Sweep


def _independent_issues(issues: tuple[AnalysisIssue, ...]) -> tuple[AnalysisIssue, ...]:
    """Retain diagnostics unrelated to the measurements being replaced."""
    return tuple(i for i in issues if i.code != IssueCode.DETECTION_FAILED
                 and i.feature_group not in ("detection", "fi", "stim_passive"))


def _analyze_sweep(sweep: Sweep, parameters: DetectionParameters, previous: SweepResult) -> SweepResult:
    """Isolate trace errors while letting model and programming errors surface."""
    retained = _independent_issues(previous.issues)
    try:
        spikes = detect_spikes(sweep.voltage, parameters, current=sweep.current)
    except ValidationError:
        raise
    except ValueError as exc:
        issue = AnalysisIssue(code=IssueCode.DETECTION_FAILED, feature="spike_count",
                              feature_group="detection", description=str(exc))
        return previous.model_copy(update={"fi": None, "stim_passive": None, "spikes": None, "issues": (*retained, issue)})

    events = []
    for spike in spikes:
        epoch = sweep.epochs.epoch_at(spike.threshold_s)
        if epoch is None:
            raise ValueError(f"No onset epoch for sweep {sweep.sweep_id}, spike {spike.spike_id}")
        events.append(RecordedSpike(epoch_id=epoch.epoch_id, epoch_role=epoch.role, **dict(spike)))
    return previous.model_copy(update={"fi": None, "stim_passive": None, "spikes": tuple(events), "issues": retained})


def analyze(recording: Recording, settings: AnalysisSettings = AnalysisSettings()) -> AnalysisRun:
    """Analyze one recording.

    ```python
    run = analyze(recording, AnalysisSettings.all_steps())
    spikes = run.to_tables().spikes
    ```

    Args:
        recording: Recording to analyze.
        settings: Which measurements to make, as
            [AnalysisSettings][sanpy2.native_analysis.settings.AnalysisSettings]. The
            default only detects spikes. Use AnalysisSettings.all_steps() to also run
            the passive, FI and QC analysis.

    Returns:
        The results, as an [AnalysisRun][sanpy2.native_analysis.run.AnalysisRun].

    Note:
        A sweep that cannot be analyzed does not stop the others. The issues
        table says what went wrong.
    """
    return _apply_steps(recording, settings, _empty_run(recording))


def _apply_steps(recording: Recording, settings: AnalysisSettings, run: AnalysisRun) -> AnalysisRun:
    """Apply requested steps in dependency order to an immutable starting snapshot."""
    if settings.qc is not None:
        run = analyze_qc(recording, settings.qc, run=run)
    if settings.detection is not None:
        run = analyze_spikes(recording, settings.detection, run=run)
    for request in (settings.seal_test, settings.stim_passive):
        if request is not None:
            run = analyze_passive(recording, request, run=run)
    return analyze_fi(recording, settings.fi, run=run) if settings.fi is not None else run


def _empty_run(recording: Recording) -> AnalysisRun:
    """Start with no measurements and retain the source sweep order."""
    sweeps = []
    for sweep in recording.sweeps:
        issues = ()
        if issue := sweep.loader_issue:
            issues = (AnalysisIssue(feature="voltage", feature_group="loader", **issue.model_dump()),)
        sweeps.append(SweepResult(sweep_id=sweep.sweep_id, issues=issues))
    return AnalysisRun(recording_id=recording.recording_id, settings=AnalysisSettings(detection=None),
                       provenance=AnalysisProvenance(source=recording.source),
                       sweeps=tuple(sweeps))


def _stamp() -> StepProvenance:
    """Capture the software and time for just the requested step."""
    return StepProvenance(started_at=datetime.now(UTC), sanpy2_version=version("sanpy2"),
                           sanpy2_git_commit=git_commit())


def analyze_spikes(recording: Recording, parameters: DetectionParameters = DetectionParameters(),
                   *, run: AnalysisRun | None = None) -> AnalysisRun:
    """Replace spike measurements and invalidate stimulus passive and FI in a new snapshot.

    Args:
        recording: Source waveforms.
        parameters: Settings for this detection pass.
        run: Optional snapshot containing independent measurements to retain.

    Returns:
        New immutable run with a fresh identifier and detection timestamp.

    Raises:
        ValueError: Source mismatch or inconsistent measurement data.
    """
    base = run if run is not None else _empty_run(recording)
    base.check_recording(recording)
    stamp = _stamp()
    settings = base.settings.model_copy(update={"stim_passive": None, "detection": parameters, "fi": None})
    provenance = base.provenance.model_copy(update={"stim_passive": None, "detection": stamp, "fi": None})
    sweeps = tuple(prior if s.loader_issue else _analyze_sweep(s, parameters, prior)
                   for s, prior in zip(recording.sweeps, base.sweeps, strict=True))
    return AnalysisRun(recording_id=recording.recording_id, settings=settings,
                       provenance=provenance, sweeps=sweeps, issues=_independent_issues(base.issues))


def _passive_sweep(sweep: Sweep, previous: SweepResult, settings: PassiveSettings) -> SweepResult:
    """Select by role on this sweep and replace only that role's diagnostics."""
    slot = settings.slot
    issues = [i for i in previous.issues if i.feature_group != slot]
    pulses = sweep.epochs.by_role(settings.role, start_s=settings.pulse_start_s)
    result = None
    if len(pulses) > 1:
        issues.append(AnalysisIssue(feature=slot, feature_group=slot, code=IssueCode.AMBIGUOUS_EPOCH,
                                    description="Several epochs have this role. Choose one with pulse_start_s."))
    elif pulses:
        pulse = pulses[0]
        if settings.role == "stim" and previous.detection_status != "ok":
            issues.append(AnalysisIssue(feature=slot, feature_group=slot, code=IssueCode.MISSING_DEPENDENCY,
                                        dependency="spike_count", description="Cannot confirm a spike-free stimulus."))
        elif settings.role == "seal_test" or not any(
                s.epoch_id == pulse.epoch_id for s in previous.spikes or ()):
            result = measure_passive(sweep, pulse, settings)
    return previous.model_copy(update={slot: result, "issues": tuple(issues)})


def analyze_passive(recording: Recording, settings: PassiveSettings, *,
                    run: AnalysisRun | None = None) -> AnalysisRun:
    """Replace one passive family while retaining all independent measurements.

    Args:
        recording: Original recording with annotated epochs.
        settings: Pulse role, filter and measurement windows.
        run: Previous snapshot. Required for spike-free stimulus selection.

    Returns:
        A new snapshot with one result per eligible sweep for this role.

    Raises:
        ValueError: Source mismatch or missing detection for stimulus selection.
    """
    base = run if run is not None else _empty_run(recording)
    base.check_recording(recording)
    if settings.role == "stim" and base.settings.detection is None:
        raise ValueError("Run spike detection before selecting spike-free stimuli")
    stamp = _stamp()
    sweeps = tuple(prior if s.loader_issue else _passive_sweep(s, prior, settings)
                   for s, prior in zip(recording.sweeps, base.sweeps, strict=True))
    return AnalysisRun(recording_id=recording.recording_id, sweeps=sweeps, issues=base.issues, fi=base.fi,
                       settings=base.settings.model_copy(update={settings.slot: settings}),
                       provenance=base.provenance.model_copy(update={settings.slot: stamp}))


def analyze_fi(recording: Recording, settings: FiSettings = FiSettings(), *, run: AnalysisRun) -> AnalysisRun:
    """Replace stimulus timing and FI regression from existing detections.

    Args:
        recording: Source recording with assigned stimulus roles.
        settings: Pulse selection and current bounds for the fit.
        run: Snapshot with spike detection already performed.

    Returns:
        A new snapshot preserving all independent measurements.

    Raises:
        ValueError: Missing spike detection or mismatched recording.
    """
    run.check_recording(recording)
    if run.settings.detection is None:
        raise ValueError("Run spike detection before FI analysis")
    stamp = _stamp()
    steps = {}
    diagnostics = {}
    for source, row in zip(recording.sweeps, run.sweeps, strict=True):
        sid = source.sweep_id
        pulses = source.epochs.by_role("stim", start_s=settings.pulse_start_s)
        if row.detection_status != "ok" or not pulses:
            continue
        if len(pulses) > 1:
            diagnostics[sid] = fi_issue(IssueCode.AMBIGUOUS_EPOCH, "fi", "Several epochs have the role stim. Choose one with pulse_start_s.")
            continue
        pulse, = pulses
        if pulse.waveform_type != WaveformType.STEP:
            diagnostics[sid] = fi_issue(IssueCode.UNSUPPORTED_WAVEFORM, "fi", "FI requires a square step.")
            continue
        baseline = source.epochs.preceding_baseline(pulse)
        spikes = [s for s in row.spikes if s.epoch_id == pulse.epoch_id]
        steps[sid] = measure_step(pulse, baseline.command_level_pa if baseline else None, spikes)
    summary = summarize_fi(steps, settings)
    sweeps = []
    for row in run.sweeps:
        step = steps.get(row.sweep_id)
        if step and step.delta_current_pa is not None and summary.fi_slope_hz_per_pa is not None:
            if summary.fi_fit_current_min_pa <= step.delta_current_pa <= summary.fi_fit_current_max_pa:
                step = step.model_copy(update={"included_in_fi_fit": True})
        issues = [i for i in row.issues if i.feature_group != "fi"]
        if row.sweep_id in diagnostics:
            issues.append(diagnostics[row.sweep_id])
        sweeps.append(row.model_copy(update={"fi": step, "issues": tuple(issues)}))
    return AnalysisRun(recording_id=recording.recording_id, sweeps=sweeps, issues=run.issues, fi=summary,
                       settings=run.settings.model_copy(update={"fi": settings}),
                       provenance=run.provenance.model_copy(update={"fi": stamp}))


def analyze_qc(recording: Recording, settings: QcSettings = QcSettings(), *,
               run: AnalysisRun | None = None) -> AnalysisRun:
    """Replace only the raw voltage QC measurements and their provenance.

    Args:
        recording: Source sweeps in acquisition order.
        settings: Independent voltage measurement windows.
        run: Previous snapshot, if any.

    Returns:
        New snapshot including one QC result per eligible sweep.

    Raises:
        ValueError: The supplied snapshot belongs to a different source.
    """
    base = run if run is not None else _empty_run(recording)
    base.check_recording(recording)
    stamp = _stamp()
    sweeps = tuple(prior if source.loader_issue else prior.model_copy(update={"qc": measure_qc(source, settings)})
                   for source, prior in zip(recording.sweeps, base.sweeps, strict=True))
    return AnalysisRun(recording_id=recording.recording_id, sweeps=sweeps, issues=base.issues, fi=base.fi,
                       settings=base.settings.model_copy(update={"qc": settings}),
                       provenance=base.provenance.model_copy(update={"qc": stamp}))


class AnalysisSession:
    """Analyze one recording one step at a time.

    Use this to compare results with different DetectionParameters, PassiveSettings,
    FiSettings or QcSettings. To run every step once, use analyze().

    ```python
    session = AnalysisSession(recording)
    session.analyze_spikes(DetectionParameters(dvdt_threshold=15))
    session.analyze_fi()
    session.run.to_tables().fi
    ```

    Each method returns a new [AnalysisRun][sanpy2.native_analysis.run.AnalysisRun],
    which replaces session.run.

    Args:
        recording: Recording to analyze.
        run: AnalysisRun to continue from. The default starts with an empty one.

    Raises:
        ValueError: The AnalysisRun belongs to another recording.

    Note:
        analyze_spikes() clears the FI results and the passive results for the stim
        epoch, because both depend on the spikes. Run those steps again afterwards.
    """

    def __init__(self, recording: Recording, run: AnalysisRun | None = None) -> None:
        """Start from a loaded snapshot or an unanalyzed recording.

        Raises:
            ValueError: The snapshot belongs to a different recording.
        """
        if run is not None:
            run.check_recording(recording)
        self.recording = recording
        self.run = run if run is not None else _empty_run(recording)

    def update_metadata(self, **changes: str | bool | None) -> Recording:
        """Set experimental metadata of the recording, such as the condition.

        Args:
            **changes: Fields of
                [ExperimentalMetadata][sanpy2.recording.ExperimentalMetadata] to set.
                Use None to clear a field.

        Returns:
            The changed recording, which is also available as session.recording.

        Raises:
            ValueError: ExperimentalMetadata has no such field, or the value is
                invalid.
        """
        self.recording = self.recording.update_metadata(**changes)
        return self.recording

    def analyze_firing(self, parameters: DetectionParameters = DetectionParameters()) -> AnalysisRun:
        """Run spike detection, QC, FI and the passive analysis of the stim epoch.

        Passive results for the seal_test epoch are kept. QC, FI and passive use the
        default QcSettings, FiSettings and PassiveSettings.

        Args:
            parameters: Detection parameters, as
                [DetectionParameters][sanpy2.native_analysis.parameters.DetectionParameters].

        Returns:
            The new AnalysisRun.
        """
        settings = AnalysisSettings(
            detection=parameters, qc=QcSettings(), stim_passive=PassiveSettings(role="stim"),
            fi=FiSettings(),
        )
        self.run = _apply_steps(self.recording, settings, self.run)
        return self.run

    def analyze_fi(self, settings: FiSettings = FiSettings()) -> AnalysisRun:
        """Run the FI analysis, which fits spike frequency against stimulus current.

        Args:
            settings: Which currents to fit, as FiSettings.

        Returns:
            The new AnalysisRun.

        Raises:
            ValueError: Spikes have not been detected. Run analyze_spikes() first.
        """
        self.run = analyze_fi(self.recording, settings, run=self.run)
        return self.run

    def analyze_qc(self, settings: QcSettings = QcSettings()) -> AnalysisRun:
        """Run QC, which measures the baseline mean, RMS and slope of each sweep.

        Args:
            settings: The pre and post windows, as QcSettings.

        Returns:
            The new AnalysisRun.
        """
        self.run = analyze_qc(self.recording, settings, run=self.run)
        return self.run

    def analyze_spikes(self, parameters: DetectionParameters = DetectionParameters()) -> AnalysisRun:
        """Detect spikes and measure their features.

        Args:
            parameters: Detection parameters, as
                [DetectionParameters][sanpy2.native_analysis.parameters.DetectionParameters].

        Returns:
            The new AnalysisRun.
        """
        self.run = analyze_spikes(self.recording, parameters, run=self.run)
        return self.run

    def analyze_passive(self, settings: PassiveSettings) -> AnalysisRun:
        """Measure input resistance, time constant and sag.

        ```python
        session.analyze_passive(PassiveSettings(role="seal_test"))
        ```

        Args:
            settings: Which epoch to measure, as PassiveSettings. Its role is one of:

                - `"seal_test"`: the seal test epoch.
                - `"stim"`: the stimulus epoch, on sweeps where it has no spikes.

        Returns:
            The new AnalysisRun. Passive results for the other role are kept.

        Raises:
            ValueError: The role is `"stim"` and spikes have not been detected. Run
                analyze_spikes() first.
        """
        self.run = analyze_passive(self.recording, settings, run=self.run)
        return self.run
