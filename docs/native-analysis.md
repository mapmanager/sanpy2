# How each measurement is calculated

Use this page to find out what a number in a results table means. It describes the
calculation with the default values of [DetectionParameters](detection-parameters.md),
[PassiveSettings](detection-parameters.md#sanpy2.native_analysis.settings.PassiveSettings),
[FiSettings](detection-parameters.md#sanpy2.native_analysis.settings.FiSettings) and
[QcSettings](detection-parameters.md#sanpy2.native_analysis.settings.QcSettings). Every
AnalysisRun keeps the values it used in `run.settings`.

The same name can mean something different in another program. See the
[comparison with other methods](neuronal-feature-reference.md) before comparing values.

Some rules apply throughout:

- **Time** is in seconds from the start of the sweep.
- **Voltage** is the raw voltage, unless `filter_method` is set. The filter applies to spike
  detection and the passive analysis. QC always uses the raw voltage.
- **Epochs** divide each sweep into intervals. The analysis uses the role of each epoch:
  `baseline`, `seal_test` or `stim`. See [Epochs](epochs.md) for an example of each.
- **`delta_current_pa`** is the current during an epoch minus the current during the
  baseline epoch just before it.
- **Empty values** mean that something could not be measured, never zero. The other
  measurements are kept, and the `issues` table gives the reason.

## Spike detection

SanPy2 finds spikes by how fast the voltage rises, called dV/dt. It works through each
sweep in this order:

1. **Find dV/dt crossings.** Calculate dV/dt at every sample. A possible spike starts where
   it goes from below `dvdt_threshold` (10 mV/ms) to that value or more.
2. **Find the peak.** Take the highest voltage within `peak_window_ms` (5 ms). The voltage
   must stop rising there, so a sweep that ends during the rise does not count.
3. **Set the threshold.** Go to the fastest point of the rise, then back to the first
   sample of the same rise at or above `dvdt_threshold`. An earlier bump that fell back
   below it is ignored.
4. **Check the size.** Keep the spike if its peak is at least `min_peak_mv` (−20 mV) and its
   height is at least `min_height_mv` (10 mV).
5. **Check the spacing.** If two thresholds are less than `refractory_ms` (2 ms) apart, keep
   the spike with the larger height.

Two spikes closer together than `peak_window_ms` can be counted as one. For firing above
about 200 Hz, use a smaller value.

## Spikes

Each row of the `spikes` table is one spike. Every feature is measured before the
threshold of the next spike, or the end of the sweep.

| Feature | Columns | Definition |
| --- | --- | --- |
| Threshold | `threshold_mv`, `threshold_s` | Voltage and time at the sample found in step 3 |
| Peak | `peak_mv`, `peak_s` | Highest voltage, found in step 2 |
| Height | `height_mv` | Peak minus threshold |
| Upstroke | `upstroke_dvdt` | Largest dV/dt between threshold and peak |
| Downstroke | `downstroke_dvdt` | Most negative dV/dt from the peak until the voltage returns to threshold |
| Upstroke/downstroke ratio | `upstroke_downstroke_ratio` | Upstroke divided by the absolute value of the downstroke |
| Interspike interval (ISI) | `isi_s` | Time from the previous threshold to this one |
| Instantaneous frequency | `instantaneous_frequency_hz` | 1 divided by `isi_s` |

The first spike of a sweep has no `isi_s` or `instantaneous_frequency_hz`.

### Half-width

`hw50_s` is the half-width: the time between the rising and falling voltage, halfway from
threshold to peak. `hw10_s`, `hw20_s`, `hw80_s` and `hw90_s` are the widths at 10, 20, 80 and
90% of the height.

The times are interpolated between samples, so a width can be more precise than the
sampling interval. If the voltage never falls back to a level, that width is empty.

### Fast AHP

The fast afterhyperpolarization (AHP) is the lowest voltage within `fast_ahp_window_ms`
(10 ms) of the peak. It must be below threshold, and the voltage must rise again within
that window.

- `fast_ahp_mv` is the lowest voltage.
- `fast_ahp_amplitude_mv` is threshold minus `fast_ahp_mv`.
- `fast_ahp_latency_s` is the time from the peak to the lowest voltage.
- `fast_ahp_hw50_s` is how long the voltage stays below the level halfway between threshold
  and `fast_ahp_mv`. It must recover to that level within `fast_ahp_recovery_window_ms`
  (20 ms) of the peak.

### Trough

The trough, `trough_mv`, is the lowest voltage within `trough_window_ms` (50 ms) of the
peak. Unlike the fast AHP, it does not have to be below threshold or be followed by a rise.
`trough_amplitude_mv` is threshold minus trough, so it is negative when the trough is above
threshold.

Look at the `issues` table before using a trough or fast AHP. A `command_transition` warning
means that the current changed during the search. A `window_edge` warning means that the
trough was the last sample searched. In both cases the value may not reflect the cell.

## FI

FI is spike frequency against stimulus current. It uses the spikes whose threshold falls
within the `stim` epoch, which must be a square step. Each sweep needs one `stim` epoch. If yours
have several, [choose which one to measure](epochs.md#choose-between-several-stim-epochs).

### fi_steps

Each row of the `fi_steps` table is the `stim` epoch of one sweep.

| Feature | Columns | Definition | Spikes needed |
| --- | --- | --- | --- |
| Current | `delta_current_pa` | `stim` minus baseline current | 0 |
| Frequency | `frequency_hz` | Spike count divided by the duration of the epoch | 0 |
| First-spike latency | `first_spike_latency_s` | Start of the epoch to the first threshold | 1 |
| ISI | `first_isi_s`, `last_isi_s`, `mean_isi_s` | Between thresholds within the epoch | 2 |
| Instantaneous frequency | `first_frequency_hz`, `last_frequency_hz`, `max_instantaneous_frequency_hz` | 1 divided by each ISI | 2 |
| Mean instantaneous frequency | `mean_instantaneous_frequency_hz` | Mean of the instantaneous frequencies, not 1 divided by `mean_isi_s` | 2 |
| Frequency ratios | `first_second_frequency_ratio`, `first_last_frequency_ratio` | First instantaneous frequency divided by the second, and by the last | 3 |

A frequency ratio above 1 means that firing slowed down. A spike before the `stim` epoch
never counts toward an ISI within it.

### fi

Each recording has one row in the `fi` table.

- **Observed rheobase**, `observed_rheobase_pa`, is the smallest positive
  `delta_current_pa` with a spike. It is one of the currents you recorded, not an estimate
  between them.
- **Maximum frequency**, `max_frequency_hz`, is the highest `frequency_hz` of any `stim`
  epoch.
- **FI slope**, `fi_slope_hz_per_pa`, is the slope of a straight line fitted to
  `frequency_hz` against `delta_current_pa`. The fit uses every current from the observed
  rheobase to the largest, and needs at least `min_fit_levels` (3). Sweeps with the same
  current are averaged first, so each current counts once.
- **FI R²**, `fi_r_squared`, is the R² of that line. It is empty when every frequency is the
  same.
- **X intercept**, `fi_x_intercept_pa`, is where the line crosses zero frequency. It is an
  extrapolation and can differ from the observed rheobase.

If the frequency falls at a higher current, `fi_monotonic` is false and a warning is added.
The line is still fitted, so check whether the fit should stop before the fall. Change its
range with `current_range_pa`.

## Passive

Each row of the `passive` table is one [epoch](epochs.md), and the `role` column says which:

- `seal_test` epochs are always measured.
- `stim` epochs are measured only when they contain no spikes.

| Feature | Columns | Definition |
| --- | --- | --- |
| Baseline | `baseline_mv` | Mean voltage during the last `baseline_window_ms` (20 ms) before the epoch |
| Resting Vm | `resting_mv` | `baseline_mv`, only when the holding current is zero |
| Steady | `steady_mv` | Mean voltage during the last `steady_fraction` (20%) of the epoch |
| Input resistance | `input_resistance_mohm` | `steady_mv` minus `baseline_mv`, divided by `delta_current_pa` |
| Tau | `tau_s` | Membrane time constant, from the fit below |
| Sag | `sag_mv` | `steady_mv` minus the lowest voltage during the epoch |
| Sag ratio | `sag_ratio` | `sag_mv` divided by `baseline_mv` minus the lowest voltage |

**Tau.** SanPy2 fits one exponential to the voltage from `tau_start_ms` (1 ms) to
`tau_stop_ms` (80 ms) after the start of the epoch, or to its end if that is sooner:

V(t) = V<sub>∞</sub> + A e<sup>−t/τ</sup>

Here t is the time since the epoch started, V<sub>∞</sub> is `tau_fit_asymptote_mv`, A is
`tau_fit_amplitude_mv` and τ is `tau_s`. Poor fits are not removed. Check `tau_fit_rmse_mv`,
the root mean squared difference between the fit and the voltage, or plot the fit.

**Sag.** It is measured only when `delta_current_pa` is negative. A ratio near 0 means little
or no sag. A `minimum_in_steady_window` warning means that the lowest voltage is within the
window used for `steady_mv`, so the voltage had not recovered.

When `delta_current_pa` is 0, `baseline_mv` and `steady_mv` are measured, but input
resistance, tau and sag are empty.

## QC

Each row of the `qc` table is one sweep. QC measures the raw voltage in two windows: the last
`pre_window_ms` (100 ms) of the first baseline epoch and the last `post_window_ms` (100 ms) of
the final baseline epoch. Columns start with `pre_` or `post_`.

| Feature | Columns | Definition |
| --- | --- | --- |
| Mean | `pre_mean_mv`, `post_mean_mv` | Mean voltage |
| RMS | `pre_rms_mv`, `post_rms_mv` | Root mean square around the mean, which is the standard deviation |
| Peak to peak | `pre_peak_to_peak_mv`, `post_peak_to_peak_mv` | Highest minus lowest voltage |
| Slope | `pre_slope_mv_per_s`, `post_slope_mv_per_s` | Slope of a straight line fitted to the voltage |
| Post − pre mean | `delta_vm_mv` | `post_mean_mv` minus `pre_mean_mv` |
| Post − pre RMS | `delta_rms_mv` | `post_rms_mv` minus `pre_rms_mv` |

If a sweep has no baseline epoch, or is a single epoch, the windows are at the start and end
of the sweep and `window_source` is `sweep_edges`. Those windows can contain spikes, so look
at the sweep. If a sweep has baseline epochs but does not start or end with one, the columns
for that side are empty.

QC never accepts or rejects a sweep. Choosing which sweeps to use is up to you.

## Issues

One failed measurement does not remove the others. A spike with no fast AHP still has its
threshold, height and half-width.

Each row of the `issues` table is one AnalysisIssue. An `error` explains an empty value. A
`warning` comes with a value that you should check. [Issue codes](native-issues.md) explains
each `code`. SanPy2 does not remove anything for you, so look at the recording before
excluding a spike or sweep.
