# Epochs { #epochs }

An [Epoch](reference/recordings.md#sanpy2.epochs.Epoch) is a time interval within a sweep,
such as the time when a current step is on. Every epoch has a `role`, which says what it is
for. The analysis uses the role to decide where to measure.

![Two sweeps of an example recording, each divided into five epochs: baseline, seal_test, baseline, stim and baseline](images/epoch-roles.svg)

This simulated recording has two sweeps. The `seal_test` has the same current in both. The
current of the `stim` changes, so it hyperpolarizes the cell in sweep 0 and makes it fire in
sweep 1.

## Epoch roles

The roles are the values of [EpochRole](reference/recordings.md#sanpy2.epochs.EpochRole).

| Role | What it is | Used for |
| --- | --- | --- |
| `baseline` | The holding current, before, between and after the other epochs | QC, and the baseline of each passive measurement |
| `seal_test` | A small negative current step that is the same in every sweep | Passive analysis |
| `stim` | The main current step, which changes from sweep to sweep | FI, and passive analysis when it contains no spikes |
| `unknown` | An epoch that SanPy2 could not identify | Nothing |

Spike detection does not use roles. It searches the whole sweep, then saves the `epoch_role` of
the epoch where each spike reached threshold.

## Look at the epochs of a recording

The epochs of one sweep are its
[EpochTable](reference/recordings.md#sanpy2.epochs.EpochTable), in `sweep.epochs`. To list the
epochs of every sweep as a DataFrame, use `epoch_table()`:

```python
from sanpy2.loading import load_recording

recording = load_recording("my-recording.abf")
recording.epoch_table()
```

These columns are from sweep 0 in the figure:

| start_s | stop_s | role | command_level_pa | delta_current_pa |
| --- | --- | --- | --- | --- |
| 0 | 0.15 | `baseline` | 0 |  |
| 0.15 | 0.3 | `seal_test` | -50 | -50 |
| 0.3 | 0.45 | `baseline` | 0 |  |
| 0.45 | 0.88 | `stim` | -100 | -100 |
| 0.88 | 1 | `baseline` | 0 |  |

- `start_s` and `stop_s` are in seconds from the start of the sweep.
- `command_level_pa` is the current during the epoch.
- `delta_current_pa` is that current minus the current of the `baseline` just before it.

## How SanPy2 chooses the role

SanPy2 compares the current of all the sweeps when it opens a file:

- A step with the same negative current in every sweep is a `seal_test`.
- A step whose current changes between sweeps is the `stim`. If there are several such steps,
  SanPy2 does not guess which one is the stimulus, and their role is `unknown`.
- An interval at the holding current is a `baseline`.

A recording with one sweep has nothing to compare, so its steps are `unknown`. So are ramps and
sine waves.

## Set a role yourself

If a role is wrong or `unknown`, set it with
[assign_epoch_role](reference/recordings.md#sanpy2.analysis.protocol.assign_epoch_role) before
you analyze the recording. Take the times from `epoch_table()`.

```python
from sanpy2.analysis.protocol import assign_epoch_role
from sanpy2.epochs import EpochRole

recording = assign_epoch_role(recording, EpochRole.STIM, start_s=0.45, stop_s=0.88)
```

## Choose between several stim epochs

FI and the passive analysis measure one `stim` epoch in each sweep. If your sweeps have several,
set `pulse_start_s` to the `start_s` of the one to measure. It is a field of
[FiSettings](detection-parameters.md#sanpy2.native_analysis.settings.FiSettings) and
[PassiveSettings](detection-parameters.md#sanpy2.native_analysis.settings.PassiveSettings).

```python
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.settings import AnalysisSettings, FiSettings, PassiveSettings

settings = AnalysisSettings(
    fi=FiSettings(pulse_start_s=0.45),
    stim_passive=PassiveSettings(role="stim", pulse_start_s=0.45),
)
run = analyze(recording, settings)
```

Without `pulse_start_s`, those sweeps are not measured, and the `issues` table has an
`ambiguous_epoch` issue for each. Use `pulse_start_s` in the same way if a sweep has several
`seal_test` epochs.
