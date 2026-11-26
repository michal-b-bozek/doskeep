"""The facts the repository repeats in several places agree.

The licence is stated wherever a packaging tool reads it, every shipped
source file names it, and the ADR index lists every ADR.
"""

from __future__ import annotations

from importlib.metadata import metadata
from pathlib import Path
import re
import shutil
import subprocess
from typing import Final

import pytest

from doskeep import builder

pytestmark = pytest.mark.unit

ROOT: Final = Path(__file__).resolve().parents[2]
LICENCE: Final = "MIT"
SPDX_HEADER: Final = f"# SPDX-License-Identifier: {LICENCE}"
SVG_SPDX_HEADER: Final = f"<!-- SPDX-License-Identifier: {LICENCE} -->"

# Each file, with a pattern whose one group is the licence it states.
LICENCE_HOMES: Final = {
    "pyproject.toml": re.compile(r'^license = "([^"]+)"$', re.MULTILINE),
}
ADR_FILE: Final = re.compile(r"\d{4}-.+\.md")
# A numbered entry of the index: `1. [Title](0001-title.md)`.
ADR_ENTRY: Final = re.compile(r"^\d+\. \[[^\]]+\]\((\d{4}-[^)]+\.md)\)", re.MULTILINE)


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


def spdx_line(path: Path) -> str:
    """Return the line that must hold a file's SPDX header.

    It is the first line, or for an SVG the first after its XML declaration.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    if path.suffix == ".svg" and lines and lines[0].startswith("<?xml"):
        lines = lines[1:]
    return lines[0] if lines else ""


def test_every_installed_source_and_data_file_starts_with_the_spdx_header() -> None:
    shipped = sorted(
        [
            *(ROOT / "src").rglob("*.py"),
            *(ROOT / "recipes").glob("*/recipe.yaml"),
            *(ROOT / "recipes").glob("*/icon.svg"),
            ROOT / "data/base.conf",
            *(ROOT / "data/profiles").glob("*.conf"),
        ]
    )
    missing = [
        path.relative_to(ROOT).as_posix()
        for path in shipped
        if spdx_line(path)
        != (SVG_SPDX_HEADER if path.suffix == ".svg" else SPDX_HEADER)
    ]

    assert {path.suffix for path in shipped} == {".py", ".yaml", ".svg", ".conf"}
    assert missing == []


def test_every_adr_is_a_numbered_entry_of_the_index() -> None:
    records = sorted(
        path.name
        for path in (ROOT / "docs/adr").iterdir()
        if ADR_FILE.fullmatch(path.name)
    )
    index = (ROOT / "docs/adr/README.md").read_text(encoding="utf-8")
    listed = [str(match.group(1)) for match in ADR_ENTRY.finditer(index)]

    assert records
    assert sorted(set(listed)) == records
    assert len(listed) == len(records), "an ADR is listed twice"


# Media doskeep takes, and media it refuses that a person may still hold:
# an .mds sheet and the .mdf data file it points at.
MEDIA_SUFFIXES: Final = sorted(
    builder.DISC_SUFFIXES | builder.ARCHIVE_SUFFIXES | {builder.MDS_SUFFIX, ".mdf"}
)


@pytest.mark.parametrize("suffix", MEDIA_SUFFIXES)
def test_git_ignores_every_kind_of_media(suffix: str) -> None:
    git = shutil.which("git")
    assert git is not None, "git is required to check .gitignore; install it"
    names = [f"game{suffix}", f"GAME{suffix.upper()}", f"media/Game{suffix.title()}"]

    found = subprocess.run(  # noqa: S603  # git, with made-up names
        [git, "check-ignore", "--no-index", "--", *names],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert found.stdout.splitlines() == names, f"{suffix} is not in .gitignore"
