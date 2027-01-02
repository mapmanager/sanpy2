"""List collection metadata without opening waveform data."""

import argparse
from pathlib import Path

from sanpy2.collection import RecordingCollection


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Local folder or versioned DANDI URL")
    parser.add_argument("--cache-root", type=Path, help="Cache directory for remote assets")
    parser.add_argument("--max-depth", type=int, default=0, help="Subfolder depth for a local folder")
    args = parser.parse_args()
    collection = RecordingCollection.from_source(
        args.source, cache_root=args.cache_root, max_depth=args.max_depth,
    )
    print(collection)
    table = collection.metadata_table()
    columns = [name for name, spec in table.column_schema.items() if spec.get("gui_visible_by_default", True)]
    print(table.to_dataframe()[columns].to_string(index=False))
