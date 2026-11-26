# SPDX-License-Identifier: MIT
"""Load recipe YAML into typed, validated values.

A recipe describes one game: where its files sit in the media, what to run,
and how to tune DOSBox for it. It never holds game data. This module checks
everything a recipe must satisfy, and reports every bad field against its file
and field; a package format may add checks of its own, such as dpkg's rule for
versions, but nothing downstream repeats these.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import TYPE_CHECKING, Final, Literal, cast

import yaml

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

# Ids and profile names become path components and command names, so they are
# pinned to a pattern that cannot climb out of a directory.
ID_RE: Final = re.compile(r"[a-z0-9][a-z0-9-]*")
# What RPM accepts in a Version tag; dpkg is stricter and checks for itself.
VERSION_RE: Final = re.compile(r"[A-Za-z0-9._+~]+")
DRIVE_RE: Final = re.compile(r"[A-Za-z]")

type MediaType = Literal["tree", "disc"]
type Maturity = Literal["untested", "builds", "plays", "verified"]
MEDIA_TYPES: Final[tuple[MediaType, ...]] = ("tree", "disc")
# In increasing order of confidence; the last two claim a person played it.
MATURITIES: Final[tuple[Maturity, ...]] = ("untested", "builds", "plays", "verified")
PLAYED: Final[frozenset[Maturity]] = frozenset(MATURITIES[2:])

DEFAULT_VERSION: Final = "1.0"
DEFAULT_GENRE: Final = "Game"
DEFAULT_LICENSE: Final = "LicenseRef-Proprietary-Game-Data"
DEFAULT_HOMEPAGE: Final = "https://github.com/michal-b-bozek/doskeep"
APPSTREAM_PREFIX: Final = "io.github.michal_b_bozek.doskeep."

# What `doskeep inspect --draft` writes in the fields it will not guess.
PLACEHOLDER: Final = "TODO"
# Answers to `provenance.verified-by` that name nobody, compared lower-cased.
NOT_A_NAME: Final = frozenset(
    {"none", "null", "true", "false", "yes", "no", "y", "n", "on", "off"}
)

TOP_KEYS: Final = frozenset(
    {
        "id",
        "name",
        "summary",
        "version",
        "longname",
        "year",
        "developer",
        "publisher",
        "genre",
        "icon",
        "license",
        "homepage",
        "description",
        "maturity",
        "provenance",
        "source",
        "media",
        "install",
        "setup",
        "run",
        "dosbox_conf",
        "dosbox_profiles",
    }
)
SECTION_KEYS: Final[Mapping[str, frozenset[str]]] = {
    "source": frozenset({"hint"}),
    "media": frozenset({"type", "image", "root"}),
    "install": frozenset({"drive", "exec", "marker"}),
    "setup": frozenset({"exec", "workdir"}),
    "run": frozenset({"exec", "workdir"}),
    "provenance": frozenset({"verified-by", "media", "date"}),
}
CONTROL_RE: Final = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
# A recipe is a folder named after its id, holding this file and, if it has
# one, its icon.
RECIPE_FILE: Final = "recipe.yaml"
ICON_FILE: Final = "icon.svg"
# Files a person may have meant as recipes, reported when loose in a recipe
# directory.
YAML_SUFFIXES: Final = (".yaml", ".yml")
INT_TAG: Final = "tag:yaml.org,2002:int"
# PyYAML matches from the start of the scalar, so only the end is anchored.
DECIMAL_RE: Final = re.compile(r"[-+]?(?:0|[1-9][0-9]*)$")

type _Resolvers = dict[str | None, list[tuple[str, re.Pattern[str]]]]


def _decimal_ints_only(resolvers: _Resolvers) -> _Resolvers:
    """Return YAML's implicit resolvers with only plain decimal integers as ints."""
    kept = {
        first: [(tag, pattern) for tag, pattern in entries if tag != INT_TAG]
        for first, entries in resolvers.items()
    }
    for first in "-+0123456789":
        kept.setdefault(first, []).append((INT_TAG, DECIMAL_RE))
    return kept


