"""Verify SanPy2 diagnostics reach both destinations and files rotate."""

import logging
from pathlib import Path

import pytest

from sanpy2.logging import configure_logging


@pytest.fixture
def package_logger():
    """Restore logging state after testing caller configuration."""
    logger = logging.getLogger("sanpy2")
    previous_handlers = logger.handlers[:]
    level, propagate = logger.level, logger.propagate
    yield logger
    for handler in logger.handlers[:]:
        if handler not in previous_handlers:
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(level)
    logger.propagate = propagate


def test_logging_destinations_and_rotation(tmp_path: Path, capsys, package_logger) -> None:
    """Rerunning setup emits each message once and bounds file retention."""
    path = tmp_path / "logs" / "sanpy2.log"
    configure_logging(path, max_bytes=200, backup_count=1)
    configure_logging(path, max_bytes=200, backup_count=1)
    module_logger = package_logger.getChild("loaders.nwb")
    for message in ("first message", "second message", "third message", "fourth message"):
        module_logger.warning(message)
    assert capsys.readouterr().err.count("fourth message") == 1
    assert path.read_text().count("fourth message") == 1
    assert path.with_suffix(".log.1").exists()
    assert not path.with_suffix(".log.2").exists()


def test_logging_uses_platform_directory_by_default(tmp_path: Path, monkeypatch, package_logger) -> None:
    """Resolve a no-argument setup through the platform's user log directory."""
    from sanpy2 import logging as sanpy_logging

    def log_directory(appname, appauthor):
        assert appname == "sanpy2"
        assert appauthor is False
        return tmp_path / "platform" / "logs"

    monkeypatch.setattr(sanpy_logging, "user_log_path", log_directory)
    path = configure_logging()
    package_logger.info("default log destination")
    assert path == tmp_path / "platform" / "logs" / "sanpy2.log"
    assert "default log destination" in path.read_text()
