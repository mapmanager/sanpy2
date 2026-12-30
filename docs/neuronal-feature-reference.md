# Neuronal feature survey

Historical comparison with Allen IPFX 2.1.2. For current SanPy2 measurements see the [native schema reference](schema-reference.md).

| Scope | IPFX provides beyond the rows at the time of the survey | Recommended additions |
| --- | --- | --- |
| Spike | Sample indices, timestamps, and voltages for landmarks; stimulus current where available; fast/slow trough and ADP landmarks; ISI type; upstroke/downstroke ratio | Add threshold and peak sample indices, trough time, and times and voltages for upstroke/downstroke extrema first. Fast/slow trough, ADP, and other IPFX landmarks are captured with nullable sample, time, voltage, and current fields where available. Current is reported only when the command and voltage share sample timestamps. The derivative ratio is reproducible from existing derivatives. |
| Sweep | Median ISI, ISI CV, and ISI-based adaptation; optional baseline, peak deflection, sag, pause, burst, and delay | Add median ISI and ISI CV with explicit window, clipping, and insufficient-interval rules. Persist selected-window start/stop and first-spike latency within that window. Model baseline, extremum, and steady-state potentials as explicit measurements with source windows before deriving sag, resistance, or tau. |
| File or recording | Long-square aggregation includes representative sweeps, baseline, sag, resistance, and tau | Keep run-wide outcome counts separate from per-recording physiology. Add maximum firing rate with its contributing sweep and window, and link rheobase first-spike measurements to the actual spike row. Preserve exact f–I fit inputs. Add subthreshold metrics only with an explicit measurement definition and traceable source sweeps. |

A source row should identify the recording, sweep, and spike as appropriate. Local identifiers can repeat across recordings in a file. Keep the effective parameters per analyzed recording and preserve sweep-relative time and the mapping to time-series samples.

## Published measurement definitions supplied for comparison

[Reference implementation](https://doi.org/10.5281/zenodo.10975327). Treat this as a feature profile with specific measurement windows. Spike detection and general waveform features can be used across stimuli and on spontaneous recordings.

| Measurements | Recipe and implications |
| --- | --- |
| Resting voltage, sag, input resistance, tau | Resting voltage is at zero injected current. Sag is steady-state minus minimum voltage at −60 pA. Resistance and tau use the −20 pA response. Preserve the selected sweep, holding level, and measurement window. An IPFX sag ratio or a pooled resistance fit has a different definition. |
| Rheobase and first-spike waveform | The recipe uses 500 ms steps and the first AP on the rheobase sweep. Threshold is the 10 mV/ms derivative crossing, amplitude is peak minus threshold, and width uses the midpoint between them. Retain the first spike reference. The IPFX threshold refinement and width conventions need separate labeling. |
| First-spike latency and derivatives | Latency starts at step onset. Upstroke and downstroke are the maximum and minimum voltage derivatives. |
| AHP amplitude, latency, and width | Use the minimum in the reported 100 ms post-spike measurement, threshold-to-minimum latency, and width at half amplitude. Confirm the exact search-window anchor and crossing rules against the supplied code before claiming parity. |
| f–I slope and maximum firing rate | The recipe fits the initial linear section. Its maximum rate uses 0–200 pA steps over the full 500 ms. Preserve the fit range and rate window. The existing SanPy2 opt-in IPFX fit uses successful spiking sweeps in the selected family. |
| Adaptation and ISI CV | Use the maximal current step. Adaptation is second-half spike count divided by first-half count, distinct from IPFX's successive-ISI adaptation. Record division-by-zero behavior and the interval and clipping policy for CV. |

Use units and documented measurement definitions as the source of truth. For sag, retain distinct names for voltage difference (mV) and IPFX fractional recovery. For f–I, record the selected sweeps and fit policy. The first policy uses all eligible spiking steps. An initial-segment fit is a separate selection policy that can reuse the same linear fit. The final choices of sag windows and initial-segment selection remain open.