class _RecipeLoader(yaml.SafeLoader):
    """A safe loader that reads only plain decimal integers as numbers.

    YAML 1.1 also reads `010` as octal, `1_0` as ten and `1:30` as ninety;
    each of those stays text here, so it reaches a text field as written.
    """

    # reason: PyYAML's stubs leave its resolver table untyped.
    yaml_implicit_resolvers = _decimal_ints_only(
        cast("_Resolvers", yaml.SafeLoader.yaml_implicit_resolvers)
    )


class RecipeError(Exception):
    """A recipe is malformed; the message names the file and the field."""


@dataclass(frozen=True, kw_only=True)
class Media:
    """Where the game sits in the media: a directory tree or a disc image."""

    type: MediaType = "tree"
    image: str = ""
    root: str = ""


@dataclass(frozen=True, kw_only=True)
class Program:
    """A DOS program to start, optionally from a directory on C:."""

    program: str
    workdir: str = ""


@dataclass(frozen=True, kw_only=True)
class Install:
    """The game's own DOS installer and the file proving it ran."""

    program: str
    marker: str
    drive: str = "D"


@dataclass(frozen=True, kw_only=True)
class Recipe:
    """One validated recipe, with every default filled in."""

    id: str
    name: str
    summary: str
    path: Path
    run: Program
    version: str = DEFAULT_VERSION
    longname: str = ""
    year: int | None = None
    developer: str = ""
    publisher: str = ""
    genre: str = DEFAULT_GENRE
    icon: str = ""
    license: str = DEFAULT_LICENSE
    homepage: str = DEFAULT_HOMEPAGE
    description: str = ""
    source_hint: str = ""
    media: Media = field(default_factory=Media)
    install: Install | None = None
    setup: Program | None = None
    dosbox_conf: str = ""
    dosbox_profiles: tuple[str, ...] = ()
    maturity: Maturity = "untested"
    provenance: Mapping[str, str] = field(default_factory=dict[str, str])

    @property
    def package_name(self) -> str:
        """The name of the package this recipe builds."""
        return f"doskeep-game-{self.id}"

    @property
    def command(self) -> str:
        """The command the package installs to start the game."""
        return f"doskeep-{self.id}"

    @property
    def appstream_id(self) -> str:
        """The AppStream component id of the package."""
        return f"{APPSTREAM_PREFIX}{self.id}"

    @property
    def display_name(self) -> str:
        """The title to show a person: the long name when there is one."""
        return self.longname or self.name


class _Fields:
    """Typed reads from one YAML mapping, each failure naming file and field."""

    def __init__(self, data: Mapping[str, object], where: Path, prefix: str) -> None:
        self.data = data
        self.where = where
        self.prefix = prefix

    def fail(self, key: str, problem: str) -> RecipeError:
        return RecipeError(f"{self.where}: {self.prefix}{key}: {problem}")

    def check_keys(self, allowed: frozenset[str]) -> None:
        unknown = sorted(set(self.data) - allowed)
        if unknown:
            raise self.fail(unknown[0], "unknown field")

    def text(self, key: str, default: str = "", *, multiline: bool = False) -> str:
        """Read a text field; absent or blank gives `default`."""
        value = self.data.get(key)
        if value is None:
            return default
        shape = _shape(value)
        if isinstance(value, bool | dict | list):
            raise self.fail(key, f"must be text, not {shape}")
        if isinstance(value, float):
            # YAML reads `1.10` as the number 1.1, so the text is already lost.
            raise self.fail(
                key,
                f"must be text, not the number {value}, since YAML reads 1.10 "
                + f'as 1.1; quote it as written, as in {key}: "1.10"',
            )
        text = str(value).strip()
        if not multiline and CONTROL_RE.search(text):
            raise self.fail(key, "must be one line of text")
        return text or default

    def required(self, key: str) -> str:
        text = self.text(key)
        if not text:
            raise self.fail(key, "is required")
        return text

    def integer(self, key: str) -> int | None:
        value = self.data.get(key)
        if value is None:
            return None
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        # Text counts only when it is a plain integer as the loader reads one:
        # int() alone would also take `1_992`, `01992` and non-ASCII digits.
        if isinstance(value, str) and DECIMAL_RE.fullmatch(value.strip()):
            return int(value)
        raise self.fail(key, f"must be a whole number, not {value!r}")

    def section(self, key: str) -> _Fields | None:
        """Read a nested block; absent or empty gives None."""
        value = self.data.get(key)
        if value is None or value in ("", {}):
            return None
        mapping = _as_mapping(value)
        if mapping is None:
            raise self.fail(key, f"must be a block of fields, not {_shape(value)}")
        nested = _Fields(mapping, self.where, f"{self.prefix}{key}.")
        nested.check_keys(SECTION_KEYS[key])
        for name, item in nested.data.items():
            shape = _shape(item)
            if isinstance(item, dict | list):
                raise nested.fail(name, f"must be a single value, not {shape}")
        return nested

    def names(self, key: str) -> tuple[str, ...]:
        """Read a list of names; a bare name is a list of one."""
        value = self.data.get(key)
        if value is None:
            return ()
        if not isinstance(value, str | list):
            raise self.fail(key, "must be a list of names")
        # reason: a YAML list holds anything; each item is checked below.
        items: list[object] = (
            [value] if isinstance(value, str) else cast("list[object]", value)
        )
        names: list[str] = []
        for item in items:
            if not isinstance(item, str) or not item.strip():
                raise self.fail(key, f"entries must be names, not {item!r}")
            names.append(item.strip())
        return tuple(names)


