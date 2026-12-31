"""Add a per-file table to an analyzed collection and print it.

This changes the collection on disk. Use a copy to try it out.
"""

import argparse
from pathlib import Path

from sanpy2.collection import SavedCollection
from sanpy2.schema import Model, field_info


class ExampleRow(Model):
    """Define only the new column. SanPy2 adds metadata, filename and IDs."""

    spikes_per_sweep: float | None = field_info("Spike count divided by sweep count.", "Example", default=None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collection", type=Path, help="Saved, analyzed collection")
    args = parser.parse_args()
    saved = SavedCollection.open(args.collection)

    # Derive one value per file from an existing table. Skip files without a spike count.
    table = saved.get_pooled_tables().file.dropna(subset="spike_count")
    rows = {row.recording_id: ExampleRow(spikes_per_sweep=row.spike_count / row.sweep_count)
            for row in table.itertuples()}

    saved.save_file_table("example", ExampleRow, rows)
    print(saved.get_file_table("example", ExampleRow)[["item_id", "filename", "spikes_per_sweep"]].to_string(index=False))
