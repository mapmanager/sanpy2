"""Generate a three-recording collection from Dandiset 001261 for viewer checks.

Downloads about 12 MB from the DANDI Archive on first use. The choice of
recordings is fixed, so every run produces the same spikes and sweeps. Each
recording has spikes and seal-test epochs.

    uv run --locked python scripts/native_analysis/generate_sample.py
"""

import argparse
from dataclasses import replace
from pathlib import Path, PurePosixPath
import sys

from generate_001261 import EXPORT, generate
from sanpy2.collection import RecordingCollection
from sanpy2.loaders.dandi import RemoteDandiset
from sanpy2.native_analysis.run import AnalysisRun

DANDISET = "DANDI:001261/0.250917.2023"
CACHE = EXPORT.parents[1] / "dandi"
SAMPLES = Path(__file__).resolve().parents[2] / "samples"
RECORDINGS = frozenset(map(PurePosixPath, (
    "sub-CG406/sub-CG406_ses-Recordings-from-animal-CG406-on-22-Jun-2022_obj-mnrxih_icephys.nwb",
    "sub-CG543/sub-CG543_ses-Recordings-from-animal-CG543-on-05-Jul-2023_icephys.nwb",
    "sub-M#15-A11E083/sub-M#15-A11E083_ses-Recordings-from-animal-M#15-A11E083-on-06-Sep-2022_obj-ystpub_icephys.nwb",
)))


def select_recordings(remote: RemoteDandiset) -> RemoteDandiset:
    """Keep only the sample recordings of a full Dandiset listing.

    Raises:
        ValueError: A sample recording is missing from the listing.
    """
    assets = tuple(asset for asset in remote.assets if asset.path in RECORDINGS)
    if len(assets) != len(RECORDINGS):
        raise ValueError(f"Expected {len(RECORDINGS)} sample recordings, found {len(assets)}")
    return replace(remote, assets=assets)


def covers_sample(run: AnalysisRun) -> bool:
    """Return whether a run has detected spikes and a measured seal test."""
    return any(sweep.spike_count for sweep in run.sweeps) and any(
        sweep.seal_test is not None for sweep in run.sweeps)


def main() -> None:
    """Write the sample to the git-ignored samples folder."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zarr", action="store_true", help="store waveforms as Zarr arrays instead of NWB")
    zarr = parser.parse_args().zarr
    target = SAMPLES / ("001261-sample-zarr" if zarr else "001261-sample")
    if target.exists():
        sys.exit(f"{target} already exists. Delete it to generate a new sample.")
    remote = select_recordings(RemoteDandiset.from_url(DANDISET))
    catalog = RecordingCollection.from_dandiset(remote, CACHE)
    results = generate(catalog, target, len(RECORDINGS), workers=3, waveform_backend="zarr" if zarr else "nwb")
    incomplete = [item.entry for item in results if item.run is not None and not covers_sample(item.run)]
    if incomplete:
        sys.exit(f"Sample recordings without spikes or a seal test: {incomplete}")


if __name__ == "__main__":
    main()
