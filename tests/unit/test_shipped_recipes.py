from __future__ import annotations

from pathlib import Path
import re
from xml.etree import ElementTree as ET

import pytest

from doskeep import builder, lint, recipe

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]
RECIPES = ROOT / "recipes"
PROFILES = ROOT / "data/profiles"
BASE_CONF = ROOT / "data/base.conf"
SHIPPED = sorted(RECIPES.glob("*/recipe.yaml"))


def settings_in(conf_text: str) -> set[tuple[str, str]]:
    """Return each (section, `key=value`) a config sets, folded."""
    return {
        (line.section, line.assignment)
        for line in lint.scan(conf_text)
        if line.key and line.section
    }


BASE = settings_in(BASE_CONF.read_text(encoding="utf-8"))
SHIPPED_PROFILES = sorted(PROFILES.glob("*.conf"))
each_recipe = pytest.mark.parametrize(
    "path", SHIPPED, ids=[path.parent.name for path in SHIPPED]
)
each_profile = pytest.mark.parametrize(
    "path", SHIPPED_PROFILES, ids=[path.stem for path in SHIPPED_PROFILES]
)


def test_the_shipped_games_are_exactly_these() -> None:
    assert [path.parent.name for path in SHIPPED] == ["dune", "dune2", "polanie"]


@each_recipe
def test_every_shipped_recipe_loads(path: Path) -> None:
    loaded = recipe.load(path)

    # The rules CONTRIBUTING.md#proposing-a-recipe sets for a shipped recipe.
    assert loaded.homepage.startswith("https://en.wikipedia.org/wiki/")
    assert loaded.source_hint
    assert loaded.maturity in {"builds", "plays", "verified"}


NOTICE = ROOT / "NOTICE"
# The comment an icon with lettering names its font in; a purely pictorial
# icon has none.
FONT_CREDIT = "Letter outlines from"
FONT_RE = re.compile(rf"<!-- {FONT_CREDIT} ([^,<>]+), SIL Open Font License 1\.1\. -->")


@each_recipe
def test_every_shipped_recipe_has_a_self_contained_icon(path: Path) -> None:
    icon = path.with_name("icon.svg")
    text = icon.read_text(encoding="utf-8")
    root = ET.fromstring(text)  # noqa: S314  # a file in this repository

    # The builder's own rules for any recipe's icon, `svg_problem` among them.
    assert builder.read_recipe_icon(icon) == (icon.read_bytes(), "")
    # The rules CONTRIBUTING.md#proposing-a-recipe adds for a shipped icon.
    assert root.get("viewBox") == "0 0 128 128"
    assert (root.get("width"), root.get("height")) == ("128", "128")


def licence_copyright() -> str:
    """Return LICENSE's copyright line, the one MIT asks every copy to keep."""
    lines = (ROOT / "LICENSE").read_text(encoding="utf-8").splitlines()
    (line,) = [line for line in lines if line.startswith("Copyright (c) ")]
    return line


@each_recipe
def test_every_shipped_icon_carries_the_licences_copyright_line(path: Path) -> None:
    lines = path.with_name("icon.svg").read_text(encoding="utf-8").splitlines()
    spdx = lines.index("<!-- SPDX-License-Identifier: MIT -->")

    assert lines[spdx + 1] == f"<!-- {licence_copyright()} -->"


# A font in NOTICE's list: a bullet line of the font's name and a full stop,
# then its upstream copyright notice, one indented line each; a "with
# Reserved ..." line is indented further.
NOTICE_FONT_RE = re.compile(r"- (.+)\.")


def notice_font_holders() -> dict[str, list[str]]:
    """Return each font NOTICE lists after the icons paragraph, with its lines.

    The lines are the font's notice lines, each stripped of its indent.
    """
    paragraphs = NOTICE.read_text(encoding="utf-8").split("\n\n")
    (where,) = [i for i, text in enumerate(paragraphs) if "recipes/*/icon.svg" in text]
    holders: dict[str, list[str]] = {}
    lines: list[str] = []
    for line in paragraphs[where + 1].splitlines():
        bullet = NOTICE_FONT_RE.fullmatch(line)
        if bullet:
            lines = holders.setdefault(bullet.group(1), [])
        else:
            assert line.startswith("  "), f"NOTICE: {line!r} is not indented"
            lines.append(line.strip())
    return holders


def notice_fonts() -> set[str]:
    """Return the fonts NOTICE lists."""
    return set(notice_font_holders())


def icon_fonts(path: Path) -> list[str]:
    """Return the fonts a recipe's icon credits, each credit in the exact form."""
    text = path.with_name("icon.svg").read_text(encoding="utf-8")
    fonts = [str(match.group(1)) for match in FONT_RE.finditer(text)]
    assert len(fonts) == text.count(FONT_CREDIT), (
        f"{path.parent.name}/icon.svg: a font credit is not in the exact form"
    )
    return fonts


def test_notice_lists_fonts() -> None:
    assert notice_fonts()


@each_recipe
def test_every_shipped_icons_font_is_one_notice_lists(path: Path) -> None:
    listed = notice_fonts()

    for font in icon_fonts(path):
        assert font in listed, (
            f"{path.parent.name}/icon.svg: {font} is not listed in NOTICE"
        )


