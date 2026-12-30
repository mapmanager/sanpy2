"""Identify the SanPy2 checkout independently of the caller's working directory."""

from functools import cache
from pathlib import Path
import subprocess


@cache
def git_commit() -> str | None:
    """Read the source checkout's HEAD once per process.

    Returns:
        Full commit ID, or None for an installed package or unavailable Git.
        Local edits are not represented by the commit.
    """
    root = Path(__file__).resolve().parents[2]
    if not (root / ".git").exists() or not (root / "src/sanpy2/_provenance.py").is_file():
        return None
    try:
        return subprocess.check_output(
            ["git", "--git-dir", str(root / ".git"), "rev-parse", "--verify", "HEAD"],
            stderr=subprocess.DEVNULL, text=True, timeout=3,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None
