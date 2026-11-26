from __future__ import annotations

import io
import logging

import pytest

from doskeep import log

pytestmark = pytest.mark.unit


def test_a_message_is_one_plain_line_naming_the_program_and_level() -> None:
    stream = io.StringIO()
    log.configure("doskeep", logging.INFO, stream)

    logging.getLogger("doskeep.builder").info("staged %s", "dune")
    logging.getLogger("doskeep.cli").warning("first line\n  second line\n")

    assert stream.getvalue() == (
        "doskeep: info: staged dune\ndoskeep: warning: first line second line\n"
    )


def test_messages_below_the_level_are_dropped() -> None:
    stream = io.StringIO()
    log.configure("doskeep-run", logging.WARNING, stream)

    logging.getLogger("doskeep.game").info("quiet")
    logging.getLogger("doskeep.game").error("loud")

    assert stream.getvalue() == "doskeep-run: error: loud\n"


def test_configuring_again_replaces_the_handler() -> None:
    first, second = io.StringIO(), io.StringIO()
    log.configure("doskeep", logging.DEBUG, first)
    log.configure("doskeep", logging.DEBUG, second)

    logging.getLogger("doskeep").debug("once")

    assert first.getvalue() == ""
    assert second.getvalue() == "doskeep: debug: once\n"
    assert len(logging.getLogger("doskeep").handlers) == 1


def test_an_exception_stays_on_the_same_line() -> None:
    stream = io.StringIO()
    log.configure("doskeep", logging.ERROR, stream)

    try:
        raise ValueError("boom")  # noqa: TRY301
    except ValueError:
        logging.getLogger("doskeep").exception("failed")

    assert stream.getvalue().count("\n") == 1
    assert "ValueError: boom" in stream.getvalue()


def test_the_logs_go_to_stderr_by_default(capsys: pytest.CaptureFixture[str]) -> None:
    log.configure("doskeep", logging.WARNING)

    logging.getLogger("doskeep").warning("careful")

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "doskeep: warning: careful\n"


@pytest.mark.parametrize("setting", [logging.DEBUG, logging.WARNING, logging.ERROR])
def test_verbose_means_info_whatever_is_set(setting: int) -> None:
    assert log.level_for(setting, verbose=True) == logging.INFO
    assert log.level_for(setting, verbose=False) == setting
