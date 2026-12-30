"""Open the raw voltage QC overview for CG562 or edit the example below."""

from pathlib import Path

from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.native_analysis.plotting.plotly import plot_qc
from sanpy2.native_analysis.settings import QcSettings


def main() -> None:
    """Measure all sweeps and open a selected sweep in the browser."""
    folder = Path.home() / "data/nwb/001261-draft/sub-CG562"
    recording = load_recording(next(folder.glob("*obj-mqatfe_icephys.nwb")))
    session = AnalysisSession(recording)
    run = session.analyze_qc(QcSettings())
    plot_qc(recording, run, sweep_id=14, view="post").show(config={"scrollZoom": True})


if __name__ == "__main__":
    main()
