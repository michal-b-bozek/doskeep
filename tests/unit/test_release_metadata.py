"""The facts a release repeats in several files agree.

The version lives in pyproject.toml, doskeep.spec, the Makefile and
debian/changelog, and `cog bump` updates them all through the one
bump-version hook in cog.toml's pre_bump_hooks. The licence is stated
wherever a packaging tool reads it.
"""

from __future__ import annotations

from datetime import UTC, datetime
from importlib.metadata import metadata
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tomllib
from typing import TYPE_CHECKING, Final, cast

import pytest

from doskeep import builder

if TYPE_CHECKING:
    from collections.abc import Iterable

    from conftest import StubTool

pytestmark = pytest.mark.unit

ROOT: Final = Path(__file__).resolve().parents[2]
LICENCE: Final = "MIT"
SPDX_HEADER: Final = f"# SPDX-License-Identifier: {LICENCE}"
SVG_SPDX_HEADER: Final = f"<!-- SPDX-License-Identifier: {LICENCE} -->"
# A version no home states, for checking that the bump hook writes it.
BUMPED: Final = "9.9.9"

# Each file, with a pattern whose one group is the version it states.
VERSION_HOMES: Final = {
    "pyproject.toml": re.compile(r'^version = "([^"]+)"$', re.MULTILINE),
    "doskeep.spec": re.compile(r"^Version:\s+(\S+)$", re.MULTILINE),
    "Makefile": re.compile(r"^VERSION := (\S+)$", re.MULTILINE),
    "debian/changelog": re.compile(r"\Adoskeep \(([^)]+)\) ", re.MULTILINE),
}
# Each version home with a changelog, with a pattern whose one group is the
# day its newest entry is dated, which a bump sets to the release day.
RELEASE_DATES: Final = {
    "doskeep.spec": re.compile(
        r"^%changelog\n\* (\w{3} \w{3} \d{2} \d{4}) ", re.MULTILINE
    ),
    "debian/changelog": re.compile(
        r"\A(?:(?! -- ).*\n)*? -- .*>  (\w{3}, \d{2} \w{3} \d{4}) "
    ),
}
# An older entry for each version home with a changelog, appended to the
# copy the bump hook runs on: the hook must leave it as it was.
OLDER_ENTRIES: Final = {
    "doskeep.spec": (
        "\n* Mon Feb 02 2026 Ada <ada@example.com> - 0.0.1-1\n- An older entry.\n"
    ),
    "debian/changelog": (
        "\ndoskeep (0.0.1) unstable; urgency=medium\n\n  * An older entry.\n\n"
        + " -- Ada <ada@example.com>  Mon, 02 Feb 2026 12:00:00 +0000\n"
    ),
}
# Each file, with a pattern whose one group is the licence it states.
LICENCE_HOMES: Final = {
    "pyproject.toml": re.compile(r'^license = "([^"]+)"$', re.MULTILINE),
    "doskeep.spec": re.compile(r"^License:\s+(\S+)$", re.MULTILINE),
    "debian/copyright": re.compile(r"^License: (\S+)$", re.MULTILINE),
}
ADR_FILE: Final = re.compile(r"\d{4}-.+\.md")
# A numbered entry of the index: `1. [Title](0001-title.md)`.
ADR_ENTRY: Final = re.compile(r"^\d+\. \[[^\]]+\]\((\d{4}-[^)]+\.md)\)", re.MULTILINE)


def stated(name: str, pattern: re.Pattern[str], root: Path = ROOT) -> str:
    text = (root / name).read_text(encoding="utf-8")
    found = [str(match.group(1)) for match in pattern.finditer(text)]
    assert len(found) == 1, f"{name}: expected one match of {pattern.pattern}"
    return found[0]


def pre_bump_hooks() -> list[str]:
    with (ROOT / "cog.toml").open("rb") as file:
        config: dict[str, object] = tomllib.load(file)
    hooks = config["pre_bump_hooks"]
    assert isinstance(hooks, list)
    # reason: isinstance proved a list; TOML holds any value in it.
    return [str(hook) for hook in cast("list[object]", hooks)]


def held(root: Path, names: Iterable[str] = VERSION_HOMES) -> dict[str, bytes]:
    """Return what each of the files `names` under `root` holds."""
    return {name: (root / name).read_bytes() for name in names}


def copy_homes(dest: Path) -> dict[str, bytes]:
    """Copy the checkout's version homes into `dest`; return what each holds."""
    for name in VERSION_HOMES:
        copy = dest / name
        copy.parent.mkdir(parents=True, exist_ok=True)
        _ = shutil.copyfile(ROOT / name, copy)
    return held(dest)


