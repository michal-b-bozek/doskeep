from __future__ import annotations

import os
from pathlib import Path
import sys

import click
import pytest

from doskeep import command

pytestmark = pytest.mark.unit


class _Output:
    """A standard output that takes writes; its flush fails when given an error."""

    def __init__(self, descriptor: int, error: OSError | None = None) -> None:
        self.descriptor = descriptor
        self.error = error

    def write(self, text: str) -> int:
        return len(text)

    def flush(self) -> None:
        if self.error is not None:
            raise self.error

    def fileno(self) -> int:
        return self.descriptor


def test_output_nobody_reads_is_dropped_quietly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (tmp_path / "out").open("w") as out:
        gone = _Output(out.fileno(), BrokenPipeError(32, "Broken pipe"))
        monkeypatch.setattr("sys.stdout", gone)

        assert command.flush_output() is False
        assert Path(f"/proc/self/fd/{out.fileno()}").samefile(os.devnull)


def test_output_someone_reads_is_flushed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (tmp_path / "out").open("w", encoding="utf-8") as out:
        monkeypatch.setattr("sys.stdout", out)
        _ = out.write("result")

        assert command.flush_output() is True
        assert (tmp_path / "out").read_text(encoding="utf-8") == "result"


class _Refused(click.ClickException):
    exit_code = 3


def test_an_error_already_reported_is_not_reported_again(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    @click.command()
    def failing() -> None:
        _ = sys.stdout.write("some output\n")
        raise _Refused("refused")

    with (tmp_path / "out").open("w", encoding="utf-8") as out:
        full = _Output(out.fileno(), OSError(28, "No space left on device"))
        monkeypatch.setattr("sys.stdout", full)

        status = command.invoke(failing, [], "demo", rerun="with --verbose")

    assert status == 3
    assert capsys.readouterr().err == "Error: refused\n"


def test_a_closed_standard_output_has_nothing_to_flush(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("sys.stdout", None)

    assert command.flush_output() is True
    command.discard_output()


def test_output_that_cannot_be_written_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (tmp_path / "out").open("w") as out:
        full = _Output(out.fileno(), OSError(28, "No space left on device"))
        monkeypatch.setattr("sys.stdout", full)

        with pytest.raises(OSError, match="No space left"):
            _ = command.flush_output()
