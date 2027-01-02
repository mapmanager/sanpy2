# Read a saved collection

This page is for reading a saved collection from software other than SanPy2, such as
MATLAB, R or a website. In Python, use
[SavedCollection](reference/collections.md#sanpy2.collection.SavedCollection) instead.

A collection is a folder of ordinary CSV, JSON and NWB files:

```text
my-analysis/
├── sanpy2.json               where to find every table
├── sanpy2/
│   ├── collection.csv        one row for each recording
│   ├── pooled/               measurements from all recordings together
│   │   ├── spikes.csv
│   │   └── …
│   └── schemas/              what each column means, and its unit
└── recordings/
    └── entry-000000-group-000.zarr/
        ├── sanpy2.json       where to find this recording's files
        ├── recording.nwb     voltage and current
        └── sanpy2/           sweeps, metadata and AnalysisRuns
```

Start with `sanpy2.json` and follow the paths it gives, rather than building paths
yourself. Each path is relative to the folder of the `sanpy2.json` that contains it.

## Read the measurements

To compare recordings you need only the pooled tables. This example uses Python
without SanPy2:

```python
import json
from pathlib import Path

import pandas as pd

folder = Path("my-analysis")
tables = json.loads((folder / "sanpy2.json").read_text())["tables"]
spikes = pd.read_csv(folder / tables["pooled_spikes"]["path"])
```

`tables` can contain:

| Name | One row for each |
| --- | --- |
| `collection` | Recording |
| `batch_report` | Recording that was attempted, including any that failed |
| `pooled_file` | Analyzed recording |
| `pooled_sweeps` | Sweep |
| `pooled_epochs` | Epoch |
| `pooled_spikes` | Spike |
| `pooled_fi_steps` | `stim` epoch |
| `pooled_fi` | Recording |
| `pooled_passive` | `seal_test` epoch, or `stim` epoch without spikes |
| `pooled_qc` | Sweep |
| `pooled_issues` | Issue |

A collection saved without analysis has no pooled tables. Scripts can add their own
`pooled_` tables, so ignore any you do not recognize.

Each entry gives the `path` of the CSV and a `schema_path`. The schema is a
[JSON Schema](https://json-schema.org) with the description, unit and type of every
column. The [schema reference](schema-reference.md) shows the same information. A large
table also has a `gzip_path`, a compressed copy for faster downloads. The `nicepool`
paths are plot layouts for SanPy2 Web.

When reading a CSV:

- A blank cell means there is no value. It never means zero.
- Read ID columns as text, so that an animal named `007` does not become 7. In pandas, use
  `dtype={"animal_id": str}`.
- `item_id` joins rows from the same recording across tables. It can change when a
  collection is built again, so use `filename` to refer to a recording.

## Read the voltage and current

Each row of the collection table has a `discovery_path`, which leads to the
`sanpy2.json` of that recording. It lists the sweeps. This example continues from the
one above and reads the voltage of the first sweep:

```python
import h5py

row = pd.read_csv(folder / tables["collection"]["path"]).iloc[0]
index = folder / row.discovery_path
recording = json.loads(index.read_text())

sweep = recording["sweeps"][0]
attributes = json.loads((index.parent / sweep["attributes_path"]).read_text())["attributes"]
name = attributes["nwb_waveforms"]["response"]["name"]

with h5py.File(index.parent / recording["nwb_path"]) as nwb:
    series = nwb["acquisition"][name]
    data = series["data"]
    volts = data[:] * data.attrs["conversion"] + data.attrs["offset"]
    rate_hz = series["starting_time"].attrs["rate"]

voltage_mv = volts * 1000
```

The first sample is at time 0 of the sweep, and the rate gives the rest. A recording with
uneven sampling has a `timestamps` array instead of `starting_time`. For the current, use
`attributes["nwb_waveforms"]["command"]` and look under `stimulus/presentation`. The
command is null when the recording has no current. NWB stores current in amperes, so
multiply by 10<sup>12</sup> for pA.

`waveform_backend` in the recording's `sanpy2.json` says how the signals were saved. The
example is for `"nwb"`, the default. With `"zarr"` there is no NWB file, and each sweep's
`arrays` instead gives the path and unit of up to four
[Zarr version 3](https://zarr-specs.readthedocs.io/) arrays: `voltage_time_s`,
`voltage_mv`, `current_time_s` and `current_pa`.

## Mark spikes and epochs on a sweep

Times in every table are in seconds from the start of the sweep, so you can plot them
directly on the voltage. For spikes, select the rows with the same `item_id` and
`sweep_id`, then plot `threshold_s` against `threshold_mv`. Sweep IDs may start at 1 or
skip numbers, so do not use them as positions.

`attributes["epochs"]["epochs"]` lists the epochs of the sweep, each with its `role`,
`command_level_pa` and times. An epoch includes its `start_s` but not its
`stop_s`.

A sweep without spikes is not always a silent one. Check `detection_status` in the
sweeps table: `ok` means the sweep was analyzed.

## Read another AnalysisRun

A recording can keep several AnalysisRuns, which are listed under `runs` in its
`sanpy2.json`. The pooled tables use the one named by `run_id` in the collection table. A
blank `run_id` means the recording has not been analyzed.

Each run has its own tables, and its `attributes_path` leads to its
AnalysisSettings and the SanPy2 version that produced it.

## Check the version

Both kinds of `sanpy2.json` contain `"format": "sanpy2"` and a `layout_version`, now 2. It
changes when files move. Each run also has a `results_schema_version`, now 15, which
changes when the result tables do. Stop if you find a version you do not support.

SanPy2 is still changing and reads only the current versions. To update an older
collection, build it again from the original recordings. The
[changelog](../CHANGELOG.md) describes what changed.
