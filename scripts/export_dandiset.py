"""Export a folder or saved native collection using a DandisetExportConfig JSON file."""

import argparse
from pathlib import Path

from sanpy2.collection import RecordingCollection, SavedCollection
from sanpy2.exporters.dandiset import DandisetExportConfig, export_dandiset


def main() -> None:
    """Publish locally and return a nonzero exit status for validation findings."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--no-validate", action="store_true", help="Skip DANDI tools. PyNWB still validates files.")
    args = parser.parse_args()
    config = DandisetExportConfig.model_validate_json(args.config.read_bytes())
    collection = (SavedCollection.open(args.source) if (args.source / "sanpy2.json").is_file()
                  else RecordingCollection.from_source(args.source))
    report = export_dandiset(collection, args.output_dir, config, validate=not args.no_validate)
    print(f"Exported {len(report.assets)} NWB assets to {report.output_dir}")
    if report.identifier is None:
        print("Local derivative without an archive identifier.")
    if report.asset_validation_passed is None:
        print("DANDI checks skipped.")
    else:
        print(report.diagnostics)
        print("Draft schema passed:", report.metadata_validation_passed)
        for issue in report.metadata_validation_errors:
            print("Researcher metadata:", issue)
        for issue in report.archive_metadata_errors:
            print("Archive metadata:", issue)
        if not report.asset_validation_passed:
            raise SystemExit("Local DANDI validation failed. Inspect the exported assets.")
        print("Local DANDI asset validation passed.")


if __name__ == "__main__":
    main()
