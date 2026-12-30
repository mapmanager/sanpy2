"""Load current-clamp recordings through format-neutral entry points."""

from pathlib import Path

from sanpy2.analysis.epoch_inference import infer_epoch_roles
from sanpy2.collection import LoaderRegistry
from sanpy2.recording import Recording


def load_recording(
    path: str | Path, *, recording_index: int | None = None, infer_epochs: bool = True,
) -> Recording:
    """Load one recording from a local ABF or NWB file.

    Args:
        path: Source file path.
        recording_index: Zero-based group index, in the order returned by
            load_recordings. Required when the file has multiple groups.
        infer_epochs: Infer shared pulse roles from imported epochs or the
            calibrated command. Disable to keep the loader's epoch table.

    Returns:
        The selected recording.

    Raises:
        ValueError: If group selection is required or the index is out of range.
    """
    recordings = LoaderRegistry().open_recordings(Path(path))
    if recording_index is None:
        if len(recordings) != 1:
            raise ValueError(
                f"File contains {len(recordings)} recording groups; pass recording_index "
                "or use load_recordings()"
            )
        recording_index = 0
    if not 0 <= recording_index < len(recordings):
        raise ValueError(
            f"recording_index {recording_index} is out of range for {len(recordings)} recording groups"
        )
    recording = recordings[recording_index]
    return infer_epoch_roles(recording) if infer_epochs else recording


def load_recordings(path: str | Path, *, infer_epochs: bool = True) -> tuple[Recording, ...]:
    """Load all recording groups from a local ABF or NWB file.

    Args:
        path: Source file path.
        infer_epochs: Infer shared pulse roles independently for each group.

    Returns:
        Recording groups in loader order, with one group for ABF.
    """
    recordings = LoaderRegistry().open_recordings(Path(path))
    return tuple(map(infer_epoch_roles, recordings)) if infer_epochs else recordings
