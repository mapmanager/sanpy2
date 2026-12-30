"""Browse a native session with optional Jupyter widgets and Plotly."""

from html import escape
from typing import TYPE_CHECKING

from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.native_analysis.passive import PassiveResult
from sanpy2.native_analysis.plotting._passive import display_epoch
from sanpy2.native_analysis.settings import PassiveSettings, passive_slot

if TYPE_CHECKING:
    from ipywidgets import VBox


def _value(pulse: PassiveResult | None, name: str) -> float | None:
    """Convert tau to milliseconds for both the readout and summary only."""
    value = getattr(pulse, name) if pulse else None
    return value * 1000 if name == "tau_s" and value is not None else value


def passive_browser(session: AnalysisSession, *, sweep_id: int | None = None, residuals: bool = False) -> "VBox":
    """Inspect pulse fits and rerun one role without changing spike settings.

    Args:
        session: Mutable session shared with notebook code. Detect spikes
            before requesting stimulus responses. Existing runs display directly.

        sweep_id: Initial source sweep ID, defaulting to the first sweep.
        residuals: Initially show fit residuals when available.

    Returns:
        Widget with role and sweep selectors, measurement controls, diagnostic
        text, an interactive waveform and a selectable across-sweep summary.
        Analysis settings take effect only when Analyze role is pressed.

    Raises:
        KeyError: Unknown initial sweep ID.
    """
    import pandas as pd
    import ipywidgets as w
    import plotly.graph_objects as go
    from IPython.display import display

    from sanpy2.native_analysis.plotting.plotly import plot_passive

    role = w.Dropdown(options=["seal_test", "stim"], description="Role")
    if sweep_id is not None:
        session.run.get_sweep(sweep_id)
    ids = [s.sweep_id for s in session.recording.sweeps]
    sweep = w.SelectionSlider(options=ids, value=ids[0] if sweep_id is None else sweep_id,
                              description="Sweep", continuous_update=False)
    residual = w.Checkbox(value=residuals, description="Show fit residuals", indent=False)
    zoom = w.ToggleButton(description="Zoom to fit", tooltip="Toggle the fitted interval on all time axes")
    epochs = session.recording.epoch_table().set_index(["sweep_id", "epoch_id"])
    labels = {"baseline_mv": "Baseline (mV)", "resting_mv": "Resting (mV)",
              "steady_mv": "Steady (mV)", "tau_fit_asymptote_mv": "Fit asymptote (mV)",
              "input_resistance_mohm": "Input resistance (MΩ)", "tau_s": "Tau (ms)",
              "tau_fit_rmse_mv": "Fit RMSE (mV)", "sag_mv": "Sag (mV)", "sag_ratio": "Sag ratio"}
    metric = w.Dropdown(options=[(label, key) for key, label in labels.items()],
                        value="input_resistance_mohm", description="Summary")
    button = w.Button(description="Analyze role", button_style="primary")
    message, measurements = w.HTML(), w.HTML()
    waveform, summary = w.Output(), w.Output()
    controls = {}
    for name, field in PassiveSettings.model_json_schema()["properties"].items():
        if name == "role":
            continue
        if "enum" in field:
            widget = w.Dropdown(options=field["enum"])
        elif "anyOf" in field:
            widget = w.Text(placeholder="Automatic")
        else:
            widget = w.IntText() if field["type"] == "integer" else w.FloatText()
        widget.description = name
        widget.style.description_width = "150px"
        widget.tooltip = field["description"]
        controls[name] = widget

    def selected_slot() -> str:
        """Use the same role mapping as the analyzer."""
        return passive_slot(role.value)

    def detail(*_) -> None:
        """Show only the selected sweep using the applied settings."""
        waveform.clear_output(wait=False)
        source = session.recording.sweeps[sweep.index]
        run = session.run
        result = run.get_sweep(sweep.value)
        pulse = getattr(result, selected_slot())
        zoom.disabled = pulse is None or pulse.tau_s is None
        if issue := source.loader_issue:
            measurements.value = f"<b>Sweep {sweep.value} excluded</b> — {escape(issue.description)}"
            return
        epoch = display_epoch(source, run, role.value)
        if epoch is None:
            reason = "No epoch with this role" if not source.epochs.by_role(role.value) else "Select a unique pulse onset"
            measurements.value = f"<b>{role.value} · sweep {sweep.value}</b> — {reason}."
            return
        change = epochs.at[(sweep.value, epoch.epoch_id), "delta_current_pa"]
        delta = f"{float(change):g} pA" if not pd.isna(change) else "unknown"
        heading = (f"<b>{role.value} · sweep {sweep.value} · epoch {epoch.epoch_id}</b> &nbsp; "
                   f"{epoch.start_s:g}–{epoch.stop_s:g} s &nbsp; ΔI <b>{delta}</b>")
        if pulse is None:
            if role.value == "stim" and result.detection_status == "failed":
                reason = "Spike detection failed. Stimulus eligibility is unknown."
            elif role.value == "stim" and result.spikes is None:
                reason = "Run session.analyze_spikes() before analyzing stimuli."
            elif role.value == "stim" and any(s.epoch_id == epoch.epoch_id for s in result.spikes):
                reason = "Spike detected in this stimulus. Showing the raw response."
            else:
                reason = "No measurement yet. Press Analyze role."
            measurements.value = heading + "<br>" + reason
        else:
            cells = []
            for key, label in labels.items():
                value = _value(pulse, key)
                text = "—" if value is None else f"{value:.5g}"
                cells.append(f'<div title="{key}">{label}<br><b>{text}</b></div>')
            grid = '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;margin:8px 0">'
            notes = "<br>".join(escape(f"{i.severity.title()} · {i.description}") for i in pulse.issues)
            measurements.value = heading + grid + "".join(cells) + "</div>" + notes
        fig = plot_passive(session.recording, run, sweep.value, role.value, residuals=residual.value)
        if zoom.value and not zoom.disabled:
            fig.update_xaxes(range=[pulse.tau_fit_start_s, pulse.tau_fit_stop_s])
        with waveform:
            display(fig)

    def overview(*_) -> None:
        """Plot the selected measurement against actual sweep IDs."""
        summary.clear_output(wait=False)
        rows = [getattr(s, selected_slot()) for s in session.run.sweeps]
        if not any(rows):
            return
        values = [_value(p, metric.value) for p in rows]
        fig = go.Figure(go.Scatter(x=list(sweep.options), y=values, mode="lines+markers"))
        fig.add_vline(x=sweep.value, line_color="#b74d10", line_dash="dot")
        if values[sweep.index] is not None:
            fig.add_scatter(x=[sweep.value], y=[values[sweep.index]], mode="markers",
                            marker=dict(color="#b74d10", size=12))
        fig.update_layout(template="plotly_white", height=270, showlegend=False,
                          xaxis_title="Sweep", yaxis_title=labels[metric.value],
                          margin=dict(t=18, b=45), xaxis_range=[min(ids) - .5, max(ids) + .5])
        with summary:
            display(fig)

    def refresh(*_) -> None:
        """Restore controls from the selected snapshot when switching roles."""
        message.value = ""
        settings = getattr(session.run.settings, selected_slot()) or PassiveSettings(role=role.value)
        for key, widget in controls.items():
            value = getattr(settings, key)
            widget.value = ("" if value is None else str(value)) if isinstance(widget, w.Text) else value
        detail()
        overview()

    def apply_settings(*_) -> None:
        """Validate the complete request before replacing the session snapshot."""
        try:
            values = {k: None if v.value == "" else v.value for k, v in controls.items()}
            session.analyze_passive(PassiveSettings(role=role.value, **values))
        except ValueError as exc:
            message.value = escape(str(exc))
            return
        refresh()

    button.on_click(apply_settings)
    role.observe(refresh, names="value")
    sweep.observe(detail, names="value")
    sweep.observe(overview, names="value")
    zoom.observe(detail, names="value")
    residual.observe(detail, names="value")
    metric.observe(overview, names="value")
    panel = w.Box(list(controls.values()), layout=w.Layout(display="flex", flex_flow="row wrap"))
    refresh()
    return w.VBox([w.Box([role, sweep, button, residual, zoom], layout=w.Layout(display="flex", flex_flow="row wrap")), panel, message, measurements, waveform, metric, summary])
