"""
Minimal structured logging for CodeAct.

Uses the standard library logging module for zero-dependency logging.
Users can override by setting their own logger via codeact.config.CodeActConfig.
"""

import logging
import os
from typing import Any

_LOG_LEVEL = os.getenv("CODEACT_LOG_LEVEL", "INFO").upper()


def _setup_logger() -> logging.Logger:
    logger = logging.getLogger("codeact")
    if logger.handlers:
        return logger

    handler = logging.StreamHandler()
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d | %(message)s"
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(getattr(logging, _LOG_LEVEL, logging.INFO))
    return logger


logger = _setup_logger()


class _NoOpLogger:
    """A no-op logger that swallows all calls."""

    def debug(self, event: str, **kwargs: Any) -> None:
        pass

    def info(self, event: str, **kwargs: Any) -> None:
        pass

    def warning(self, event: str, **kwargs: Any) -> None:
        pass

    def error(self, event: str, **kwargs: Any) -> None:
        pass

    def exception(self, event: str, **kwargs: Any) -> None:
        pass

    def critical(self, event: str, **kwargs: Any) -> None:
        pass
