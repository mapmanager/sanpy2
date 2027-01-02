"""Load current-clamp recordings through format-neutral entry points."""

from pathlib import Path

from sanpy2.analysis.epoch_inference import infer_epoch_roles
from sanpy2.collection import LoaderRegistry
from sanpy2.recording import Recording


def load_recording(
    path: str | Path, *, recording_index: int | None = None, infer_epochs: bool = True,
) -> Recording:
    """Open one ABF or NWB file.

    ```python
    recording = load_recording("my-recording.abf")
    ```

    Args:
        path: ABF or NWB file to open.
        recording_index: Which recording to open when an NWB file contains
            several, one for each electrode. The first is 0.
        infer_epochs: Whether to identify the baseline, seal test and stimulus
            in each sweep from the command current. The default is True. Use
            False to see only what the file reports.

    Returns:
        The recording, as a
        [Recording][sanpy2.recording.Recording].

    Raises:
        FileNotFoundError: The file does not exist.
        ValueError: The format is not supported, the file contains several
            recordings and recording_index was not given, or recording_index is
            too large.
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
    """Open every recording in one ABF or NWB file.

    Use this when an NWB file contains recordings from several electrodes. An
    ABF file always gives one recording.

    Args:
        path: ABF or NWB file to open.
        infer_epochs: Whether to identify the baseline, seal test and stimulus
            in each sweep from the command current. The default is True.

    Returns:
        One [Recording][sanpy2.recording.Recording] for each electrode.

    Raises:
        FileNotFoundError: The file does not exist.
        ValueError: The format is not supported.
    """
    recordings = LoaderRegistry().open_recordings(Path(path))
    return tuple(map(infer_epoch_roles, recordings)) if infer_epochs else recordings
