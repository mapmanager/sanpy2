"""Run the public analysis API and optionally append results to a native store."""

import argparse
from pathlib import Path

from sanpy2.native_analysis.analyzer import analyze
from sanpy2.loading import load_recording
from sanpy2.discovery import DEFAULT_WAVEFORM_BACKEND
from sanpy2.native import NativeStore

# Edit these defaults to run without arguments. CLI arguments can override them.
RECORDING_PATH = (
    Path.home() / "data/nwb/dandiset_downloads/001261/sub-CG562"
    / "sub-CG562_ses-Recordings-from-animal-CG562-on-01-Aug-2023_obj-1gadmzr_icephys.nwb"
)
SAVE_PATH = None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=RECORDING_PATH,
                        help="ABF, NWB, or native Zarr store (default: RECORDING_PATH)")
    parser.add_argument("--save", type=Path, default=SAVE_PATH, help="Create a new native store")
    parser.add_argument("--append", action="store_true", help="Append a run to the input store")
    parser.add_argument("--recording-index", type=int, help="Zero-based recording group for multi-electrode NWB")
    parser.add_argument("--waveform-backend", choices=("zarr", "nwb"), default=DEFAULT_WAVEFORM_BACKEND)
    args = parser.parse_args()
    if not args.path.exists():
        parser.error(f"Recording path does not exist: {args.path}. Edit RECORDING_PATH or pass a path.")
    if args.save and args.append:
        parser.error("--save and --append are mutually exclusive")
    source = NativeStore(args.path) if args.path.suffix.lower() == ".zarr" else None
    if args.append and source is None:
        parser.error("--append requires a native Zarr input")
    recording = source.read_recording() if source else load_recording(args.path, recording_index=args.recording_index)
    run = analyze(recording)
    if args.save:
        store = NativeStore(args.save)
        store.create(recording, waveform_backend=args.waveform_backend)
        store.append_run(run)
    elif args.append:
        source.append_run(run)
    print(run.file.model_dump_json(indent=2))
