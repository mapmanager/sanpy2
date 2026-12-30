"""Inspect native detections on one sweep or all sweeps."""

import argparse
from pathlib import Path

from detection_settings import DEFAULT, EXAMPLE, SLOW
from sanpy2.loading import load_recording
from sanpy2.native_analysis.analyzer import analyze
from sanpy2.native_analysis.settings import AnalysisSettings


def main() -> None:
    """Print sweep counts and display the chosen figure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=EXAMPLE)
    view = parser.add_mutually_exclusive_group()
    view.add_argument("--plot", type=int, metavar="SWEEP_ID", help="Default: first sweep")
    view.add_argument("--all", action="store_true", help="Stack all sweeps")
    parser.add_argument("--slow", action="store_true", help="Use the slow upstroke example settings")
    parser.add_argument("--matplotlib", action="store_true", help="Use Matplotlib instead of Plotly")
    parser.add_argument("--window", type=float, nargs=2, metavar=("START", "STOP"),
                        help="Display interval in seconds, without changing analysis")
    args = parser.parse_args()
    params = SLOW if args.slow else DEFAULT
    print(params)
    recording = load_recording(args.path)
    selected = recording.sweeps[0].sweep_id if args.plot is None else args.plot
    traces = {s.sweep_id: s.voltage for s in recording.sweeps}
    if selected not in traces:
        parser.error(f"Unknown sweep ID {selected}")
    run = analyze(recording, AnalysisSettings(detection=params))
    for result in run.sweeps:
        if result.detection_status == "failed":
            parser.error(f"Sweep {result.sweep_id}: {result.issues[0].description}")
        print(f"{args.path.name} sweep {result.sweep_id}: {result.spike_count} spikes")
    spikes = run.get_sweep(selected).spikes

    window = tuple(args.window) if args.window else None
    trace = traces[selected]
    if window is None and not args.matplotlib and trace.time_s.size > 100_000:
        # Keep long single-sweep browser views responsive at full sample resolution.
        center = spikes[0].peak_s if spikes else trace.time_s[0]
        start = max(trace.time_s[0], center - 0.5)
        window = (start, min(start + 2, trace.time_s[-1]))
    if window:
        print(f"Display only: {window[0]:g}–{window[1]:g} s. Use --window START STOP to change.")
    if args.matplotlib:
        import matplotlib.pyplot as plt
        from sanpy2.native_analysis.plotting.matplotlib import plot_run
    else:
        from sanpy2.native_analysis.plotting.plotly import plot_run

    fig = plot_run(recording, run, None if args.all else selected, time_range_s=window)
    if args.all:
        title = f"{args.path.name} · all sweeps · 100 mV per sweep"
    else:
        title = f"{args.path.name} · sweep {selected} · {len(spikes)} spikes"
    if window:
        title += f" · view {window[0]:g}–{window[1]:g} s"
    if args.matplotlib:
        fig.suptitle(title)
        plt.show()
    else:
        fig.update_layout(title=title)
        fig.show(renderer="browser", config={"scrollZoom": True})


if __name__ == "__main__":
    main()
