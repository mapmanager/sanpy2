"""Download and verify a complete published Dandiset. Rerun to resume."""

import argparse
from pathlib import Path

from sanpy2.loaders.dandi import RemoteDandiset
from sanpy2.logging import configure_logging


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Versioned DANDI Archive URL")
    parser.add_argument("data_dir", type=Path, help="Parent of the new Dandiset directory")
    args = parser.parse_args()
    configure_logging()
    result = RemoteDandiset.from_url(args.url).download_all(args.data_dir)
    print(f"{result.root}: {result.downloaded} downloaded, {result.reused} reused")
