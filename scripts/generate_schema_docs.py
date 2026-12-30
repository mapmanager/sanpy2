"""Render SanPy2's Pydantic field documentation as Markdown on stdout."""

from datetime import UTC, datetime
from importlib.metadata import version
from inspect import formatannotation, getdoc
import json
from pathlib import Path
import subprocess
from types import ModuleType

from pydantic import BaseModel

from sanpy2 import discovery, epochs, recording
from sanpy2._provenance import git_commit
from sanpy2.native_analysis import filtering, parameters, settings, issues, models, passive, qc, fi, run
from sanpy2.native_analysis.tables import ROW_MODELS
from sanpy2.exporters import dandiset
from sanpy2.schema import field_info


def _markdown_cell(value: object) -> str:
    if value is None:
        return "—"
    return str(value).replace("\\", "\\\\").replace("|", r"\|").replace("\n", "<br>")


def render_schema_table(model: type[BaseModel]) -> str:
    """Render one schema, including defaults and display metadata."""
    schema = model.model_json_schema()
    properties = schema["properties"]
    lines = [
        f"## {model.__name__}", "", schema.get("description", ""), "",
        "| Field | Default | Units | Axis label | Category | Visible by default | Description | Type |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, field in model.model_fields.items():
        spec = properties[name]
        if field.is_required():
            default = "Required"
        elif field.default_factory is not None:
            default = "Generated at runtime"
        else:
            default = json.dumps(spec["default"], ensure_ascii=False)
        annotation = formatannotation(field.annotation, model.__module__).replace(model.__module__ + ".", "")
        cells = (name, default, spec.get("units"), spec.get("gui_axis_label"),
                 spec.get("gui_category"), spec.get("gui_visible_by_default"), spec.get("description"),
                 f"`{annotation}`")
        lines.append("| " + " | ".join(_markdown_cell(cell) for cell in cells) + " |")
    return "\n".join(lines)


def iter_models(module: ModuleType) -> list[type[BaseModel]]:
    """Find concrete field-bearing Pydantic models defined in a schema module."""
    return [
        cls for cls in vars(module).values()
        if isinstance(cls, type) and issubclass(cls, BaseModel)
        and cls.__module__ == module.__name__ and cls.model_fields and not cls.__name__.startswith("_")
    ]


def _git_metadata() -> str | None:
    """Describe the checkout when Git and repository metadata are available."""
    root = Path(__file__).resolve().parents[1]
    commit = git_commit()
    if commit is None:
        return None
    try:
        changes = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=root, stderr=subprocess.DEVNULL, text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return f"`{commit}`" + (" (working tree has changes)" if changes else "")


if __name__ == "__main__":
    print("# SanPy2 schema reference")
    print(f"\nGenerated from the Pydantic models on {datetime.now(UTC):%Y-%m-%d %H:%M:%S UTC}.")
    print(f"\nSanPy2 package version `{version('sanpy2')}`.")
    git_metadata = _git_metadata()
    if git_metadata is not None:
        print(f"\nGit source {git_metadata}.")
    print("\n## Field metadata\n\n```text")
    print(getdoc(field_info))
    print("```")
    for module in (epochs, recording, filtering, parameters, settings, issues, models,
                   passive, qc, fi, run, discovery, dandiset):
        for model in iter_models(module):
            print(f"\n{render_schema_table(model)}")
    for model in ROW_MODELS.values():
        print(f"\n{render_schema_table(model)}")