def run_bump(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run the checkout's bump-version on the homes in `cwd`."""
    return subprocess.run(  # noqa: S603  # the checkout's own script
        [str(ROOT / "scripts/bump-version"), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("name", sorted(VERSION_HOMES))
def test_every_version_home_states_the_same_version(name: str) -> None:
    expected = stated("pyproject.toml", VERSION_HOMES["pyproject.toml"])

    assert stated(name, VERSION_HOMES[name]) == expected


@pytest.fixture(scope="module")
def bumped(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, set[str]]:
    """Copies of the version homes after cog.toml's one bump hook ran on them.

    It returns the folder that holds them and the days a release day could be,
    in case the run crosses midnight.
    """
    hooks = [hook for hook in pre_bump_hooks() if "scripts/bump-version" in hook]
    assert len(hooks) == 1, "expected one bump-version pre_bump_hook in cog.toml"
    assert shlex.split(hooks[0]) == ["scripts/bump-version", "{{version}}"]
    root = tmp_path_factory.mktemp("homes")
    _ = copy_homes(root)
    for name, entry in OLDER_ENTRIES.items():
        with (root / name).open("a", encoding="utf-8") as file:
            _ = file.write(entry)

    # The hook names the homes relative to the checkout, so it runs on the
    # copies; the script it names is the checkout's own.
    days = {release_day(name) for name in RELEASE_DATES}
    found = run_bump(root, BUMPED)
    days |= {release_day(name) for name in RELEASE_DATES}
    assert found.returncode == 0, found.stderr
    return root, days


@pytest.mark.parametrize("name", sorted(VERSION_HOMES))
def test_a_bump_updates_every_version_home(
    name: str, bumped: tuple[Path, set[str]]
) -> None:
    root, days = bumped

    assert stated(name, VERSION_HOMES[name], root) == BUMPED
    if name in RELEASE_DATES:
        assert stated(name, RELEASE_DATES[name], root) in days
        text = (root / name).read_text(encoding="utf-8")
        assert text.endswith(OLDER_ENTRIES[name])


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("1.0.0-rc.1",), "1.0.0-rc.1 is not a plain X.Y.Z version"),
        (("v1.0.0",), "v1.0.0 is not a plain X.Y.Z version"),
        (("1.0",), "1.0 is not a plain X.Y.Z version"),
        ((), "usage: bump-version <version>"),
    ],
)
def test_a_bump_refuses_a_missing_or_not_plain_version(
    args: tuple[str, ...], message: str, tmp_path: Path
) -> None:
    before = copy_homes(tmp_path)

    found = run_bump(tmp_path, *args)

    assert found.returncode == 2
    assert message in found.stderr
    assert held(tmp_path) == before


def test_a_bump_writes_no_home_without_gnu_sed(
    tmp_path: Path, stub_tool: StubTool
) -> None:
    homes = tmp_path / "homes"
    before = copy_homes(homes)
    _ = stub_tool("sed", "echo 'sed (not GNU) 1.0'")

    found = run_bump(homes, BUMPED)

    assert found.returncode == 69
    assert "needs GNU sed" in found.stderr
    assert held(homes) == before


def test_a_bump_writes_no_home_when_one_is_missing(tmp_path: Path) -> None:
    _ = copy_homes(tmp_path)
    (tmp_path / "Makefile").unlink()
    present = sorted(set(VERSION_HOMES) - {"Makefile"})
    before = held(tmp_path, present)

    found = run_bump(tmp_path, BUMPED)

    assert found.returncode == 66
    assert "Makefile is missing" in found.stderr
    assert held(tmp_path, present) == before


def test_a_bump_fails_when_a_version_line_does_not_take_the_version(
    tmp_path: Path,
) -> None:
    _ = copy_homes(tmp_path)
    spec = tmp_path / "doskeep.spec"
    text = spec.read_text(encoding="utf-8")
    _ = spec.write_text(
        re.sub(r"^Version:\s+", "Version: ", text, count=1, flags=re.MULTILINE),
        encoding="utf-8",
    )

    found = run_bump(tmp_path, BUMPED)

    assert found.returncode == 70
    assert f"doskeep.spec does not hold {BUMPED} in its version line" in found.stderr


def release_day(name: str) -> str:
    """Today in UTC, in the form the changelog in `name` dates an entry."""
    now = datetime.now(UTC)
    if name == "doskeep.spec":
        return now.strftime("%a %b %d %Y")
    return now.strftime("%a, %d %b %Y")


@pytest.mark.parametrize("name", sorted(LICENCE_HOMES))
def test_every_licence_home_states_mit(name: str) -> None:
    # debian/copyright states a licence for each group of files, and the
    # standalone licence text opens with the same line.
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


def test_doskeep_spec_declares_versionless_python_requirements_matching_pyproject() -> (
    None
):
    with (ROOT / "pyproject.toml").open("rb") as file:
        pyproject: dict[str, object] = tomllib.load(file)
    project = pyproject["project"]
    assert isinstance(project, dict)
    project_map = cast("dict[str, object]", project)
    requires_python = project_map["requires-python"]
    assert isinstance(requires_python, str)
    py_match = re.fullmatch(r">=\s*([0-9.]+)", requires_python)
    assert py_match is not None, f"unexpected requires-python: {requires_python}"

    raw_deps = project_map["dependencies"]
    assert isinstance(raw_deps, list)
    expected_dists: set[tuple[str, str]] = set()
    for dep in cast("list[object]", raw_deps):
        assert isinstance(dep, str)
        dep_match = re.fullmatch(r"([A-Za-z0-9_.-]+)\s*>=\s*([0-9.]+)", dep)
        assert dep_match is not None, f"unexpected dependency: {dep}"
        normalized = re.sub(r"[-_.]+", "-", dep_match.group(1)).lower()
        expected_dists.add((normalized, dep_match.group(2)))

    spec = (ROOT / "doskeep.spec").read_text(encoding="utf-8")
    assert "%pyproject_install" not in spec
    assert re.search(r"^Release:\s+1$", spec, re.MULTILINE) is not None
    assert (
        re.search(
            rf"^Requires:\s+python3\s*>=\s*{re.escape(py_match.group(1))}$",
            spec,
            re.MULTILINE,
        )
        is not None
    )
    declared_dists = {
        (match.group(1), match.group(2))
        for match in re.finditer(
            r"^Requires:\s+python3dist\(([^)]+)\)\s*>=\s*(\S+)$",
            spec,
            re.MULTILINE,
        )
    }
    assert declared_dists == expected_dists
