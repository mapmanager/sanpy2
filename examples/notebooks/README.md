# SanPy2 example notebooks

| Notebook | What it shows |
| --- | --- |
| [Native versus IPFX](comparison/native_vs_ipfx.ipynb) | Compare threshold, peak and post-spike markers on a common clock and inspect the original IPFX DataFrame. |
| [Native detection](native_analysis/native_detection.ipynb) | Zoom across stacked sweeps and inspect Vm and dV/dt together. |
| [Detect spikes in an ABF](abf_detection.ipynb) | Choose a preset and inspect a sweep and its spike table. |
| [Explore pooled measurements](pooled_analysis.ipynb) | Group recordings and inspect individual failures and passive measurements. |
| [Work with a folder](batch_analysis.ipynb) | Save without detection, annotate, inspect a runtime report and reopen a batch. |
| [Export a local Dandiset](dandiset_export.ipynb) | Organize, validate and reopen three CG562 NWB assets without uploading. |
| [Export CG562 to NWB](nwb_export.ipynb) | Inspect calibration, edit metadata and verify all 45 sweeps after export. |
| [Plot a current-clamp analysis](plotting.ipynb) | Run both plotting backends on synthetic sweeps without downloading data. |
| [Browse a saved collection](browse_native_collection.ipynb) | Inspect a native batch, select and plot a recording, then edit a temporary copy and refresh the summary. |
| [Browse a collection](browse_collection.ipynb) | Browse a local ABF/NWB folder or a local or remote Dandiset. Select a recording to open it in the sweep viewer. |
| [Browse sweeps](browse_sweeps.ipynb) | Step through a single ABF or NWB recording and inspect voltage, stimulus, and epoch boundaries. |
| [Detect spikes](detect_spikes.ipynb) | Load the default native spike preset, run spike detection, and inspect result tables and spike features on the voltage trace. |
| [Passive analysis](native_analysis/passive_analysis.ipynb) | Inspect seal tests and subthreshold stimulus responses, including sag and tau fits. |
| [Sweep QC](native_analysis/qc_analysis.ipynb) | Inspect pre- and post-stimulus voltage windows, noise and drift. |
| [FI analysis](native_analysis/fi_analysis.ipynb) | Review firing rates, adaptation and the fitted FI curve. |

## Set up Jupyter

```sh
uv sync --locked --extra gui
uv run --no-sync python -m ipykernel install --sys-prefix --name sanpy2 --display-name "Python (SanPy2)"
```

Register the kernel once per virtual environment. Restart JupyterLab after
registration. If prompted, choose **Python (SanPy2)** under **Kernel → Change
Kernel**. Check `import sys; print(sys.executable)` for the project’s
`.venv/bin/python` or `.venv/bin/python3`.

## Launch from the command line

Run from the SanPy2 repository root. Only the comparison notebook requires the additional `--extra ipfx` flag.

```sh
uv run --locked --extra gui jupyter lab examples/notebooks/native_analysis/native_detection.ipynb
uv run --locked --extra gui --extra ipfx jupyter lab examples/notebooks/comparison/native_vs_ipfx.ipynb
uv run --locked --extra gui jupyter lab examples/notebooks/batch_analysis.ipynb
uv run --locked --extra gui jupyter lab examples/notebooks/abf_detection.ipynb
uv run --locked --extra gui jupyter lab examples/notebooks/browse_native_collection.ipynb
uv run --locked --extra gui jupyter lab examples/notebooks/browse_collection.ipynb
uv run --locked --extra gui jupyter lab examples/notebooks/browse_sweeps.ipynb
uv run --locked --extra gui jupyter lab examples/notebooks/plotting.ipynb
uv run --locked --extra gui jupyter lab examples/notebooks/detect_spikes.ipynb
uv run --locked --extra gui jupyter lab examples/notebooks/native_analysis/passive_analysis.ipynb
uv run --locked --extra gui jupyter lab examples/notebooks/native_analysis/fi_analysis.ipynb
```

In JupyterLab, update `SOURCE` in the collection notebook or `RECORDING_PATH`
in the single-recording notebooks to point to your data. For a remote Dandiset,
set `CACHE_ROOT` to a writable local directory. Then run the notebook cells
from top to bottom.
