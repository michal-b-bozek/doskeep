from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import tomllib
from typing import TYPE_CHECKING, Final, Protocol, cast

import pytest
import yaml

from doskeep import recipe

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

# Variables doskeep reads, cleared before every test so the developer's own
# environment cannot change a result.
READ_VARIABLES = (
    "DOSKEEP_RECIPE_DIR",
    "DOSKEEP_PROFILE_DIR",
    "DOSKEEP_GAMES_DIR",
    "DOSKEEP_BASE_CONF",
    "DOSKEEP_DOSBOX",
    "DOSKEEP_LOG_LEVEL",
    "DEBFULLNAME",
    "DEBEMAIL",
    "NAME",
    "EMAIL",
)

MINIMAL: dict[str, object] = {
    "id": "demo",
    "name": "Demo",
    "summary": "A demonstration game",
    "run": {"exec": "DEMO.EXE"},
}

UNPRIVILEGED: Final = "needs_unprivileged"

ROOT: Final = Path(__file__).resolve().parents[2]


class RecipeWriter(Protocol):
    def __call__(self, text: str | None = None, /, **fields: object) -> Path: ...


class Touch(Protocol):
    def __call__(self, path: Path, data: bytes = b"x") -> Path: ...


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        f"{UNPRIVILEGED}: relies on file modes denying access, which root ignores",
    )


def pytest_sessionstart(session: pytest.Session) -> None:
    """Refuse to run as root in CI, where skipped tests would go unnoticed."""
    del session
    if os.environ.get("CI") and os.geteuid() == 0:
        pytest.exit(
            "the unit suite must not run as root in CI: root ignores file modes, "
            + f"so every test marked {UNPRIVILEGED} would be skipped",
            returncode=pytest.ExitCode.USAGE_ERROR,
        )


def pytest_runtest_setup(item: pytest.Item) -> None:
    if item.get_closest_marker(UNPRIVILEGED) is not None and os.geteuid() == 0:
        pytest.skip("root ignores the file modes this test relies on")


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run every test in its own directory with doskeep's settings unset.

    Temporary directories, such as build and inspect trees, go to `scratch`
    in the test's own directory, so a test can check what was left behind.
    """
    for name in READ_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "home/.local/share"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "home/.config"))
    monkeypatch.chdir(tmp_path)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    assert os.environ["HOME"].startswith(str(tmp_path))


def _touch(path: Path, data: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_bytes(data)
    return path


@pytest.fixture
def touch() -> Touch:
    """Return a writer of a file, with its parents, holding some bytes."""
    return _touch


def _files_under(root: Path) -> list[str]:
    return sorted(
        p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()
    )


@pytest.fixture
def project_version() -> str:
    """Return the version pyproject.toml states, which the running doskeep reports."""
    with (ROOT / "pyproject.toml").open("rb") as file:
        config: dict[str, dict[str, str]] = tomllib.load(file)
    return config["project"]["version"]


@pytest.fixture
def svg() -> str:
    """Return the smallest SVG a recipe's own icon can be."""
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"/>\n'


@pytest.fixture
def files_under() -> Callable[[Path], list[str]]:
    """Return a lister of the files under a directory, as sorted relative paths."""
    return _files_under


@pytest.fixture
def scratch_left(tmp_path: Path) -> Callable[[], list[str]]:
    """Return a lister of what is left in the test's temporary directory."""

    def left() -> list[str]:
        return sorted(path.name for path in (tmp_path / "scratch").iterdir())

    return left


def _no_home() -> Path:
    raise RuntimeError("Could not determine home directory.")


@pytest.fixture
def no_home() -> Callable[[], Path]:
    """Return a stand-in for Path.home on a machine where the user has none."""
    return _no_home


@pytest.fixture
def profiles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write two DOSBox profiles, and point DOSKEEP_PROFILE_DIR at them.

    `dualopl2.conf` ends without a newline, as a hand-written file may.
    """
    directory = tmp_path / "profiles"
    directory.mkdir()
    _ = (directory / "ega.conf").write_text("[dosbox]\nmachine = ega\n", "utf-8")
    _ = (directory / "dualopl2.conf").write_text(
        "[sblaster]\noplmode = dualopl2", "utf-8"
    )
    monkeypatch.setenv("DOSKEEP_PROFILE_DIR", str(directory))
    return directory


# A top-level `id:` line holding a valid id, bare or quoted, with an optional
# comment after it, as `doskeep inspect --draft` writes it.
ID_LINE: Final = re.compile(
    rf"^id:[ \t]*([\"']?)({recipe.ID_RE.pattern})\1(?:[ \t]+#.*)?[ \t]*$", re.MULTILINE
)


def _folder_name_for(text: str) -> str:
    """Return the id a recipe's text holds, or `recipe` when it holds no valid one."""
    found = ID_LINE.search(text)
    return found.group(2) if found else "recipe"


@pytest.fixture
def write_recipe(tmp_path: Path) -> RecipeWriter:
    """Write a recipe: raw YAML text, or the minimal recipe plus fields.

    A field given as None is left out of the minimal recipe. Each recipe is
    written as `<id>/recipe.yaml`, as `load` asks, in a directory of its own,
    and the path of its `recipe.yaml` is returned.
    """
    counter = iter(range(1_000_000))

    def write(text: str | None = None, /, **fields: object) -> Path:
        directory = tmp_path / "written-recipes" / str(next(counter))
        if text is None:
            data = {**MINIMAL, **fields}
            text = yaml.safe_dump(
                {key: value for key, value in data.items() if value is not None}
            )
        path = directory / _folder_name_for(text) / "recipe.yaml"
        path.parent.mkdir(parents=True)
        _ = path.write_text(text, encoding="utf-8")
        return path

    return write


