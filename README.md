# SanPy2

[![License: GPL v3](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue)](https://www.python.org/downloads/)
[![Docs](https://img.shields.io/badge/docs-online-teal)](https://mapmanager.github.io/sanpy2/)
[![SanPy paper](https://img.shields.io/badge/SanPy%20paper-10.1016%2Fj.bpj.2024.02.025-blue)](https://doi.org/10.1016/j.bpj.2024.02.025)

SanPy2 analyzes whole-cell current-clamp recordings in Python. Give it a recording or a
folder of recordings and get tables of spikes, firing rates and membrane properties, ready
to plot and share.

**[Try it in your browser](https://mapmanager.github.io/sanpy2-web/)**, with nothing to install.

**[Read the documentation](https://mapmanager.github.io/sanpy2/)** for guides and worked examples.

## What it measures

- **Spikes.** Detect every spike and measure more than 30 features of each, including
  threshold, height, half-width, upstroke and downstroke speed, and afterhyperpolarization.
- **Firing (f–I).** Measure how firing rate changes with injected current, including
  rheobase, f–I slope, maximum rate, first-spike latency and adaptation.
- **Passive properties.** Measure resting membrane potential, input resistance, membrane
  time constant and voltage sag.

SanPy2 also checks each sweep's baseline noise and drift, and lists anything it could not
measure and why.

## What it opens and saves

- **NWB.** Load and save [Neurodata Without Borders](https://nwb.org) files.
- **Dandisets.** Load published datasets from the [DANDI Archive](https://dandiarchive.org), or
  save your recordings as a validated Dandiset on your computer, ready to upload with DANDI's tools.
- **ABF.** Load Axon Binary Format files from pCLAMP.

Label recordings with the animal, cell type, genotype, condition and more, then compare groups.

## View and share results

[SanPy2 Web](https://github.com/mapmanager/sanpy2-web) shows recordings, spikes and pooled plots
in a browser. Open a collection from your computer, or share one from the web with a link.

- [Open the live site](https://mapmanager.github.io/sanpy2-web/)
- [Explore 152 recordings](https://mapmanager.github.io/sanpy2-web/?collection=https://data.mapmanager.net/sanpy2-web/datasets/luo_et_al_2024-draft/)
  from Luo et al. 2024, published as [Dandiset 001261](https://dandiarchive.org/dandiset/001261)

## Background

SanPy2 builds on [SanPy](https://cudmore.github.io/SanPy/), our original desktop application for
analyzing current-clamp recordings. SanPy was published in
[Biophysical Journal in 2024](https://pubmed.ncbi.nlm.nih.gov/38419330/). Read
[more about SanPy2's history](docs/about.md).

## Install

You need Python 3.13 and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/mapmanager/sanpy2.git
cd sanpy2
uv sync --extra gui
```

## Analyze a recording

This example uses a recording included with SanPy2. Replace the path with your own ABF or NWB file.

```python
from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.settings import AnalysisSettings

recording = load_recording("tests/data/abf/2021_07_20_0010.abf")
tables = analyze(recording, AnalysisSettings.all_steps()).to_tables()

print(tables.spikes[["sweep_id", "threshold_mv", "height_mv", "hw50_s"]])
print(tables.fi[["observed_rheobase_pa", "fi_slope_hz_per_pa"]])
```

## Analyze a folder

Save the results as a collection, then choose **Open Local** in
[SanPy2 Web](https://mapmanager.github.io/sanpy2-web/) to browse it.

```python
from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.collection import RecordingCollection

recordings = RecordingCollection.from_folder("tests/data/abf")
for item in CollectionAnalyzer().analyze(recordings, output_dir="my-analysis"):
    print(item.entry, item.error or "done")
```

## Learn more

- [Analysis guide](docs/analysis-guide.md) for spikes, f–I, passive properties and folders
- [Example notebooks](examples/notebooks/README.md)
- [How each measurement is calculated](docs/native-analysis.md)
- [Save NWB files](docs/development-workflows.md#export-a-standalone-nwb-recording) and
  [Dandisets](docs/development-workflows.md#export-a-local-dandiset)
- For developers: [workflows](docs/development-workflows.md), [design](docs/backend-design.md),
  [file format](docs/native-zarr-layout.md), [schema reference](docs/schema-reference.md)
  and [changes](CHANGELOG.md)

## Citation and license

To cite SanPy2, use the details in [CITATION.cff](CITATION.cff).

SanPy2 is free software under the [GNU General Public License, version 3](LICENSE).
