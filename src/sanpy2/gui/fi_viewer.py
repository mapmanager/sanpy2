"""Explore native firing curves and within-stimulus timing in Jupyter."""

from html import escape
from typing import TYPE_CHECKING

from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.native_analysis.settings import FiSettings

if TYPE_CHECKING:
    from ipywidgets import VBox


def _readout(title: str, values: list[tuple[str, float | str | None]]) -> str:
    """Display a labeled group of applied measurements with explicit missing values."""
    cells = []
    for label, value in values:
        text = "—" if value is None else escape(value) if isinstance(value, str) else f"{value:.4g}"
        cells.append(f"<div>{label}<br><b>{text}</b></div>")
    grid = "display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:6px;margin:5px 0 12px"
    return f'<b>{title}</b><div style="{grid}">{"".join(cells)}</div>'


def fi_browser(session: AnalysisSession, *, sweep_id: int | None = None) -> "VBox":
    """View the f-I curve in a notebook, and change which currents are fitted.

    Args:
        session: Recording and results to browse, as an
            [AnalysisSession][sanpy2.native_analysis.analyzer.AnalysisSession].
            Changing the fit changes the session.
        sweep_id: ID of the sweep to start on. The default is the first sweep at
            rheobase.

    Returns:
        The browser. Put it on the last line of a notebook cell to show it.

    Raises:
        KeyError: The recording has no such sweep.
        ValueError: The session has no f-I results. Run analyze_fi() first.
    """
    import ipywidgets as w
    import plotly.graph_objects as go
    from IPython.display import display

    from sanpy2.native_analysis.plotting.plotly import plot_fi, plot_fi_step

    run = session.run
    if run.fi is None:
        raise ValueError("Run session.analyze_fi() first")
    ids = [s.sweep_id for s in run.sweeps]
    selected = run.fi.rheobase_sweep_id if sweep_id is None else sweep_id
    if selected is None:
        selected = ids[0]
    run.get_sweep(selected)
    sweep = w.SelectionSlider(options=ids, value=selected, description="Sweep", continuous_update=False)
    extrapolate = w.Checkbox(description="Show x-intercept", indent=False)
    settings = run.settings.fi
    bounds = settings.current_range_pa
    low, high = [w.Text(description=label, placeholder="Automatic", value=str(bounds[i]) if bounds else "",
                        layout=w.Layout(width="200px")) for i, label in enumerate(("Min pA", "Max pA"))]
    apply = w.Button(description="Refit FI", button_style="primary")
    error, details = w.HTML(), w.HTML()
    plots, summary = w.Output(), w.Output()
    metric = w.Dropdown(description="Compare", options={
        "Spike count": "spike_count", "Latency (s)": "first_spike_latency_s",
        "First frequency (Hz)": "first_frequency_hz", "Last frequency (Hz)": "last_frequency_hz",
        "Mean instantaneous (Hz)": "mean_instantaneous_frequency_hz",
        "First / second": "first_second_frequency_ratio", "First / last": "first_last_frequency_ratio",
    }, value="first_last_frequency_ratio")
    axis = w.ToggleButtons(options=["Current (pA)", "Sweep"])

    def overview(*_) -> None:
        """Compare individual observations, preserving repeats and missing values."""
        summary.clear_output()
        if session.run.fi is None:
            return
        rows = [s for s in session.run.sweeps if s.fi]
        x = [s.sweep_id if axis.value == "Sweep" else s.fi.delta_current_pa for s in rows]
        y = [getattr(s.fi, metric.value) for s in rows]
        colors = ["#c04d17" if s.sweep_id == sweep.value else "#385778" for s in rows]
        fig = go.Figure(go.Scatter(x=x, y=y, mode="markers", marker=dict(size=10, color=colors),
                                   text=[f"Sweep {s.sweep_id}" for s in rows]))
        fig.update_layout(template="plotly_white", xaxis_title=axis.value, yaxis_title=metric.label,
                          height=290, margin=dict(t=10))
        with summary:
            display(fig)

    def refresh(*_) -> None:
        """Use only stored results for the selected response and fit."""
        plots.clear_output()
        current = session.run
        fit = current.fi
        if fit is None:
            details.value = "Spike detection changed. Refit FI."
            overview()
            return
        row = current.get_sweep(sweep.value)
        low_pa, high_pa = fit.fi_fit_current_min_pa, fit.fi_fit_current_max_pa
        interval = "—" if low_pa is None or high_pa is None else f"{low_pa:g} to {high_pa:g} pA"
        label = "Fit range" if fit.fi_slope_hz_per_pa is not None else "Selected range"
        details.value = _readout("Recording", [
            ("Rheobase (pA)", fit.observed_rheobase_pa), (label, interval),
            ("Levels", fit.fi_fit_point_count), ("Slope (Hz/pA)", fit.fi_slope_hz_per_pa),
            ("R²", fit.fi_r_squared), ("x-intercept (pA)", fit.fi_x_intercept_pa),
            ("Full-curve decreases", fit.fi_decrease_count),
        ])
        if row.fi:
            step = row.fi
            details.value += _readout(f"Sweep {row.sweep_id}", [
                ("Spikes", step.spike_count), ("Step rate (Hz)", step.frequency_hz),
                ("Latency (s)", step.first_spike_latency_s), ("First (Hz)", step.first_frequency_hz),
                ("Second (Hz)", step.second_frequency_hz), ("Last (Hz)", step.last_frequency_hz),
                ("First / second", step.first_second_frequency_ratio), ("First / last", step.first_last_frequency_ratio),
            ])
        else:
            details.value += "<br>No measured stimulus for this sweep."
        for issue in (*fit.issues, *(row.fi.issues if row.fi else row.issues)):
            details.value += "<br>" + escape(issue.description)
        with plots:
            display(plot_fi(current, sweep_id=sweep.value, show_intercept=extrapolate.value))
            if row.fi:
                display(plot_fi_step(session.recording, current, sweep.value))
        overview()

    def refit(_) -> None:
        """Apply both bounds together or restore the default range."""
        try:
            if bool(low.value.strip()) != bool(high.value.strip()):
                raise ValueError("Enter both bounds or clear both for the default fit.")
            limits = (float(low.value), float(high.value)) if low.value.strip() else None
            session.analyze_fi(FiSettings(**{**settings.model_dump(), "current_range_pa": limits}))
        except ValueError as exc:
            error.value = escape(str(exc))
            return
        error.value = ""
        refresh()

    apply.on_click(refit)
    sweep.observe(refresh, names="value")
    extrapolate.observe(refresh, names="value")
    metric.observe(overview, names="value")
    axis.observe(overview, names="value")
    refresh()
    return w.VBox([w.HBox([sweep, extrapolate]), w.HBox([low, high, apply]), error, details, plots,
                   w.HBox([metric, axis]), summary])
