"""scripts/release-notes prints one release's section of CHANGELOG.md.

The release workflow passes what it prints to the GitHub Release, so the
section must come whole, without its heading, the next release's section or
the reference links at the bottom of the file.
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import tomllib
from typing import Final, cast

import pytest

pytestmark = pytest.mark.unit

ROOT: Final = Path(__file__).resolve().parents[2]
SCRIPT: Final = ROOT / "scripts/release-notes"

# A changelog in the form scripts/changelog writes, with two releases.
CHANGELOG: Final = """\
# Changelog

All notable changes to doskeep are listed here, newest first.

## [Unreleased]

## [1.10.0] - 2026-12-20

### Added

- **cli:** Add the bar command ([abc1234](https://example.com/commit/abc1234))

### Fixed

- **loader:** Read empty recipes ([def5678](https://example.com/commit/def5678))

## [1.1.0] - 2026-12-10

### Added

- **cli:** Add the foo command ([1234abc](https://example.com/commit/1234abc))

## [1.0.0] - 2026-12-01

[unreleased]: https://example.com/compare/v1.10.0...HEAD
[1.10.0]: https://example.com/compare/v1.1.0...v1.10.0
[1.1.0]: https://example.com/releases/tag/v1.1.0
"""


def run_notes(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run the checkout's release-notes in `cwd`."""
    return subprocess.run(  # noqa: S603  # the checkout's own script
        [str(SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def changelog(tmp_path: Path) -> Path:
    path = tmp_path / "CHANGELOG.md"
    _ = path.write_text(CHANGELOG, encoding="utf-8")
    return path


def test_the_section_is_printed_without_its_heading(changelog: Path) -> None:
    found = run_notes(changelog.parent, "1.10.0")

    assert found.returncode == 0, found.stderr
    assert found.stdout == (
        "### Added\n\n"
        "- **cli:** Add the bar command ([abc1234](https://example.com/commit/abc1234))\n\n"
        "### Fixed\n\n"
        "- **loader:** Read empty recipes ([def5678](https://example.com/commit/def5678))\n"
    )


def test_the_next_sections_heading_is_not_included(changelog: Path) -> None:
    found = run_notes(changelog.parent, "1.10.0")

    assert "## [1.1.0]" not in found.stdout
    assert "foo command" not in found.stdout


def test_the_reference_links_are_not_included(changelog: Path) -> None:
    found = run_notes(changelog.parent, "1.1.0")

    assert found.returncode == 0, found.stderr
    assert found.stdout == (
        "### Added\n\n"
        "- **cli:** Add the foo command ([1234abc](https://example.com/commit/1234abc))\n"
    )


def test_a_named_changelog_is_read(changelog: Path, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    found = run_notes(elsewhere, "1.1.0", str(changelog))

    assert found.returncode == 0, found.stderr
    assert "foo command" in found.stdout


@pytest.mark.parametrize("version", ["2.0.0", "1.1", "1x10x0"])
def test_a_missing_version_fails(changelog: Path, version: str) -> None:
    found = run_notes(changelog.parent, version)

    assert found.returncode != 0
    assert found.stdout == ""


def test_a_missing_version_names_the_version(changelog: Path) -> None:
    found = run_notes(changelog.parent, "2.0.0")

    assert found.returncode == 65
    assert "CHANGELOG.md has no section for 2.0.0" in found.stderr


def test_an_empty_section_fails(changelog: Path) -> None:
    found = run_notes(changelog.parent, "1.0.0")

    assert found.returncode == 65
    assert "the section for 1.0.0 in CHANGELOG.md is empty" in found.stderr
    assert found.stdout == ""


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("v1.1.0",), "v1.1.0 is not a plain X.Y.Z version"),
        ((), "usage: release-notes <version> [<changelog>]"),
    ],
)
def test_a_wrong_argument_is_refused(
    changelog: Path, args: tuple[str, ...], message: str
) -> None:
    found = run_notes(changelog.parent, *args)

    assert found.returncode == 2
    assert message in found.stderr


def test_a_missing_changelog_fails(tmp_path: Path) -> None:
    found = run_notes(tmp_path, "1.1.0")

    assert found.returncode == 66
    assert "cannot read CHANGELOG.md" in found.stderr


def test_the_shipped_changelog_has_notes_for_the_current_version() -> None:
    with (ROOT / "pyproject.toml").open("rb") as file:
        config: dict[str, object] = tomllib.load(file)
    project = config["project"]
    assert isinstance(project, dict)
    # reason: isinstance proved a table; TOML holds any value in it.
    version = str(cast("dict[str, object]", project)["version"])

    found = run_notes(ROOT, version)

    assert found.returncode == 0, found.stderr
    assert found.stdout.startswith("### ")
