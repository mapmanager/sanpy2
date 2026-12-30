"""Generate documentation from native runtime reference tables."""

from pathlib import Path

import pandas as pd


def write_reference(path: Path, frame: pd.DataFrame) -> None:
    """Write a Markdown table without an optional formatting dependency.

    Args:
        path: Destination Markdown file.
        frame: Scalar reference rows in display order.
    """
    rows = [frame.columns, ["---"] * len(frame.columns), *frame.itertuples(index=False, name=None)]
    lines = ["| " + " | ".join(str(v).replace("|", r"\|").replace("\n", " ") for v in row) + " |" for row in rows]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
