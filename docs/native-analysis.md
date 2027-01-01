# Native analysis measurements

This is the scientific specification for SanPy2 current-clamp analysis.
Times are sweep-relative seconds unless otherwise indicated. Values below
describe default settings. For a particular run, inspect its effective
settings. See [presets](native-presets.md) for parameter comparisons and
[backend design](backend-design.md#analysis-runtime) for execution and reruns.

## Spike detection

The low-level detector takes a voltage trace and returns accepted spikes.
Recording analysis supplies the command trace for transition warnings and
assigns each onset to an epoch after detection.

```python
from sanpy2.loading import load_recording
from sanpy2.native_analysis.detection import detect_spikes
from sanpy2.native_analysis.parameters import DetectionParameters

recording = load_recording("tests/data/abf/2021_07_20_0010.abf")
params = DetectionParameters()
events = detect_spikes(recording.sweeps[17].voltage, params)
```

### Filtering and derivative

- Use raw voltage by default. The optional median filter uses three samples
  and nearest-value padding. The optional second-order Butterworth low-pass
  uses a 3000 Hz default cutoff, forward and backward. It requires a uniform
  clock, a cutoff strictly below Nyquist and enough samples for padding.
  The selected waveform supplies all measurements. Raw samples remain intact.
- Calculate `np.gradient(mV, time_s) / 1000` once. A transition from below
  10 mV/ms to at least 10 mV/ms starts a candidate at the latter sample. There
  is no interpolation or secondary threshold. The detector passes the derivative to the candidate generator.

### Candidate peaks and refractory selection

- Take the first maximum within 5 ms of the candidate crossing, including the endpoint.
  When spikes are closer together than this window, a larger second peak replaces
  the first. Use a shorter window for firing above about 200 Hz.
  Require a later sample to confirm the voltage has stopped rising. A trace
  ending at its maximum cannot confirm a peak. Require a peak after onset,
  at least −20 mV, and a positive height of at least 10 mV above onset.
  For each unique peak, start with the earliest candidate and find the
  maximum derivative from that candidate up to (excluding) the peak. Walk
  backward to the start of the continuous interval at or above threshold
  containing that maximum. This sample defines onset. Apply height and
  refractory criteria using the refined onset. For example, sweep 17 of
  2021_07_20_0010 crosses during recovery at 29.6 ms, falls below threshold,
  then crosses at 31.2 ms on the way to the 31.7 ms peak.
- Compare successive qualifying onsets with the last retained event. Within
  2 ms keep the larger height, breaking ties in favor of the earlier event.
  Number events from zero within each sweep. An empty tuple means no events
  met these criteria.

## Waveform boundaries and widths

`detect_spikes` measures every accepted event after refractory selection.
Sample times refer to the sweep clock. All calculations use the selected
analysis waveform and its full-sweep derivative, including when plotting a
shorter interval. The next accepted threshold sample is excluded. For the
final spike the last sample is available.

- Upstroke is the maximum dV/dt from threshold up to, but excluding, peak.
  Downstroke is the most negative dV/dt from peak through the first sample
  at or below threshold voltage, bounded by the event. Without a return,
  use the available falling phase. No negative value gives a missing
  downstroke issue. Both results include sample, time, Vm and signed mV/ms.
  Inspect noisy derivatives before interpreting their extrema.
- Width levels are threshold voltage plus 10, 20, 50, 80 or 90 percent
  of peak minus threshold. Walk out from the peak on each side to the first
  sample at or below the level. Interpolate linearly between bracketing
  samples using the recorded times. Width in seconds is falling minus rising
  time. For example, `hw50_s` retains `hw50_rising_s`, `hw50_falling_s`
  and `hw50_mv` on the same spike.
- When a crossing is unavailable, keep the level, any successful crossing,
  the spike and all independent measurements. The missing crossing and
  width are null. Inspect `spike.issues` for the affected feature, stable code,
  severity and description. A successful measurement can still be noisy.

### General trough and slope ratio

After each accepted peak, take the first occurrence of the lowest analysis
voltage through `trough_window_ms` (default 50 ms). Stop before the next
threshold or at the last sweep sample. The peak itself is excluded.
Keep a minimum on the final sample with a `window_edge` warning. An empty
search leaves the measurements null. Latency is measured from the peak.
Amplitude is threshold voltage minus trough voltage and can be negative.
Use `trough_mv` and `trough_amplitude_mv` for point and segment overlays.

Recording analysis passes the command trace to `detect_spikes`. For a
standalone trace, pass `current=sweep.current` to enable the same check.
Each minimum search (general trough and fast AHP) reports its first
command change after the peak through the last included voltage sample.
Any change between successive command samples counts, including changes
on a ramp. This warning preserves all measurements. The separate fast AHP
half-recovery window does not extend the minimum search.

The dimensionless `upstroke_downstroke_ratio` divides the maximum upstroke
by the absolute negative downstroke. A missing downstroke leaves the ratio
null with a `missing_dependency` issue.

### Fast afterhyperpolarization

Every accepted spike gets a fast AHP measurement attempt on the analysis
voltage. Both configurable limits start at the peak and include the sample
at the time limit. Both stop before the next onset or at the sweep end.

- Within `fast_ahp_window_ms` (10 ms), find the lowest voltage after the peak.
  Use the first occurrence and require a value below onset and at least one
  later, higher sample in this window. A terminal minimum without a rise is
  unconfirmed. Latency runs from peak to trough. Depth is onset minus trough.
- At the midpoint of onset and trough voltage, interpolate the nearest
  crossings on either side of the trough. Search back to the peak and
  forward through `fast_ahp_recovery_window_ms` (20 ms from peak).
  `fast_ahp_hw50_s` is rising time minus falling time.
- Issues carry `feature_group="fast_ahp"` and the affected field. An absent
  trough leaves width unavailable with a dependency issue. Missing recovery
  preserves the trough, level and falling time. Recovery exactly on the last
  allowed sample retains the width with a `window_edge` warning.

The trough point and horizontal width use the shared plotting schema.
Add `fast_ahp_amplitude_mv` for a vertical depth segment. Cell-specific
curation belongs downstream.

## Passive measurements

Inspect existing role assignments with `recording.epoch_table()`. The table
includes unknown epochs by default. Filter with `role="stim"` or
`role=["stim", "seal_test"]`. Filtering retains the preceding baseline for
calculating ΔI even when baseline rows are hidden. Identify rows by sweep and local epoch ID. Compare
roles and times across sweeps because splitting a flat command to restore
a zero-step stimulus can change the ID sequence. For classified pulses,
ΔI uses the preceding baseline. Missing references remain null.

`PassiveSettings` is the detection settings model for a passive response.
It and `DetectionParameters` inherit the three flat fields of
`FilterSettings`. The shared `filter_voltage` accepts that base directly.
It processes the entire sweep before window selection. Each family has
independent controls. The default is raw Vm. See [presets](native-presets.md).

Use `session.analyze_passive(PassiveSettings(role="seal_test"))` independently.
For `role="stim"` first run spike detection. Require successful detection
and no onsets inside that stimulus, regardless of spikes elsewhere.

`EpochTable.by_role()` returns zero or more local epochs. The zero-current
stimulus can be inferred by splitting a flat command interval, changing
local IDs despite identical role timing. Missing roles create no result.
Resolve repeated roles with `pulse_start_s` or inspect the ambiguity issue.
Use `SweepResult.seal_test` and `SweepResult.stim_passive` for the two optional results
and `run.to_tables().passive` for one row per measured pulse.

- Average the final 20 ms of the immediately preceding baseline, bounded by
  its start. Resting Vm is available at zero holding current. Compute the
  final 20% pulse mean and population standard deviations. Stops are exclusive.
- Use signed steady minus baseline voltage and pulse minus holding current.
  Resistance in MΩ is 1000 × ΔVm (mV) / ΔI (pA). A zero step preserves
  the means and skips resistance, sag and fitting.
- Fit V∞ + A exp(−t/τ) by least squares for both current polarities, with
  t in seconds from onset and positive τ. Default window [1, 80) ms ends
  no later than pulse offset. At least four samples are needed. Preserve
  coefficients, bounds and RMSE for replotting. No fit quality cutoff applies.
- For negative steps, sag is steady Vm minus the first minimum in the pulse.
  Divide by baseline minus minimum for the ratio. Retain the measured value
  and flag a minimum in the steady interval or at the final sample.
- Plot windows and fits using `plot_passive` from either native plotting
  backend. The widget in `sanpy2.gui.passive_viewer` uses the applied snapshot.
  Editing fields alone never triggers analysis.

Use `passive_browser(session, sweep_id=10, residuals=True)` to compare the
measured steady voltage and fitted asymptote. Both plotting backends support
`residuals=True` for analysis voltage minus fit inside the fitted window.
The browser displays tau in milliseconds and preserves seconds in results.
**Zoom to fit** changes only the linked time axes. It uses the stored fit
start and stop times and is disabled when the selected pulse has no fit.

For a spike-free zero-current stimulus, retain baseline and steady voltage
statistics. Report `zero_current_step` separately for `input_resistance_mohm`
and `tau_s` so each null can be traced to its own issue.

Use `sanpy2.native_analysis.presets.preset_table` to compare parameters across
named presets in one family (`spikes`, `seal_test`, `stim`, `qc`, or `fi`).
The comparison runs independently of recordings. Use `get_preset` to retrieve
a preset and `session.run.settings` to inspect the settings actually applied.
A selected pulse remains visible even when spikes preclude passive analysis.

## Sweep QC

Use `session.analyze_qc()` for raw voltage statistics. Pass `QcSettings` to
change the [window settings](presets/qc.md). Batch the steps within one recording
with `analyze(recording, AnalysisSettings(qc=QcSettings()))`. For QC alone
set `detection=None`. Each step retains the others' results and provenance.
QC never labels a sweep acceptable or modifies downstream eligibility.

The default half-open windows cover the final 100 ms of the initial and
final baseline epochs. A positive offset moves a window earlier. If just
one boundary is missing from an otherwise annotated protocol, preserve
the other side and report the missing baseline. With no baseline roles
or a single uninterrupted epoch, use the first and last 100 ms of the
sweep (`window_source="sweep_edges"`). In that case the pre offset advances
from the start. Edge windows may include activity. Inspect the trace.
A requested window must fit entirely in the available interval. Each
statistic requires at least two samples. Windows are evaluated separately
and may overlap for short recordings.

For each window compute the arithmetic mean, population standard deviation
(RMS about the mean), maximum minus minimum and ordinary least-squares
slope of voltage against actual time in seconds. Store start and stop times,
sample count, baseline ID where applicable and fitted voltages at both
boundaries. Both mean and RMS changes are signed post minus pre. A failed
slope leaves the other measurements intact. Missing inputs produce
dependency issues for the affected changes. Loader exclusions remain
sweep issues and produce no QC row.

Use `run.get_sweep(14).qc` or `run.to_tables().qc`. Both native plotting
backends expose `plot_qc(recording, run, sweep_id, view="full")` with
`"pre"` and `"post"` close-ups. The [notebook](../examples/notebooks/native_analysis/qc_analysis.ipynb)
shows the browser and summary. The editable [script](../scripts/native_analysis/inspect_qc.py)
opens one Plotly view. The raw trace, command and stored segments share
a time axis. Changing the view never refits a slope.

## FI analysis

FI measures firing frequency as a function of the stimulus current increment.
The example uses the recording loaded above. Rerunning the fit reuses detected
spikes.

```python
from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.native_analysis.settings import FiSettings
from sanpy2.native_analysis.plotting.plotly import plot_fi, plot_fi_step

session = AnalysisSession(recording)
session.analyze_spikes()
run = session.analyze_fi()
summary_figure = plot_fi(run, show_intercept=True)
step_figure = plot_fi_step(recording, run, sweep_id=14)
refit = session.analyze_fi(FiSettings(current_range_pa=(20, 100)))
```

The [notebook](../examples/notebooks/native_analysis/fi_analysis.ipynb) uses an
included recording and the [script](../scripts/native_analysis/inspect_fi.py) uses CG562. Matplotlib
exposes the same plot functions. The browser highlights the selected
stimulus and supports summaries by sweep or current.

**Interval ownership.** After refractory selection, the later spike in each
consecutive pair receives the threshold difference in seconds and its
reciprocal in Hz. The first spike of each sweep has two nulls. For thresholds
at 90, 110 and 150 ms with a stimulus beginning at 100 ms, the 110 ms spike
has a sweep interval of 20 ms (50 Hz). Only the 40 ms interval ending at
150 ms (25 Hz) belongs to FI. Latency is 10 ms.

**Stimulus selection.** Use one square `stim` epoch per sweep. For multiple
matches select `pulse_start_s`. The current increment is the command minus
the preceding baseline command. Retain timing and count when the increment
is unknown and omit that point from current-based calculations. Excluded,
failed and missing-stimulus sweeps have no step. A successful silent pulse
has zero count and rate. QC and passive results never gate these measurements.

**Timing.** Count thresholds in [start, stop) and divide by individual pulse
duration in seconds. The first spike gives latency from stimulus onset. Two give first, last and mean
ISI, first and last frequency, arithmetic mean of reciprocal ISIs and maximum
instantaneous frequency. Three give the second ISI and frequency and both
first/second and first/last frequency ratios. Values above one indicate a
lower later frequency. Short trains receive one timing diagnostic. Unequal
pulse durations generate a warning.

**Recording summary.** Observed rheobase is the minimum strictly positive
increment with a spike, retaining the first such sweep in acquisition order.
Zero-step firing gets a separate warning. Maximum frequency uses individual
step rates. Sort all distinct known current levels and average repeats.
Compare adjacent means, allowing plateaus and 1e-12 Hz numerical roundoff.
With fewer than two levels, monotonicity is undefined. Record the count
and largest magnitude of decreases. A decrease generates a warning and
leaves the regression available.

**Regression.** Fit an intercept and slope by ordinary least squares on one
mean rate per current level. Default bounds run from observed rheobase to
the highest tested current and include later zeros. The optional inclusive
bounds override the default, even when no positive rheobase is observed.
The minimum is three distinct levels. `fi_fit_point_count` counts selected
levels even when insufficient. Only actual contributors receive
`included_in_fi_fit=True`. A constant rate has undefined R². A zero slope
has no unique current-axis intercept. Otherwise the extrapolated intercept
is minus the fitted intercept divided by slope. A refit leaves rheobase and
the full-curve monotonicity check unchanged.

## Measurement failures and curation

Keep independent measurements when a feature fails. For example, an
unconfirmed fast AHP leaves its depth and half-width undefined while the
spike peak and upstroke remain available. A warning can accompany a valid
number. Inspect the signal and the [issue definitions](native-issues.md)
before applying cell-specific curation. See [detection outcomes](backend-design.md#detection-outcomes)
for the distinction between a failed feature and a failed sweep.
