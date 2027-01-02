# Plots

Plot a Recording or an AnalysisRun, or browse them in a notebook.

Every plot comes in two versions that take the same arguments. Choose one by the
module you import from:

| Library | Use it for | Plots of an AnalysisRun | Plots of a Recording |
| --- | --- | --- | --- |
| [Plotly](https://plotly.com/python/) | Zooming and reading values on screen | `sanpy2.native_analysis.plotting.plotly` | `sanpy2.plotting.plotly` |
| [Matplotlib](https://matplotlib.org) | Figures for a paper | `sanpy2.native_analysis.plotting.matplotlib` | `sanpy2.plotting.matplotlib` |

```python
from sanpy2.native_analysis.plotting.plotly import plot_run

plot_run(recording, run, sweep_id=17).show()
```

The plots below are the Plotly versions.

## Plots of an AnalysisRun

::: sanpy2.native_analysis.plotting.plotly.plot_run
    options:
      heading_level: 3

::: sanpy2.native_analysis.plotting.plotly.plot_fi
    options:
      heading_level: 3

::: sanpy2.native_analysis.plotting.plotly.plot_fi_step
    options:
      heading_level: 3

::: sanpy2.native_analysis.plotting.plotly.plot_passive
    options:
      heading_level: 3

::: sanpy2.native_analysis.plotting.plotly.plot_qc
    options:
      heading_level: 3

## Plots of a Recording

::: sanpy2.plotting.plotly.plot_sweep
    options:
      heading_level: 3

::: sanpy2.plotting.plotly.plot_sweeps
    options:
      heading_level: 3

## Notebook browsers

These show plots with buttons and menus. They work only in a notebook.

::: sanpy2.gui.sweep_viewer.sweep_browser
    options:
      heading_level: 3

::: sanpy2.gui.collection_browser.collection_browser
    options:
      heading_level: 3

::: sanpy2.gui.fi_viewer.fi_browser
    options:
      heading_level: 3

::: sanpy2.gui.passive_viewer.passive_browser
    options:
      heading_level: 3

::: sanpy2.gui.qc_viewer.qc_browser
    options:
      heading_level: 3
