"""Build the SanPy2 browser and open a reusable local CG562 collection."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import webbrowser

from sanpy2.analysis.batch import CollectionAnalyzer
from sanpy2.collection import RecordingCollection, SavedCollection

ROOT = Path(__file__).resolve().parents[2]
BROWSER = ROOT.parent / "sanpy2-web"
SOURCE = Path.home() / "data/nwb/001261-draft/sub-CG562"
EXPORT = ROOT / "tmp/native_analysis/cg562-zarr"


def export_collection(source: Path, target: Path) -> None:
    """Publish a complete demo once, preserving subsequent user layout edits.

    Args:
        source: Folder containing the CG562 recordings.
        target: Reusable collection directory.

    Raises:
        RuntimeError: An analysis failed or the demo is incomplete.
    """
    if target.exists():
        try:
            saved = SavedCollection.open(target)
            rows = saved.to_table().rows
            if len(rows) != 3 or any(saved.read_run(row.recording_id) is None for row in rows):
                raise ValueError("Expected three recordings with selected runs")
            if len(saved.get_pooled_tables().file) != 3:
                raise ValueError("Missing pooled results")
        except (OSError, ValueError, KeyError) as exc:
            raise RuntimeError(
                f"Cannot reuse {target}: {exc}. Move the folder aside to preserve "
                "its layouts, then rerun this command to regenerate the export."
            ) from exc
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / "collection"
        catalog = RecordingCollection.from_folder(source)
        reports = [item.report for item in CollectionAnalyzer().analyze(
            catalog, output_dir=staged, waveform_backend="zarr")]
        for report in reports:
            if report.error:
                raise RuntimeError(report.error)
            if report.detection_coverage == "failed":
                raise RuntimeError(f"Spike detection failed for {report.entry}")
        if len(reports) != 3:
            raise RuntimeError(f"Expected three CG562 recordings in {source}")
        staged.rename(target)


def main() -> None:
    """Serve the built site and exported data on loopback until interrupted."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-open", action="store_true", help="Print the URL without launching a browser")
    parser.add_argument("--export-only", action="store_true", help="Prepare the notebook data without starting the browser")
    args = parser.parse_args()
    if not args.export_only and not (BROWSER / "package.json").is_file():
        parser.error(f"Expected the web app at {BROWSER}. Use --export-only to prepare data without it.")
    try:
        export_collection(SOURCE, EXPORT)
    except RuntimeError as exc:
        parser.error(str(exc))
    if args.export_only:
        print(EXPORT)
        return
    subprocess.run(["npm", "run", "build"], cwd=BROWSER, check=True)
    with TemporaryDirectory(dir=EXPORT.parent) as tmp:
        site = Path(tmp)
        for name in ("index.html", "assets"):
            (site / name).symlink_to(BROWSER / "dist" / name)
        (site / "data").symlink_to(EXPORT)
        handler = partial(SimpleHTTPRequestHandler, directory=tmp)
        with ThreadingHTTPServer(("127.0.0.1", 8764), handler) as server:
            url = "http://127.0.0.1:8764/?demo"
            print(f"{EXPORT}\n{url}", flush=True)
            if not args.no_open:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