def _as_mapping(value: object) -> dict[str, object] | None:
    """Return a YAML mapping with its keys as text, or None if it is not one."""
    if not isinstance(value, dict):
        return None
    # reason: isinstance proved a dict; its YAML keys and values are anything.
    items = cast("dict[object, object]", value)
    return {str(key): item for key, item in items.items()}


def _shape(value: object) -> str:
    """Name the YAML shape of a value for a message."""
    if isinstance(value, dict):
        return "a block"
    if isinstance(value, list):
        return "a list"
    return type(value).__name__


def _parse(text: str) -> object:
    """Parse one YAML document with `_RecipeLoader`."""
    # reason: get_single_data is typed Any; naming it object forces checks.
    return cast("object", _RecipeLoader(text).get_single_data())


def load(path: Path) -> Recipe:
    """Read one recipe file and return it validated and defaulted.

    Raises:
        RecipeError: the file is missing, unreadable or malformed.
    """
    try:
        parsed = _parse(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RecipeError(f"no such recipe: {path}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise RecipeError(f"{path}: unreadable recipe: {exc}") from None
    # PyYAML builds dates with datetime, so `date: 2026-02-30` arrives as a
    # plain ValueError rather than a YAMLError.
    except (yaml.YAMLError, ValueError) as exc:
        raise RecipeError(f"{path}: invalid YAML: {exc}") from None
    mapping = _as_mapping(parsed)
    if mapping is None:
        raise RecipeError(f"{path}: expected a block of fields at the top level")
    top = _Fields(mapping, path, "")
    top.check_keys(TOP_KEYS)

    game_id = top.required("id")
    if game_id != PLACEHOLDER and not ID_RE.fullmatch(game_id):
        raise top.fail("id", "must be lowercase letters, digits and dashes")
    _check_folder_name(path, game_id)
    media = _media(top)
    recipe = Recipe(
        id=game_id,
        name=top.required("name"),
        summary=top.required("summary"),
        path=path,
        run=_run(top),
        version=top.text("version", DEFAULT_VERSION),
        longname=top.text("longname"),
        year=top.integer("year"),
        developer=top.text("developer"),
        publisher=top.text("publisher"),
        genre=top.text("genre", DEFAULT_GENRE),
        icon=top.text("icon"),
        license=top.text("license", DEFAULT_LICENSE),
        homepage=top.text("homepage", DEFAULT_HOMEPAGE),
        description=top.text("description", multiline=True),
        source_hint=_source_hint(top),
        media=media,
        install=_install(top, media),
        setup=_setup(top),
        dosbox_conf=_dosbox_conf(top),
        dosbox_profiles=_profiles(top),
        maturity=_maturity(top),
        provenance=_provenance(top),
    )
    _validate(recipe, top)
    return recipe


def recipe_name(path: Path) -> str:
    """Return the name a recipe file is found by: its folder's name."""
    return path.absolute().parent.name


def _check_folder_name(path: Path, game_id: str) -> None:
    # `find` looks a recipe up by its folder's name and `list` shows its id,
    # so the two must be the same name.
    if game_id == PLACEHOLDER:
        return
    if path.name != RECIPE_FILE:
        raise RecipeError(
            f"{path}: a recipe is a folder named after its id; "
            + f"save this file as {game_id}/{RECIPE_FILE}"
        )
    folder = recipe_name(path)
    if folder != game_id:
        raise RecipeError(
            f"{path}: id: folder {folder} holds id {game_id!r}; "
            + f"name the folder {game_id}"
        )


def _source_hint(top: _Fields) -> str:
    source = top.section("source")
    return "" if source is None else source.text("hint", multiline=True)


def _media(top: _Fields) -> Media:
    media = top.section("media")
    if media is None:
        return Media()
    kind = media.text("type", "tree")
    for known in MEDIA_TYPES:
        if kind == known:
            return Media(type=known, image=media.text("image"), root=media.text("root"))
    raise media.fail("type", f"must be one of {', '.join(MEDIA_TYPES)}")


def _run(top: _Fields) -> Program:
    block = top.section("run")
    if block is None:
        raise top.fail("run.exec", "is required (the DOS program to start)")
    return Program(program=block.required("exec"), workdir=block.text("workdir"))


def _setup(top: _Fields) -> Program | None:
    block = top.section("setup")
    if block is None:
        return None
    return Program(program=block.required("exec"), workdir=block.text("workdir"))


def _install(top: _Fields, media: Media) -> Install | None:
    block = top.section("install")
    if block is None:
        return None
    if media.type != "disc":
        # A tree game is copied to C: as it is, and no disc is mounted for an
        # installer to run from, so an install block could never work.
        raise top.fail(
            "install",
            "is only for a disc game: a tree game is copied to C: as it is, "
            + "and has no disc for an installer to run from",
        )
    program = block.required("exec")
    drive = block.text("drive", "D")
    if not DRIVE_RE.fullmatch(drive):
        raise block.fail("drive", "must be one drive letter")
    marker = block.text("marker")
    if not marker:
        raise block.fail(
            "marker", "is required: a file the installer leaves on C: when it is done"
        )
    return Install(program=program, marker=marker, drive=drive.upper())


def _dosbox_conf(top: _Fields) -> str:
    value = top.data.get("dosbox_conf")
    if value is None:
        return ""
    if not isinstance(value, str):
        raise top.fail(
            "dosbox_conf",
            "must be a block of DOSBox settings written `dosbox_conf: |`, "
            + f"not {_shape(value)}",
        )
    conf = value.strip()
    if conf and "\n" not in conf and "=" in conf and "[" in conf:
        raise top.fail(
            "dosbox_conf",
            "is one line, which is what `dosbox_conf: >` does; "
            + "write `dosbox_conf: |` to keep the line breaks",
        )
    return conf


def _profiles(top: _Fields) -> tuple[str, ...]:
    names = top.names("dosbox_profiles")
    for name in names:
        if ID_RE.fullmatch(name):
            continue
        hint = (
            "the .conf suffix is added for you"
            if name.endswith(".conf")
            else "a profile is named with lowercase letters, digits and dashes"
        )
        raise top.fail("dosbox_profiles", f"bad entry {name!r} ({hint})")
    return names


def _maturity(top: _Fields) -> Maturity:
    value = top.text("maturity", "untested")
    for known in MATURITIES:
        if value == known:
            return known
    raise top.fail("maturity", f"must be one of {', '.join(MATURITIES)}")


def _provenance(top: _Fields) -> dict[str, str]:
    block = top.section("provenance")
    if block is None:
        return {}
    return {key: block.text(key) for key in block.data}


def names_somebody(answer: str) -> bool:
    """Tell whether a `verified-by` answer names a person.

    Returns:
        False for every YAML yes, no and null spelling, and for an answer
        with no letter in it, such as a year.
    """
    text = answer.strip()
    return text.lower() not in NOT_A_NAME and any(char.isalpha() for char in text)


def _validate(recipe: Recipe, top: _Fields) -> None:
    unfilled = [
        name for name, value in _drafted_fields(recipe) if value.strip() == PLACEHOLDER
    ]
    if unfilled:
        raise RecipeError(
            f"{recipe.path}: {', '.join(unfilled)}: still a drafted {PLACEHOLDER}; "
            + "fill these in from the game itself"
        )
    if recipe.maturity in PLAYED and not names_somebody(
        recipe.provenance.get("verified-by", "")
    ):
        raise top.fail(
            "provenance.verified-by",
            f"must say who played it, since maturity is {recipe.maturity!r}; "
            + "use 'builds' if nobody has",
        )
    if recipe.media.type == "disc":
        if not recipe.media.image:
            raise top.fail("media.image", "is required when media.type is 'disc'")
        if recipe.install is None:
            raise top.fail(
                "install.exec",
                "is required for a disc game: the DOS installer that copies it to C:",
            )
    if not VERSION_RE.fullmatch(recipe.version):
        raise top.fail("version", f"{recipe.version!r} is not a valid package version")
    if recipe.year is not None and recipe.year < 1:
        raise top.fail("year", f"must be a year such as 1993, not {recipe.year}")
    if any(char.isspace() for char in recipe.homepage):
        # rpm reads its URL tag as a single token.
        raise top.fail("homepage", "must be one address, with no spaces")


def _drafted_fields(recipe: Recipe) -> Iterator[tuple[str, str]]:
    """Name every text field a person fills in, with its value."""
    yield "id", recipe.id
    yield "name", recipe.name
    yield "summary", recipe.summary
    yield "version", recipe.version
    yield "longname", recipe.longname
    yield "developer", recipe.developer
    yield "publisher", recipe.publisher
    yield "genre", recipe.genre
    yield "icon", recipe.icon
    yield "license", recipe.license
    yield "homepage", recipe.homepage
    yield "description", recipe.description
    yield "source.hint", recipe.source_hint
    yield "media.image", recipe.media.image
    yield "media.root", recipe.media.root
    if recipe.install is not None:
        yield "install.exec", recipe.install.program
        yield "install.marker", recipe.install.marker
    yield "run.exec", recipe.run.program
    yield "run.workdir", recipe.run.workdir
    if recipe.setup is not None:
        yield "setup.exec", recipe.setup.program
        yield "setup.workdir", recipe.setup.workdir
    yield "dosbox_conf", recipe.dosbox_conf
    for key, value in recipe.provenance.items():
        yield f"provenance.{key}", value


def find(name: str, dirs: Sequence[Path]) -> Path:
    """Resolve a recipe name or path to its `recipe.yaml`.

    A path to a file, or to a folder holding `recipe.yaml`, is taken as
    given; a bare name is looked up as `<name>/recipe.yaml` in each
    directory in turn.

    Raises:
        RecipeError: no directory holds the recipe.
    """
    candidate = Path(name)
    if candidate.is_file():
        return candidate
    if (candidate / RECIPE_FILE).is_file():
        return candidate / RECIPE_FILE
    for directory in dirs:
        path = directory / name / RECIPE_FILE
        if path.is_file():
            return path
    searched = ", ".join(str(d) for d in dirs) or "nowhere"
    raise RecipeError(f"no recipe {name!r} (looked in: {searched})")


def load_all(directory: Path) -> tuple[list[Recipe], list[str]]:
    """Load every recipe in a directory, collecting the ones that fail.

    Each folder in the directory is a recipe, `<id>/recipe.yaml`. A folder
    without that file, or a YAML file loose in the directory, is reported;
    any other file is ignored.

    Returns:
        The recipes that loaded, and one message for each that did not.
    """
    loaded: list[Recipe] = []
    problems: list[str] = []
    try:
        entries = sorted(directory.iterdir())
    except OSError as exc:
        return [], [f"{directory}: unreadable recipe directory: {exc}"]
    for entry in entries:
        if entry.is_dir():
            if not (entry / RECIPE_FILE).is_file():
                problems.append(f"{entry}: no {RECIPE_FILE} in this folder")
                continue
            try:
                loaded.append(load(entry / RECIPE_FILE))
            except RecipeError as exc:
                problems.append(str(exc))
        elif entry.suffix in YAML_SUFFIXES:
            problems.append(
                f"{entry}: recipes are folders: save it as <id>/{RECIPE_FILE}"
            )
    return loaded, problems
