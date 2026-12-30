"""Configure SanPy2 diagnostics for applications and notebook sessions."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from platformdirs import user_log_path

_CONSOLE_HANDLER = "sanpy2.console"
_FILE_HANDLER = "sanpy2.rolling_file"


def configure_logging(
    log_file: str | Path | None = None, *, level: int = logging.INFO,
    max_bytes: int = 5 * 1024 * 1024, backup_count: int = 3,
) -> Path:
    """Send SanPy2 messages to stderr and a size-rotated file.

    Call at application startup or in a notebook setup cell. Calling again
    replaces the handlers installed by this function.

    Args:
        log_file: Optional override for the per-user SanPy2 log file.
        level: Minimum logging level for both destinations.
        max_bytes: Approximate size in bytes at which logs rotate.
        backup_count: Number of rolled files retained.

    Returns:
        Absolute path to the active log file.

    Raises:
        ValueError: If either rotation setting is less than one.
    """
    if max_bytes < 1 or backup_count < 1:
        raise ValueError("max_bytes and backup_count must both be positive")
    path = (
        user_log_path("sanpy2", appauthor=False) / "sanpy2.log"
        if log_file is None else Path(log_file).expanduser()
    ).absolute()
    path.parent.mkdir(parents=True, exist_ok=True)

    package_logger = logging.getLogger("sanpy2")
    file_handler = RotatingFileHandler(
        path, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8",
    )
    file_handler.set_name(_FILE_HANDLER)
    console_handler = logging.StreamHandler()
    console_handler.set_name(_CONSOLE_HANDLER)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    for handler in package_logger.handlers[:]:
        if handler.name in (_CONSOLE_HANDLER, _FILE_HANDLER):
            package_logger.removeHandler(handler)
            handler.close()
    for handler in (console_handler, file_handler):
        handler.setFormatter(formatter)
        handler.setLevel(level)
        package_logger.addHandler(handler)
    package_logger.setLevel(level)
    package_logger.propagate = False
    return path
