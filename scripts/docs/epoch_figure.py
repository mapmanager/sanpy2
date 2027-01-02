"""Draw the example recording on the Epochs page of the documentation.

The voltage is simulated. The epochs are not drawn by hand: SanPy2 finds them
from the command current, as it does when it opens a file.

    uv run --extra gui python scripts/docs/epoch_figure.py
"""

from pathlib import Path

import numpy as np

from sanpy2.analysis.epoch_inference import infer_epoch_roles
from sanpy2.recording import Recording, SourceProvenance, Sweep, Trace

OUTPUT = Path(__file__).resolve().parents[2] / "docs/images/epoch-roles.svg"
RATE_HZ = 10_000
SEAL_TEST_S, SEAL_TEST_PA = (0.15, 0.3), -50.0
STIM_S, STIM_PA = (0.45, 0.88), (-100.0, 120.0)

INK, MUTED = "#1f1f1f", "#8a8a8a"
ROLE_COLORS = {"baseline": "#d9d9d9", "seal_test": "#f47230", "stim": "#257de0"}


def _simulate_voltage(current_pa: np.ndarray) -> np.ndarray:
    """Charge a simple membrane, and draw a spike each time it reaches threshold."""
    rest_mv, resistance_gohm, tau_s, threshold_mv = -70.0, 0.2, 0.015, -50.0
    spike_mv = np.interp(np.arange(40) / RATE_HZ, [0, 0.0006, 0.0018, 0.0039], [threshold_mv, 30, -68, -66])
    voltage = np.empty(len(current_pa))
    level, index = rest_mv, 0
    while index < len(voltage):
        level += (rest_mv + resistance_gohm * current_pa[index] - level) / (tau_s * RATE_HZ)
        if level >= threshold_mv:
            part = spike_mv[:len(voltage) - index]
            voltage[index:index + len(part)] = part
            level, index = spike_mv[-1], index + len(part)
        else:
            voltage[index] = level
            index += 1
    return voltage


def example_recording() -> Recording:
    """Create two sweeps with the same seal_test and a different stim.

    Returns:
        The recording, with the epochs that SanPy2 found in its current.
    """
    time = np.arange(RATE_HZ) / RATE_HZ
    sweeps = []
    for sweep_id, stim_pa in enumerate(STIM_PA):
        current = np.zeros(len(time))
        for (start, stop), level in ((SEAL_TEST_S, SEAL_TEST_PA), (STIM_S, stim_pa)):
            current[(time >= start) & (time < stop)] = level
        sweeps.append(Sweep(sweep_id, Trace(time, _simulate_voltage(current)), Trace(time, current)))
    source = SourceProvenance(locator="synthetic:epochs", format="synthetic", loader_version="1")
    return infer_epoch_roles(Recording(source, tuple(sweeps)))


def draw(recording: Recording, path: Path) -> None:
    """Draw each sweep's voltage above its current, with a box around every epoch.

    Args:
        recording: Recording from example_recording().
        path: SVG file to write.
    """
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    plt.rcParams.update({"font.size": 10, "svg.hashsalt": "sanpy2", "svg.fonttype": "path"})
    fig, axes = plt.subplots(4, 1, sharex=True, figsize=(8, 6.4), height_ratios=[3, 1.1, 3, 1.1],
                             layout="constrained")
    for sweep, (top, bottom) in zip(recording.sweeps, axes.reshape(2, 2)):
        for axis, trace, unit in ((top, sweep.voltage, "Vm (mV)"), (bottom, sweep.current, "Current (pA)")):
            for epoch in sweep.epochs.epochs:
                color = ROLE_COLORS[epoch.role.value]
                axis.axvspan(epoch.start_s, epoch.stop_s, facecolor=color, alpha=0.22, linewidth=0)
                axis.axvspan(epoch.start_s, epoch.stop_s, fill=False, edgecolor=MUTED, linewidth=0.8)
            axis.plot(trace.time_s, trace.values, color=INK, linewidth=1.3)
            axis.set_ylabel(unit)
            axis.spines[["top", "right"]].set_visible(False)
        top.set_ylim(-100, 45)
        bottom.set_ylim(-130, 150)
        top.set_title(f"Sweep {sweep.sweep_id}", loc="left", fontweight="bold", pad=20)
        for epoch in sweep.epochs.epochs:
            top.annotate(epoch.role.value, ((epoch.start_s + epoch.stop_s) / 2, 1), xytext=(0, 5),
                         xycoords=("data", "axes fraction"), textcoords="offset points", ha="center", color=INK,
                         fontweight="normal" if epoch.role.value == "baseline" else "bold")
    axes[-1].set_xlim(0, 1)
    axes[-1].set_xlabel("Time (s)")
    fig.align_ylabels(axes)
    fig.savefig(path, facecolor="white", metadata={"Date": None})
    plt.close(fig)


if __name__ == "__main__":
    OUTPUT.parent.mkdir(exist_ok=True)
    draw(example_recording(), OUTPUT)
    print(f"Wrote {OUTPUT}")
