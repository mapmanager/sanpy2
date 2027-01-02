"""Discover local recordings, then open and inspect each one.

Edit FOLDER and MAX_DEPTH below and run this file from your SanPy2 checkout.
The collection first lists the names of the files without opening them.
"""

from pathlib import Path

from sanpy2.collection import RecordingCollection

# FOLDER = Path.home() / "data/nwb/dandiset_downloads/001261/sub-CG562"
# MAX_DEPTH = 0  # 0 = this folder only. 1 also searches its immediate subfolders.

FOLDER = Path.home() / "data/nwb/dandiset_downloads/001261"
MAX_DEPTH = 1  # 0 = this folder only. 1 also searches its immediate subfolders.


def inspect_folder(folder: Path, max_depth: int) -> None:
    """Print recording and sweep metadata for a local folder collection."""
    collection = RecordingCollection.from_folder(folder, max_depth=max_depth)
    print(f"{len(collection.filenames)} recording file(s) in {collection.root}")

    for filename in collection.filenames:
        print(f"\n{filename}")
        try:
            recording = collection.read_recording(filename)
        except (RuntimeError, ValueError) as exc:
            print(f"  Could not open: {exc}")
            continue
        print(f"  Source: {recording.source.locator}")
        print(f"  Format: {recording.source.format} | Sweeps: {len(recording.sweeps)}")

        # Each sweep exposes its own time axis, voltage samples, and epoch table.
        for sweep in recording.sweeps:
            print(
                f"  Sweep {sweep.sweep_id}: {sweep.voltage.values.size} voltage samples, "
                f"{len(sweep.epochs.epochs)} epochs"
            )


if __name__ == "__main__":
    inspect_folder(FOLDER, MAX_DEPTH)
