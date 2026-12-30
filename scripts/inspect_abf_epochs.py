"""Print the SanPy2 epoch table for a selected ABF sweep."""

import argparse

from pyabf import ABF

from sanpy2.loaders.abf import read_epoch_table


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="ABF recording path")
    parser.add_argument("--sweep", type=int, default=0, help="Zero-based sweep index")
    args = parser.parse_args()
    print(read_epoch_table(ABF(args.path), args.sweep).model_dump_json(indent=2))
