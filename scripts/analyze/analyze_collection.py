r"""Analyze a folder and optionally save a browsable collection.

Example from the SanPy2 repository root:

    uv run --locked python scripts/analyze/analyze_collection.py \
        "$HOME/data/nwb/001261-draft/sub-CG562" \
        --workers 1 \
        --output-dir "tmp/exports/cg562-nwb"
"""

import argparse
import json
from pathlib import Path

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.native_analysis.settings import AnalysisSettings
from sanpy2.collection import RecordingCollection
from sanpy2.discovery import DEFAULT_WAVEFORM_BACKEND

ROOT = Path.home() / "data/nwb/001261-draft/sub-CG562"
WORKERS = 1
MAX_DEPTH = 0

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", nargs="?", type=Path, default=ROOT)
    parser.add_argument("--workers", type=int, default=WORKERS)
    parser.add_argument("--max-depth", type=int, default=MAX_DEPTH)
    parser.add_argument("--output-dir", type=Path, help="New directory for Zarr stores and batch_report.csv")
    parser.add_argument("--waveform-backend", choices=("zarr", "nwb"), default=DEFAULT_WAVEFORM_BACKEND)
    parser.add_argument("--no-passive", action="store_true", help="Skip both passive measurements")
    args = parser.parse_args()
    collection = RecordingCollection.from_folder(args.root, max_depth=args.max_depth)
    for item in CollectionAnalyzer().analyze(
        collection, settings=AnalysisSettings.all_steps(passive=not args.no_passive),
        workers=args.workers, output_dir=args.output_dir, waveform_backend=args.waveform_backend,
    ):
        report = item.report
        result = {"entry": item.entry.as_posix(), "batch_status": report.batch_status,
                  "detection_coverage": report.detection_coverage}
        if item.group_index is not None:
            result["group_index"] = item.group_index
        if item.output_path is not None:
            result["output_path"] = str(item.output_path)
        if item.run is not None:
            result["summary"] = item.run.file.model_dump(mode="json")
        if report.error:
            result["error"] = report.error
        print(json.dumps(result), flush=True)
