"""Writes messages to the activity log."""
# Import logging, which provides timestamped log records.
import logging
# Import Path so log folder paths can be handled safely.
from pathlib import Path


class NullLogger:
    """Used instead of a real logger when one is not needed."""

    def info(self, message):
        # This logger intentionally does not save info messages.
        pass

    def warning(self, message):
        # This logger intentionally does not save warning messages.
        pass

    def error(self, message):
        # This logger intentionally does not save error messages.
        pass


class ActivityLogger:
    def __init__(self, log_path):
        # Convert the supplied path to a Path object.
        path = Path(log_path)
        # Create the log folder if it does not already exist.
        path.parent.mkdir(parents=True, exist_ok=True)
        # Give this logger a unique name based on its absolute path.
        self._logger = logging.getLogger(f"supermarket.{path.resolve()}")
        # Only record info-level messages and more serious messages.
        self._logger.setLevel(logging.INFO)
        # Do not send these messages to the root logger.
        self._logger.propagate = False
        # Add a file handler once, avoiding duplicate handlers.
        if not self._logger.handlers:
            handler = logging.FileHandler(path, encoding="utf-8")
            handler.setFormatter(
                logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s")
            )
            self._logger.addHandler(handler)

    def info(self, message):
        self._logger.info(message)

    def warning(self, message):
        self._logger.warning(message)

    def error(self, message):
        self._logger.error(message)
