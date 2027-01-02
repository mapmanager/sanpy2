"""Report native spike counts recursively without saving or modifying recordings."""

import argparse
from pathlib import Path
import sys

from detection_settings import ABF_FOLDER, DEFAULT, SLOW
from sanpy2.loading import load_recordings
from sanpy2.native_analysis.detection import detect_spikes


def main() -> int:
    """Analyze all ABF and NWB groups and report failed files separately.

    Returns:
        Nonzero exit status if any file failed.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=ABF_FOLDER)
    parser.add_argument("--slow", action="store_true", help="Use slow settings for every file")
    args = parser.parse_args()
    files = sorted(p for p in args.folder.rglob("*") if p.suffix.lower() in {".abf", ".nwb"} and p.is_file())
    if not files:
        parser.error(f"No ABF or NWB files found in {args.folder}")
    params = SLOW if args.slow else DEFAULT
    print(params)
    failed = sweeps = spikes = 0
    for path in files:
        name = path.relative_to(args.folder)
        try:
            recordings = load_recordings(path)
            counts = [
                (group, sweep.sweep_id, len(detect_spikes(sweep.voltage, params)))
                for group, recording in enumerate(recordings)
                for sweep in recording.sweeps
            ]
        except Exception as exc:
            print(f"{name}: {type(exc).__name__}: {exc}", file=sys.stderr)
            failed += 1
            continue
        total = sum(count for _, _, count in counts)
        print(f"{name}: {len(counts)} sweeps, {total} spikes")
        for group, sweep_id, count in counts:
            prefix = f"group {group}, " if len(recordings) > 1 else ""
            print(f"  {prefix}sweep {sweep_id}: {count} spikes")
        sweeps += len(counts)
        spikes += total
    print(f"{len(files) - failed} files analyzed, {failed} failed, {sweeps} sweeps, {spikes} spikes")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
