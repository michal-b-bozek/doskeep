# SPDX-License-Identifier: MIT
"""Logging set-up for the two commands.

One plain-text line per message on standard error, so standard output holds
only results. The adapters call `configure` once; library modules only log.
"""

from __future__ import annotations

import logging
import sys
from typing import TYPE_CHECKING, Final, override

if TYPE_CHECKING:
    from typing import TextIO

LOGGER: Final = "doskeep"


class OneLineFormatter(logging.Formatter):
    """Formats `program: level: message`, folding line breaks into spaces."""

    def __init__(self, program: str) -> None:
        super().__init__()
        self.program = program

    @override
    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        if record.exc_info:
            message += " " + self.formatException(record.exc_info)
        folded = " ".join(part.strip() for part in message.splitlines() if part.strip())
        return f"{self.program}: {record.levelname.lower()}: {folded}"


def level_for(setting: int, *, verbose: bool) -> int:
    """Return the level to log at: `--verbose` means info, whatever is set."""
    return logging.INFO if verbose else setting


def reset() -> None:
    """Undo `configure`, so a new command starts with logging not set up."""
    logger = logging.getLogger(LOGGER)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    logger.setLevel(logging.NOTSET)
    logger.propagate = True


def configured_level() -> int | None:
    """Return the level `configure` set, or None when it has not run."""
    logger = logging.getLogger(LOGGER)
    if any(isinstance(h.formatter, OneLineFormatter) for h in logger.handlers):
        return logger.level
    return None


def configure(program: str, level: int, stream: TextIO | None = None) -> None:
    """Send doskeep's log messages to standard error at `level`.

    Calling it again replaces the earlier set-up rather than adding to it.
    """
    reset()
    logger = logging.getLogger(LOGGER)
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(OneLineFormatter(program))
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
