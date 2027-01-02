"""Inspect raw sweep stability and rerun only the native QC step."""

from html import escape
from typing import TYPE_CHECKING

from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.native_analysis.plotting._qc import COLORS
from sanpy2.native_analysis.qc import QcResult
from sanpy2.native_analysis.settings import QcSettings

if TYPE_CHECKING:
    from ipywidgets import VBox


def qc_browser(session: AnalysisSession, *, sweep_id: int | None = None) -> "VBox":
    """View the baseline of each sweep in a notebook, and change where it is measured.

    Args:
        session: Recording and results to browse, as an
            [AnalysisSession][sanpy2.native_analysis.analyzer.AnalysisSession].
            Measuring again changes the session.
        sweep_id: ID of the sweep to start on. The default is the first sweep.

    Returns:
        The browser. Put it on the last line of a notebook cell to show it.

    Raises:
        KeyError: The recording has no such sweep.
    """
    import ipywidgets as w
    import plotly.graph_objects as go
    from IPython.display import display

    from sanpy2.native_analysis.plotting.plotly import plot_qc

    ids = [s.sweep_id for s in session.recording.sweeps]
    selected = ids[0] if sweep_id is None else sweep_id
    session.run.get_sweep(selected)
    sweep = w.SelectionSlider(options=ids, value=selected, description="Sweep", continuous_update=False)
    view = w.ToggleButtons(options=[("Full sweep", "full"), ("Zoom to pre", "pre"), ("Zoom to post", "post")])
    apply = w.Button(description="Analyze QC", button_style="primary")
    settings = session.run.settings.qc or QcSettings()
    controls = {key: w.FloatText(description=key, value=value, tooltip=QcSettings.model_fields[key].description,
                                 style={"description_width": "130px"})
                for key, value in settings.model_dump().items()}
    options = {}
    for key, field in QcResult.model_fields.items():
        label = field.json_schema_extra and field.json_schema_extra.get("gui_axis_label")
        if label and not key.startswith("post_"):
            options[f"{label} ({field.json_schema_extra['units']})"] = key
    metric = w.Dropdown(description="Summary", options=options, value="pre_rms_mv")
    error, details = w.HTML(), w.HTML()
    waveform, summary = w.Output(), w.Output()

    def overview(*_) -> None:
        """Pair matching pre and post measurements and highlight the selected sweep."""
        summary.clear_output()
        if session.run.settings.qc is None:
            return
        fig = go.Figure()
        key = metric.value
        series = [(side, key.replace("pre_", side + "_")) for side in COLORS] if key.startswith("pre_") else [("Δ", key)]
        for name, field in series:
            values = [getattr(row.qc, field, None) for row in session.run.sweeps]
            fig.add_scatter(x=ids, y=values, name=name, mode="lines+markers", line_color=COLORS.get(name, "#385778"))
        fig.add_vline(x=sweep.value, line_dash="dot", line_color="#506080")
        fig.update_layout(template="plotly_white", height=280, margin=dict(t=15),
                          xaxis_title="Sweep", yaxis_title=metric.label, xaxis_range=[min(ids)-.5, max(ids)+.5])
        with summary:
            display(fig)

    def detail(*_) -> None:
        """Show the selected window, supporting partial or excluded sweeps."""
        waveform.clear_output()
        row = session.run.get_sweep(sweep.value)
        qc = row.qc
        if qc is None:
            issue = session.recording.sweeps[sweep.index].loader_issue
            details.value = escape(issue.description) if issue else "Press Analyze QC to measure the recording."
            return
        lines = [f"Windows selected from {qc.window_source.replace('_', ' ')}."]
        for label, key in options.items():
            keys = (key, key.replace("pre_", "post_")) if key.startswith("pre_") else (key,)
            values = [getattr(qc, k) for k in keys]
            lines.append(label + " " + " / ".join("—" if v is None else f"{v:.4g}" for v in values))
        lines.extend(escape(i.description) for i in qc.issues)
        details.value = "<b>Pre / post</b> · " + " · ".join(lines)
        if view.value != "full" and getattr(qc, f"{view.value}_start_s") is None:
            details.value += "<br>Window unavailable. Select Full sweep."
            return
        with waveform:
            display(plot_qc(session.recording, session.run, sweep.value, view=view.value))

    def remeasure(_) -> None:
        """Validate edits before replacing the current QC snapshot."""
        try:
            session.analyze_qc(QcSettings(**{k: widget.value for k, widget in controls.items()}))
        except ValueError as exc:
            error.value = escape(str(exc))
            return
        error.value = ""
        detail()
        overview()

    apply.on_click(remeasure)
    sweep.observe(detail, names="value")
    sweep.observe(overview, names="value")
    metric.observe(overview, names="value")
    view.observe(detail, names="value")
    detail()
    overview()
    panel = w.Box(list(controls.values()), layout=w.Layout(display="flex", flex_flow="row wrap"))
    return w.VBox([w.HBox([sweep, apply]), view, panel, error, details, waveform, metric, summary])
