# SPDX-License-Identifier: MIT
"""What the two command-line adapters, `doskeep` and `doskeep-run`, share.

The plain Typer set-up, reporting a failure, and running a Click command for
its exit status: usage errors exit 2, failures 1, Ctrl+C 130, and any error
nothing else handled is one line, `<program>: unexpected error: <type>:
<message>`, exit 1, with the traceback when informational messages are on.
"""

from collections.abc import Sequence
import logging
import os
import sys
import traceback
from typing import Final, NoReturn, Protocol, cast

import click
import typer
import typer.core

from doskeep import config, log

# The exit status of a command stopped by Ctrl+C, as a shell reports it.
INTERRUPTED: Final = 130
VERBOSE_FLAGS: Final = frozenset({"-v", "--verbose"})


class _RunnableCommand(Protocol):
    """The Click command surface `invoke` calls (Click or Typer's bundled copy)."""

    def main(
        self,
        *,
        args: Sequence[str] | None = ...,
        prog_name: str | None = ...,
        standalone_mode: bool = ...,
    ) -> object: ...


class _ShowableError(Protocol):
    """A Click or Typer usage error that formats itself and carries an exit code."""

    exit_code: int

    def show(self) -> None: ...


def _click_error_types() -> tuple[type[Exception], ...]:
    """Return Click's ClickException, and Typer's bundled one when present.

    Typer 0.29 bundles its own Click under `typer._click`, whose exceptions
    do not inherit from the standalone `click` package.
    """
    types: list[type[Exception]] = [click.ClickException]
    bundled: object = getattr(typer, "_click", None)
    bundled_exc: object = getattr(bundled, "ClickException", None)
    if (
        isinstance(bundled_exc, type)
        and issubclass(bundled_exc, Exception)
        and bundled_exc not in types
    ):
        types.append(bundled_exc)
    return tuple(types)


def _abort_error_types() -> tuple[type[BaseException], ...]:
    """Return Click's Abort, and Typer's Abort when they are distinct classes."""
    if typer.Abort is click.Abort:
        return (click.Abort,)
    return (click.Abort, typer.Abort)


def plain_app() -> typer.Typer:
    """Return a Typer app whose help and errors are plain text.

    No Rich markup, no pretty tracebacks and no shell-completion options.
    Older Typer releases also escape plain help for Rich whenever Rich can
    be imported, which shows a backslash before `[required]`, so it is told
    Rich is absent when that flag exists.
    """
    if hasattr(typer.core, "rich"):
        # reason: `rich` is Typer's own optional-import flag, not part of its API.
        typer.core.rich = None  # pyright: ignore[reportPrivateImportUsage]
    return typer.Typer(
        add_completion=False,
        rich_markup_mode=None,
        pretty_exceptions_enable=False,
    )


def fail(message: object, *, program: str) -> NoReturn:
    """Report a failure on standard error as `program: message`, and exit 1."""
    print(f"{program}: {message}", file=sys.stderr)
    raise typer.Exit(1)


def invoke(
    command: _RunnableCommand,
    argv: Sequence[str] | None,
    program: str,
    *,
    rerun: str,
) -> int:
    """Run a Click command and return its exit status instead of exiting.

    Usage errors exit 2. An error nothing else handled is reported on one
    line and exits 1, with the traceback too when informational messages
    are on, and otherwise with how to rerun the command to see it, `rerun`;
    Ctrl+C exits 130. Output nobody reads, as when `head` has
    stopped reading, ends quietly with exit 1: Click handles a write that
    fails, and the output still buffered is flushed here, before Python's
    own flush at exit could fail with a message. Output that cannot be
    written for another reason, such as a full disk, is an unexpected error.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    status, reported = _run(command, args, program, rerun)
    try:
        if not flush_output():
            return 1
    except OSError as exc:
        discard_output()
        if reported:
            return status
        return unexpected(
            program, exc, show_traceback=wants_traceback(args), rerun=rerun
        )
    return status


def _run(
    command: _RunnableCommand, args: list[str], program: str, rerun: str
) -> tuple[int, bool]:
    """Run the command; return its exit status, and whether it reported an error."""
    log.reset()
    try:
        result = command.main(args=args, prog_name=program, standalone_mode=False)
    except _click_error_types() as exc:
        # reason: every type in _click_error_types() is Click's ClickException
        # (standalone or Typer's bundled copy), which has show() and exit_code.
        shown_error = cast("_ShowableError", exc)
        shown_error.show()
        return shown_error.exit_code, True
    except _abort_error_types():
        print(f"{program}: aborted", file=sys.stderr)
        return 1, True
    except KeyboardInterrupt:
        result = INTERRUPTED
    except Exception as exc:  # noqa: BLE001  # the backstop: one line, not a traceback
        shown = wants_traceback(args)
        return unexpected(program, exc, show_traceback=shown, rerun=rerun), True
    if result == INTERRUPTED:
        # Typer turns Ctrl+C inside a command into this status, silently.
        print(f"{program}: interrupted", file=sys.stderr)
        return INTERRUPTED, True
    return (result if isinstance(result, int) else 0), False


def flush_output() -> bool:
    """Flush standard output, and tell whether anyone was still reading it.

    A closed standard output, `None` in Python, has nothing to flush. When
    the reader has gone, the output is discarded.

    Raises:
        OSError: the output could not be written for another reason.
    """
    if sys.stdout is None:
        return True
    try:
        _ = sys.stdout.flush()
    except BrokenPipeError:
        discard_output()
        return False
    return True


def discard_output() -> None:
    """Point standard output at the null device.

    Python flushes standard output again at exit, and with nowhere left to
    fail, that flush cannot print a message of its own.
    """
    if sys.stdout is None:
        return
    try:
        descriptor = sys.stdout.fileno()
        null = os.open(os.devnull, os.O_WRONLY)
        try:
            _ = os.dup2(null, descriptor)
        finally:
            os.close(null)
    except (OSError, ValueError):
        pass


def wants_traceback(args: Sequence[str]) -> bool:
    """Tell whether an unexpected error should come with its traceback.

    Once logging is set up, it decides: informational messages on means the
    traceback too. Before then, `--verbose` on the command line or an info
    or debug `DOSKEEP_LOG_LEVEL` decides.
    """
    level = log.configured_level()
    if level is None:
        if VERBOSE_FLAGS & set(args):
            return True
        level = config.requested_log_level()
    return level is not None and level <= logging.INFO


def unexpected(
    program: str, exc: Exception, *, show_traceback: bool, rerun: str
) -> int:
    """Report an error no handler expected, and return the failure status.

    Without the traceback, the line says how to rerun to see it: `rerun`.
    """
    message = " ".join(str(exc).split())
    line = f"{program}: unexpected error: {type(exc).__name__}"
    if message:
        line += f": {message}"
    if show_traceback:
        print(line, file=sys.stderr)
        traceback.print_exception(exc, file=sys.stderr)
    else:
        print(f"{line} (rerun {rerun} to see the traceback)", file=sys.stderr)
    return 1
