"""Open CG562 firing curves and selected responses in the browser."""

from pathlib import Path

from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import AnalysisSession
from sanpy2.native_analysis.plotting.plotly import plot_fi, plot_fi_step
from sanpy2.native_analysis.settings import FiSettings


def main() -> None:
    """Edit the recording suffix, sweep and optional bounds to compare fits."""
    folder = Path.home() / "data/nwb/001261-draft/sub-CG562"
    recording = load_recording(next(folder.glob("*obj-mqatfe_icephys.nwb")))
    sweep_id = 14
    session = AnalysisSession(recording)
    session.analyze_spikes()
    run = session.analyze_fi(FiSettings())
    plot_fi(run, sweep_id=sweep_id, show_intercept=True).show()
    plot_fi_step(recording, run, sweep_id).show(config={"scrollZoom": True})


if __name__ == "__main__":
    main()
