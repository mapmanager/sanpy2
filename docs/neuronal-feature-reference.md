# Neuronal feature survey

Historical comparison with [Allen IPFX](https://github.com/AllenInstitute/ipfx) 2.1.2, used to choose SanPy2's first features. For current SanPy2 measurements see the [native schema reference](schema-reference.md).

| Scope | IPFX provides beyond the rows at the time of the survey | Recommended additions |
| --- | --- | --- |
| Spike | Sample indices, timestamps, and voltages for landmarks; stimulus current where available; fast/slow trough and ADP landmarks; ISI type; upstroke/downstroke ratio | Add threshold and peak sample indices, trough time, and times and voltages for upstroke/downstroke extrema first. Fast/slow trough, ADP, and other IPFX landmarks are captured with nullable sample, time, voltage, and current fields where available. Current is reported only when the command and voltage share sample timestamps. The derivative ratio is reproducible from existing derivatives. |
| Sweep | Median ISI, ISI CV, and ISI-based adaptation; optional baseline, peak deflection, sag, pause, burst, and delay | Add median ISI and ISI CV with explicit window, clipping, and insufficient-interval rules. Persist selected-window start/stop and first-spike latency within that window. Model baseline, extremum, and steady-state potentials as explicit measurements with source windows before deriving sag, resistance, or tau. |
| File or recording | Long-square aggregation includes representative sweeps, baseline, sag, resistance, and tau | Keep run-wide outcome counts separate from per-recording physiology. Add maximum firing rate with its contributing sweep and window, and link rheobase first-spike measurements to the actual spike row. Preserve exact f–I fit inputs. Add subthreshold metrics only with an explicit measurement definition and traceable source sweeps. |

A source row should identify the recording, sweep, and spike as appropriate. Local identifiers can repeat across recordings in a file. Keep the effective parameters per analyzed recording and preserve sweep-relative time and the mapping to time-series samples.

## How SanPy2's measurements compare with published methods

**What is the purpose of this section?** To show where the same name means a
different measurement, so you know which values you can compare.

**What are we comparing?** The definitions used by three programs, not their
results on a recording:

- **SanPy2.** What it calculates now. See [how each measurement is calculated](native-analysis.md).
- **Allen IPFX 2.1.2.** The Allen Institute's Python package for patch-clamp
  recordings ([GitHub](https://github.com/AllenInstitute/ipfx),
  [documentation](https://ipfx.readthedocs.io/)).
- **Desai MATLAB code 1.0.1.** The analysis scripts of Niraj Desai, an author of
  [Dandiset 001261](https://dandiarchive.org/dandiset/001261), the source of SanPy2's example NWB
  recordings ([GitHub](https://github.com/nsdesai/patch_clamp_analysis/tree/v1.0.1),
  [archived release](https://doi.org/10.5281/zenodo.10975327)).

**Why?** Labs often call these values by the same name. A spike width, sag or f–I
slope from one program can differ from another because the definition differs,
even when both are correct. Check this table before comparing SanPy2's values
with a paper or with results from another program.

| Measurement | SanPy2 | Allen IPFX | Desai MATLAB code |
| --- | --- | --- | --- |
| Spike threshold | First sample of the final rise at or above 10 mV/ms | Last sample before the fastest rise at or below 5% of the sweep's average maximum dV/dt | First sample above 10 mV/ms, searched from 3 ms before the peak |
| Smallest spike | Peak of at least −20 mV, 10 mV above threshold | Peak of at least −30 mV, 2 mV above threshold | Peak of at least 0 mV that stands out by 30 mV |
| Spike width | Halfway from threshold to peak, also at 10, 20, 80 and 90% | Halfway from the following trough to the peak, or from threshold when that level is below threshold | Halfway from threshold to peak |
| First-spike latency | Step onset to threshold | Step onset to threshold | Step onset to peak |
| Afterhyperpolarization | Lowest voltage within 10 ms of the peak, as depth below threshold | Voltages of the fast trough, where the spike ends, and of the slow trough | Lowest voltage between the first two spikes, as depth below threshold |
| Input resistance | Each step separately, from its steady voltage change | Slope of a line through several negative steps, from their largest voltage change | Slope of a line through steps from −50 to 0 pA, from their steady voltage change |
| Membrane time constant | Exponential fit to each step, from 1 to 80 ms after its onset | Mean of fits to several negative steps, each starting at 10% of the voltage change | Exponential fit to one step, from about 2 ms after its onset |
| Sag | Steady minus lowest voltage in mV, and as a fraction of the largest voltage change, for every negative step | Fraction of the largest voltage change, from the step that comes closest to −100 mV | Highest voltage in the second half of the step minus the lowest in the first, in mV, at −60 pA. Its ratio is largest divided by steady voltage change |
| Rheobase | Smallest positive step with a spike | Smallest positive step with a spike | Smallest positive step with a spike |
| f–I slope | From rheobase to the largest step, using the mean rate at each current | All steps with a spike | From the step before rheobase to the step with the most spikes |
| Adaptation | First divided by second, and by last, instantaneous frequency in each step | Average relative change between successive intervals | Spikes in the second half of the step divided by the first half, at the step with the most spikes |

IPFX values are its defaults. SanPy2's can be changed in the
[presets](native-presets.md), and each saved analysis records the settings it used.

To see SanPy2 and IPFX mark the same spikes, open the
[comparison notebook](../examples/notebooks/comparison/native_vs_ipfx.ipynb).
