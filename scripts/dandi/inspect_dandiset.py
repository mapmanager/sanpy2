"""List a local or public DANDI catalog and optionally open one NWB asset."""

import argparse
from pathlib import Path, PurePosixPath

from sanpy2.collection import RecordingCollection
from sanpy2.loaders.dandi import RemoteDandiset

# Edit these defaults to choose a local or remote catalog without arguments.
SOURCE = str(Path.home() / "data/nwb/dandiset_downloads/001261")
ASSET = None
CACHE_ROOT = Path.home() / ".cache" / "sanpy2" / "dandi"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", default=SOURCE,
                        help="Local Dandiset directory or versioned DANDI Archive URL")
    parser.add_argument("asset", nargs="?", default=ASSET, help="Exact Dandiset-relative NWB path to open")
    parser.add_argument("--cache", type=Path, default=CACHE_ROOT, help="Directory for whole NWB downloads")
    args = parser.parse_args()
    recording = None
    if args.source.startswith("https://"):
        remote = RemoteDandiset.from_url(args.source)
        if args.asset:
            print(f"Download cache: {args.cache.expanduser().resolve()}", flush=True)
            cached = remote.download(PurePosixPath(args.asset), args.cache.expanduser())
            status = "hit" if cached.cache_hit else "downloaded"
            print(f"Cache {status}: {cached.local_path}")
            recording = cached.open()
        else:
            for asset in remote.assets:
                print(asset.path)
    else:
        local = RecordingCollection.from_local_dandiset(Path(args.source))
        if args.asset:
            recording = local.read_recording(args.asset)
        else:
            for entry in local.entries:
                print(entry)
    if recording is not None:
        print(recording.source.model_dump_json(indent=2))
        print(f"Sweeps: {len(recording.sweeps)}")
