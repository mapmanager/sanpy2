"""Display collection metadata and open selected recordings on demand."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import TYPE_CHECKING

from sanpy2.collection import RecordingCollection
from sanpy2.gui.sweep_viewer import sweep_browser

if TYPE_CHECKING:
    from ipywidgets import VBox


def collection_browser(collection: RecordingCollection) -> VBox:
    """Choose a recording from a collection and view its sweeps in a notebook.

    A recording from a remote Dandiset is downloaded when you open it.

    Args:
        collection: Recordings to browse, as a
            [RecordingCollection][sanpy2.collection.RecordingCollection].

    Returns:
        The browser. Put it on the last line of a notebook cell to show it.
    """
    import ipywidgets as widgets

    table = collection.metadata_table()
    columns = [(name, spec) for name, spec in table.column_schema.items()
               if spec.get("gui_visible_by_default", True) and any(getattr(row, name) is not None for row in table.rows)]
    page_size = 10
    page = widgets.BoundedIntText(value=1, min=1, max=max(1, (len(table.rows) + page_size - 1) // page_size),
                                  description="Page")
    grid = widgets.GridBox(layout=widgets.Layout(
        grid_template_columns=f"6em minmax(18em, 3fr) repeat({len(columns) - 1}, minmax(7em, 1fr))",
        overflow="auto",
    ))
    open_button = widgets.Button(description="Open recording", disabled=True)
    status = widgets.Label(value="Select a row to open." if table.rows else "No recordings found.")
    groups_panel = widgets.VBox()
    plot = widgets.VBox()
    selection = None

    def select(source: str) -> None:
        nonlocal selection
        selection = Path(source)
        open_button.disabled = False
        groups_panel.children = ()
        status.value = f"Selected: {source}"

    def render_page() -> None:
        cells = [widgets.HTML(value="<b>Select</b>")]
        for name, spec in columns:
            label = spec.get("title", name)
            if spec.get("units"):
                label += f" ({spec['units']})"
            cells.append(widgets.HTML(
                value=f'<b title="{escape(spec.get("description", ""))}">{escape(label)}</b>'
            ))
        first = (page.value - 1) * page_size
        for row in table.rows[first:first + page_size]:
            button = widgets.Button(description="Select")
            button.on_click(lambda _, row=row: select(row.source))
            cells.append(button)
            for name, _ in columns:
                value = getattr(row, name)
                cells.append(widgets.HTML(value=escape(str(value)) if value is not None else "—"))
        grid.children = tuple(cells)

    def open_selected(_) -> None:
        if selection is None:
            return
        open_button.disabled = True
        groups_panel.children = ()
        status.value = "Opening recording…"
        try:
            groups = collection.open_groups(selection)
            if len(groups) == 1:
                plot.children = (sweep_browser(groups[0]),)
                status.value = str(groups[0])
            else:
                picker = widgets.Dropdown(
                    options=[("Choose an electrode", None), *[
                        (f"Group {index}: {group.to_row().electrode_id or 'unknown electrode'}", index)
                        for index, group in enumerate(groups)
                    ]],
                    description="Electrode",
                )

                def show_group(change) -> None:
                    if change.new is not None:
                        recording = groups[change.new]
                        plot.children = (sweep_browser(recording),)
                        status.value = str(recording)

                picker.observe(show_group, names="value")
                groups_panel.children = (picker,)
                status.value = "Choose an electrode to view its sweeps."
        except (RuntimeError, ValueError, KeyError) as exc:
            status.value = str(exc)
        finally:
            open_button.disabled = False

    page.observe(lambda _: render_page(), names="value")
    open_button.on_click(open_selected)
    render_page()
    return widgets.VBox([page, grid, open_button, status, groups_panel, plot])