@each_recipe
def test_every_shipped_icon_names_its_fonts_holders_as_notice_does(
    path: Path,
) -> None:
    lines = path.with_name("icon.svg").read_text(encoding="utf-8").splitlines()
    holders = notice_font_holders()

    for font in icon_fonts(path):
        (credit,) = [i for i, line in enumerate(lines) if f" {font}, SIL" in line]
        named = " ".join(holders[font])
        assert named
        assert lines[credit + 1].strip() == f"<!-- {font}: {named} -->"


def test_every_font_notice_lists_is_credited_by_an_icon() -> None:
    credited = {font for path in SHIPPED for font in icon_fonts(path)}

    assert notice_fonts() <= credited


def copyright_field(files: str, field: str) -> list[str]:
    """Return a field's lines from the debian/copyright stanza for `files`.

    The lines are the field's first line and its continuation lines, each
    stripped; a continuation line of a lone `.` is an empty line.
    """
    stanzas = (ROOT / "debian/copyright").read_text(encoding="utf-8").split("\n\n")
    (stanza,) = [s for s in stanzas if s.startswith(f"Files: {files}\n")]
    fields = stanza.splitlines()
    start = next(i for i, line in enumerate(fields) if line.startswith(f"{field}: "))
    lines = [fields[start].removeprefix(f"{field}: ")]
    for line in fields[start + 1 :]:
        if not line.startswith(" "):
            break
        lines.append("" if line == " ." else line.strip())
    return lines


def comment_font_holders() -> dict[str, list[str]]:
    """Return each font the icon stanza's Comment lists, with its lines.

    After the Comment's first paragraph, each paragraph is a font's name and
    a full stop, then its notice lines.
    """
    paragraphs: list[list[str]] = [[]]
    for line in copyright_field("recipes/*/icon.svg", "Comment"):
        if line:
            paragraphs[-1].append(line)
        else:
            paragraphs.append([])
    return {font.removesuffix("."): lines for font, *lines in paragraphs[1:]}


def test_debian_copyright_comment_gives_notices_font_notices() -> None:
    assert comment_font_holders() == notice_font_holders()


def test_debian_copyright_gives_the_icons_only_doskeeps_holder() -> None:
    assert copyright_field("recipes/*/icon.svg", "Copyright") == copyright_field(
        "*", "Copyright"
    )
    assert copyright_field("recipes/*/icon.svg", "License") == ["MIT"]


def test_every_shipped_file_is_a_recipe_or_its_icon() -> None:
    files = {
        path.relative_to(RECIPES).as_posix()
        for path in RECIPES.rglob("*")
        if path.is_file()
    }
    folders = [path.parent.name for path in SHIPPED]

    assert files == {
        "AGENTS.md",
        *(f"{folder}/recipe.yaml" for folder in folders),
        *(f"{folder}/icon.svg" for folder in folders),
    }


def test_the_shipped_profiles_are_exactly_the_named_ones() -> None:
    named = {name for path in SHIPPED for name in recipe.load(path).dosbox_profiles}
    shipped = {path.stem for path in PROFILES.glob("*.conf")}

    assert shipped == named


@each_profile
def test_every_shipped_profile_is_a_clean_fragment(path: Path) -> None:
    text = path.read_text(encoding="utf-8")

    assert lint.static_problems(text) == []
    assert settings_in(text)
    assert not settings_in(text) & BASE


def test_the_dualopl2_profile_keeps_the_value_it_was_chosen_for() -> None:
    text = (PROFILES / "dualopl2.conf").read_text(encoding="utf-8")

    assert lint.sources(text, "oplmode = dualopl2")


@each_recipe
def test_no_recipe_repeats_a_base_conf_setting(path: Path) -> None:
    own = settings_in(recipe.load(path).dosbox_conf)

    assert own
    assert not own & BASE


@each_recipe
def test_every_shipped_recipe_composes_cleanly(path: Path) -> None:
    conf = builder.compose_dosbox_conf(recipe.load(path), PROFILES)

    assert lint.static_problems(conf) == []


@each_recipe
def test_every_shipped_recipe_sets_its_speed_with_cpu_cycles_not_cycles(
    path: Path,
) -> None:
    cpu = {
        line.key: line.text.split("=", 1)[1].strip()
        for line in lint.scan(recipe.load(path).dosbox_conf)
        if line.section == "cpu" and line.key
    }

    assert "cycles" not in cpu
    assert cpu["cpu_cycles"].isdigit()
    assert cpu["cpu_cycles_protected"] == "auto"


@each_profile
def test_no_shipped_profile_sets_a_cpu_speed(path: Path) -> None:
    keys = {line.key for line in lint.scan(path.read_text(encoding="utf-8"))}

    assert not keys & {"cycles", "cpu_cycles", "cpu_cycles_protected"}


def test_base_conf_is_clean_and_sets_no_cycles() -> None:
    text = BASE_CONF.read_text(encoding="utf-8")

    assert lint.static_problems(text) == []
    keys = {line.key for line in lint.scan(text)}
    assert not keys & {"cycles", "cpu_cycles", "cpu_cycles_protected"}
