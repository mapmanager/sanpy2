# SanPy2

[![License: GPL v3](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
[![Python 3.13+](https://img.shields.io/badge/python-3.13%2B-blue)](https://www.python.org/downloads/)
[![Docs](https://img.shields.io/badge/docs-online-teal)](https://mapmanager.github.io/sanpy2/)
[![SanPy paper](https://img.shields.io/badge/SanPy%20paper-10.1016%2Fj.bpj.2024.02.025-blue)](https://doi.org/10.1016/j.bpj.2024.02.025)

SanPy2 analyzes whole-cell current-clamp recordings in Python. Give it a recording or a
folder of recordings and get tables of spikes, firing rates and membrane properties, ready
to plot and share.

SanPy2 is a Python package. **[SanPy2 Web](https://mapmanager.github.io/sanpy2-web/)** is a separate
graphical user interface (GUI) that uses SanPy2. It runs in your browser, with nothing to install.

**[Read the documentation](https://mapmanager.github.io/sanpy2/)** for guides and worked examples.

## What it measures

- **Spikes.** Detect every spike and measure more than 30 features of each, including
  threshold, height, half-width, upstroke and downstroke speed, and afterhyperpolarization.
- **FI.** Measure how spike frequency changes with injected current, including rheobase, FI
  slope, maximum frequency and first-spike latency.
- **Passive.** Measure resting membrane potential, input resistance, membrane
  time constant and voltage sag.
- **QC.** Measure the mean, RMS and slope of the baseline voltage in each sweep.

SanPy2 also lists an issue for anything it could not measure, and why.

## What it opens and saves

- **NWB.** Load and save [Neurodata Without Borders](https://nwb.org) files.
- **Dandisets.** Load published datasets from the [DANDI Archive](https://dandiarchive.org), or
  save your recordings as a validated Dandiset on your computer, ready to upload with DANDI's tools.
- **ABF.** Load Axon Binary Format files from pCLAMP.

Set the experimental metadata of each recording, such as its animal, cell type, genotype and
condition, then compare groups.

## Use the GUI

[SanPy2 Web](https://github.com/mapmanager/sanpy2-web) is a GUI for viewing recordings, spikes and
pooled plots, and for analyzing recordings with SanPy2. Open a collection from your computer, or
share one from the web with a link.

- [Open SanPy2 Web](https://mapmanager.github.io/sanpy2-web/)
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

- [Get started](docs/get-started.md), from installing SanPy2 to comparing recordings
- [Example notebooks](examples/notebooks/README.md), including how to save
  [NWB files](examples/notebooks/nwb_export.ipynb) and
  [Dandisets](examples/notebooks/dandiset_export.ipynb)
- [How each measurement is calculated](docs/native-analysis.md)
- [Read a saved collection](docs/native-zarr-layout.md) from other software
- [Changes](CHANGELOG.md) in each version

## Citation and license

To cite SanPy2, use the details in [CITATION.cff](CITATION.cff).

SanPy2 is free software under the [GNU General Public License, version 3](LICENSE).
