"""The facts the repository repeats in several places agree.

The licence is stated wherever a packaging tool reads it.
"""

from __future__ import annotations

from importlib.metadata import metadata
from pathlib import Path
import re
from typing import Final

import pytest

pytestmark = pytest.mark.unit

ROOT: Final = Path(__file__).resolve().parents[2]
LICENCE: Final = "MIT"

# Each file, with a pattern whose one group is the licence it states.
LICENCE_HOMES: Final = {
    "pyproject.toml": re.compile(r'^license = "([^"]+)"$', re.MULTILINE),
}


def stated(name: str, pattern: re.Pattern[str], root: Path = ROOT) -> str:
    text = (root / name).read_text(encoding="utf-8")
    found = [str(match.group(1)) for match in pattern.finditer(text)]
    assert len(found) == 1, f"{name}: expected one match of {pattern.pattern}"
    return found[0]


@pytest.mark.parametrize("name", sorted(LICENCE_HOMES))
def test_every_licence_home_states_mit(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")
    found = {str(match.group(1)) for match in LICENCE_HOMES[name].finditer(text)}

    assert found == {LICENCE}


def test_the_installed_distribution_is_doskeep_under_mit() -> None:
    meta = metadata("doskeep")

    assert meta["Name"] == "doskeep"
    assert meta["License-Expression"] == LICENCE


def test_the_licence_file_is_the_mit_licence() -> None:
    first = (ROOT / "LICENSE").read_text(encoding="utf-8").splitlines()[0]

    assert first == "MIT License"