# The sections the stub DOSBox below knows, as DOSBox Staging names them.
SECTIONS = (
    "sdl",
    "dosbox",
    "render",
    "cpu",
    "mixer",
    "sblaster",
    "speaker",
    "mouse",
    "autoexec",
)

# A stand-in for DOSBox: it reads every --conf file, complains about the
# settings it was told are bad (and about the probe setting) the way DOSBox
# does, prints whatever else it was told to say, and records each call.
STUB = """#!{python} -I
import json, os, sys
from pathlib import Path

me = Path(sys.argv[0])
spec = json.loads(me.with_suffix(".json").read_text())
with me.with_suffix(".log").open("a") as log:
    log.write(json.dumps({{"argv": sys.argv[1:], "env": dict(os.environ)}}) + "\\n")
args = sys.argv[1:]
for conf in [args[i + 1] for i, a in enumerate(args) if a == "--conf"]:
    section = None
    for raw in Path(conf).read_text().splitlines():
        line = raw.strip()
        if not line or line[0] in "#%":
            continue
        if line.startswith("["):
            name = line[1 : line.find("]")].lower()
            if name in spec["sections"]:
                section = name
            continue
        if section in (None, "autoexec") or "=" not in line:
            continue
        key = line.split("=", 1)[0].strip()
        if key.lower() in spec["bad"] or key.startswith("doskeep_probe"):
            print(f"CONFIG: Invalid option '{{key}}'")
sys.stdout.write(spec["say"])
sys.stdout.flush()
if spec["status"] < 0:
    os.kill(os.getpid(), -spec["status"])
sys.exit(spec["status"])
"""


@dataclass(frozen=True)
class Dosbox:
    """A stub DOSBox on disk and the calls it has recorded."""

    path: Path

    def calls(self) -> list[dict[str, object]]:
        log = self.path.with_suffix(".log")
        if not log.exists():
            return []
        lines = log.read_text(encoding="utf-8").splitlines()
        # reason: json.loads is typed Any; the stub writes one object per line.
        return [cast("dict[str, object]", json.loads(line)) for line in lines]

    def argvs(self) -> list[list[str]]:
        # reason: the stub records its argv as a list of strings.
        return [cast("list[str]", call["argv"]) for call in self.calls()]

    def envs(self) -> list[dict[str, str]]:
        # reason: the stub records its environment as strings to strings.
        return [cast("dict[str, str]", call["env"]) for call in self.calls()]


class DosboxMaker(Protocol):
    def __call__(
        self,
        *,
        bad: Iterable[str] = (),
        say: str = "",
        status: int = 0,
        sections: Iterable[str] = SECTIONS,
        name: str = "dosbox-stub",
    ) -> Dosbox: ...


@pytest.fixture
def make_dosbox(tmp_path: Path) -> DosboxMaker:
    """Write a stub DOSBox and return it."""

    def make(
        *,
        bad: Iterable[str] = (),
        say: str = "",
        status: int = 0,
        sections: Iterable[str] = SECTIONS,
        name: str = "dosbox-stub",
    ) -> Dosbox:
        directory = tmp_path / "bin"
        directory.mkdir(exist_ok=True)
        path = directory / name
        _ = path.write_text(STUB.format(python=sys.executable), encoding="utf-8")
        path.chmod(0o755)
        spec = {
            "bad": [key.lower() for key in bad],
            "say": say,
            "status": status,
            "sections": list(sections),
        }
        _ = path.with_suffix(".json").write_text(json.dumps(spec), encoding="utf-8")
        return Dosbox(path)

    return make


# Stand-ins for the package build tools: rpmbuild writes the spec where the
# RPM would go, named as rpmbuild names it, and dpkg-deb writes the control
# file in place of the deb. Both record their arguments.
FAKE_RPMBUILD = """echo "$@" >> "$0.log"
top="${3#_topdir }"
name=$(sed -n 's/^Name: *//p' "$4")
version=$(sed -n 's/^Version: *//p' "$4")
mkdir -p "$top/RPMS/noarch"
cp "$4" "$top/RPMS/noarch/$name-$version-1.noarch.rpm"
"""
FAKE_DPKG_DEB = """echo "$@" >> "$0.log"
cp "$3/DEBIAN/control" "$4"
"""


class StubTool(Protocol):
    def __call__(self, name: str, script: str) -> Path: ...


@pytest.fixture
def stub_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> StubTool:
    """Return a writer of shell-script stand-ins for commands doskeep runs.

    The stand-ins' directory goes first on PATH, before the system's.
    """
    directory = tmp_path / "tools"
    directory.mkdir()
    monkeypatch.setenv("PATH", f"{directory}:/usr/bin:/bin")

    def write(name: str, script: str) -> Path:
        tool = directory / name
        _ = tool.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
        tool.chmod(0o755)
        return tool

    return write


@pytest.fixture
def package_tools(stub_tool: StubTool) -> Path:
    """Put stub rpmbuild and dpkg-deb first on PATH; return their directory."""
    _ = stub_tool("rpmbuild", FAKE_RPMBUILD)
    return stub_tool("dpkg-deb", FAKE_DPKG_DEB).parent
