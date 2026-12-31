"""Exercise lazy selection and analysis retention using two local recording paths."""

import argparse
from pathlib import Path

from sanpy2.collection import RecordingCollection
from sanpy2.collection_session import CollectionSession
from sanpy2.native_analysis.settings import SealTestSettings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs=2, type=Path)
    args = parser.parse_args()
    session = CollectionSession(RecordingCollection.from_paths(args.paths), cache_limit=1)
    first, second = (row.item_id for row in session.catalog().rows)
    active = session.open_recording(first)
    active.update_metadata(condition="example")
    active.analyze_passive(SealTestSettings())
    run = active.analyze_firing()
    del active
    session.open_recording(second).analyze_firing()
    restored = session.open_recording(first)
    if restored.recording.metadata.condition != "example":
        raise RuntimeError("Annotation lost on eviction")
    if restored.run is not run:
        raise RuntimeError("Analysis lost on eviction")
    print(session.catalog().to_dataframe()[["item_id", "filename", "sweep_count", "detection_coverage"]])
    for name in session.pooled_table_names:
        print(name, len(session.get_pooled_table(name).data), "rows")
