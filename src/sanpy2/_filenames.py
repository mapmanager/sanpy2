"""Choose a recording by the name of its original file.

RecordingCollection, SavedCollection and BatchResults share these rules, so that
a name in one of their filenames lists works in all of them.
"""

from collections import Counter
from collections.abc import Iterable
from pathlib import Path, PurePath

from sanpy2.recording import _RecordingSummary


def short_names(paths: Iterable[PurePath]) -> list[str]:
    """Shorten each path to its filename, adding folders only to tell files apart."""
    parts = [path.parts for path in paths]
    names = {}
    remaining = set(parts)
    size = 1
    while remaining:
        counts = Counter(path[-size:] for path in remaining)
        done = {path for path in remaining if counts[path[-size:]] == 1 or len(path) <= size}
        names.update((path, PurePath(*path[-size:]).as_posix()) for path in done)
        remaining -= done
        size += 1
    return [names[path] for path in parts]


def match_filename(filename: str | Path, paths: Iterable[PurePath]) -> int:
    """Find the one path that ends with a filename, or with folders and a filename.

    Args:
        filename: Name to find, such as "cell1.abf" or "day1/cell1.abf".
        paths: Paths to search.

    Returns:
        Position of the matching path.

    Raises:
        KeyError: No path matches.
        ValueError: Several paths match.
    """
    wanted = PurePath(filename).parts
    paths = list(paths)
    found = [i for i, path in enumerate(paths) if wanted and path.parts[-len(wanted):] == wanted]
    if not found:
        raise KeyError(f"No recording has the filename {str(filename)!r}")
    if len(found) > 1:
        names = ", ".join(short_names(paths[i] for i in found))
        raise ValueError(f"Several recordings have the filename {str(filename)!r}. "
                         f"Include the folder to choose one: {names}")
    return found[0]


def choose_index(filename: str | Path, count: int, recording_index: int | None) -> int:
    """Choose one of the recordings in a file.

    Args:
        filename: Name of the file, for the error message.
        count: How many recordings the file has.
        recording_index: Which recording to use. None is allowed only when there
            is a single recording.

    Returns:
        Position of the recording in the file.

    Raises:
        ValueError: The index is missing or too large.
    """
    if recording_index is None:
        if count > 1:
            raise ValueError(f"{filename} contains {count} recordings. Choose one with recording_index.")
        return 0
    if not 0 <= recording_index < count:
        raise ValueError(f"recording_index {recording_index} is out of range. {filename} contains {count} recording(s).")
    return recording_index


def _group_by_file[Row: _RecordingSummary](rows: Iterable[Row]) -> list[tuple[PurePath, dict[int, Row]]]:
    """Return the path of each original file, with its rows by recording_index."""
    # Every recording from one original file shares the first part of its item ID.
    files: dict[str, dict[int, Row]] = {}
    for row in rows:
        number, _, group = row.item_id.partition("G")
        files.setdefault(number, {})[int(group or "1") - 1] = row
    result = []
    for members in files.values():
        row = next(iter(members.values()))
        path = PurePath(row.source)
        # The source of a DANDI file is a web address that does not include its name.
        result.append((path if path.name == row.filename else PurePath(row.filename or ""), members))
    return result


def row_filenames(rows: Iterable[_RecordingSummary]) -> list[str]:
    """List the name of every original file, for choosing a recording with find_row."""
    return short_names(path for path, _ in _group_by_file(rows))


def find_row[Row: _RecordingSummary](rows: Iterable[Row], filename: str | Path, recording_index: int | None) -> Row:
    """Find the row of one recording.

    Args:
        rows: One row for each recording, with its item ID.
        filename: Name from row_filenames.
        recording_index: Which recording to use when a file has several.

    Returns:
        The matching row.

    Raises:
        KeyError: No recording matches.
        ValueError: The filename or index does not choose one recording.
    """
    files = _group_by_file(rows)
    members = files[match_filename(filename, (path for path, _ in files))][1]
    if recording_index is None:
        if len(members) > 1:
            raise ValueError(f"{filename} contains {len(members)} recordings. Choose one with recording_index.")
        recording_index = next(iter(members))
    if recording_index not in members:
        raise ValueError(f"{filename} has no recording with recording_index {recording_index}. "
                         f"Choose from {sorted(members)}.")
    return members[recording_index]
