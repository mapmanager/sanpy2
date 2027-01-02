"""Write documentation tables from the source code while the site is built.

A page asks for a table with an HTML comment on its own line. The build replaces
it with the class docstring and a table, so the site always matches the code.

    <!-- generated: settings FiSettings -->
    <!-- generated: issues -->
    <!-- generated: fields sanpy2.recording.ExperimentalMetadata -->
    <!-- generated: schema sanpy2.epochs -->
"""

from collections.abc import Iterable
from importlib import import_module
from inspect import formatannotation, getdoc
import json
import re

from pydantic import BaseModel
from pydantic.fields import FieldInfo

from sanpy2.native_analysis import settings
from sanpy2.native_analysis.issues import IssueCode, issue_table

# Headings such as "Args:" that only the Python reference knows how to show.
GOOGLE_SECTION = re.compile(r"^(?:Args|Attributes|Returns|Raises|Note):$", re.MULTILINE)

MARKER = re.compile(r"^<!-- generated: (.+?) -->$", re.MULTILINE)


def markdown_table(header: Iterable[str], rows: Iterable[Iterable[object]]) -> str:
    """Return a Markdown table, showing a dash for None."""
    def line(cells: Iterable[object]) -> str:
        text = ("—" if cell is None else str(cell) for cell in cells)
        return "| " + " | ".join(t.replace("\\", "\\\\").replace("|", r"\|").replace("\n", "<br>") for t in text) + " |"

    header = list(header)
    return "\n".join([line(header), line(["---"] * len(header)), *map(line, rows)])


def _type_name(annotation: object, module: str | None = None) -> str:
    """Return a type as code, with "or" because a table cell cannot show a vertical bar in code."""
    name = formatannotation(annotation, module).replace(f"{module}.", "")
    return " or ".join(f"`{part}`" for part in name.split(" | ")) if "[" not in name else f"`{name.replace(' | ', ' or ')}`"


def _setting_default(field: FieldInfo) -> str:
    if field.is_required():
        return "Required"
    return f"{field.default_factory.__name__}()" if field.default_factory is not None else str(field.default)


def settings_section(name: str) -> str:
    """Return the docstring and defaults of one settings class.

    Args:
        name: Class available in sanpy2.native_analysis.settings.

    Returns:
        Markdown without the fields inherited from a parent class, which
        have a section of their own.
    """
    model = getattr(settings, name)
    specs = model.model_json_schema()["properties"]
    rows = [(f"`{key}`", _setting_default(field), specs[key]["units"], field.description)
            for key, field in model.model_fields.items() if key not in model.__base__.model_fields]
    return f"{getdoc(model)}\n\n" + markdown_table(("Parameter", "Default", "Units", "Description"), rows)


def issues_section() -> str:
    """Return the purpose and definitions of the issue codes."""
    frame = issue_table()
    rows = ((f"`{code}`", *rest) for code, *rest in frame.itertuples(index=False, name=None))
    header = (column.replace("_", " ").capitalize() for column in frame.columns)
    return f"{getdoc(IssueCode)}\n\n" + markdown_table(header, rows)


def fields_section(path: str) -> str:
    """Return the fields of one Pydantic model, to show below its docstring.

    Args:
        path: Full name of the class.
    """
    module, _, name = path.rpartition(".")
    model = getattr(import_module(module), name)
    rows = ((f"`{key}`", _type_name(field.annotation, module).removesuffix(" or `None`"),
             _setting_default(field), field.description) for key, field in model.model_fields.items())
    return markdown_table(("Field", "Type", "Default", "Description"), rows)


def _schema_default(field: FieldInfo, spec: dict) -> str:
    if field.is_required():
        return "Required"
    if field.default_factory is not None:
        return "Generated at runtime"
    return json.dumps(spec["default"], ensure_ascii=False)


def schema_section(module_name: str) -> str:
    """Return every public Pydantic model defined in a module, with its docstring.

    Args:
        module_name: Full module name.

    Returns:
        One heading, description and table for each model.
    """
    sections = []
    for model in vars(import_module(module_name)).values():
        if not (isinstance(model, type) and issubclass(model, BaseModel) and model.__module__ == module_name
                and model.model_fields and not model.__name__.startswith("_")):
            continue
        schema = model.model_json_schema()
        rows = []
        for name, field in model.model_fields.items():
            spec = schema["properties"][name]
            rows.append((name, _schema_default(field, spec), spec.get("units"), spec.get("description"),
                         _type_name(field.annotation, model.__module__), spec.get("gui_category"), spec.get("gui_axis_label"),
                         spec.get("gui_visible_by_default")))
        header = ("Field", "Default", "Units", "Description", "Type", "Category", "Axis label", "Visible by default")
        purpose = GOOGLE_SECTION.split(schema.get("description", ""))[0].strip()
        sections.append(f"### {model.__name__}\n\n{purpose}\n\n{markdown_table(header, rows)}")
    return "\n\n".join(sections)


def insert_tables(markdown: str) -> str:
    """Replace each marker in a page with its generated content.

    Raises:
        KeyError: Unknown kind of table.
    """
    kinds = {"settings": settings_section, "issues": issues_section, "fields": fields_section, "schema": schema_section}

    def section(match: re.Match[str]) -> str:
        kind, *names = match[1].split()
        return kinds[kind](*names)

    return MARKER.sub(section, markdown)
