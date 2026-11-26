from __future__ import annotations

from datetime import date
from pathlib import Path
import re
from typing import TYPE_CHECKING

import pytest

from doskeep import builder, recipe
from doskeep.builder import BuildError, BuildHost
from doskeep.packaging import rpm

if TYPE_CHECKING:
    from conftest import RecipeWriter, StubTool

pytestmark = pytest.mark.unit


ROOT = Path(__file__).resolve().parents[2]


def test_rpm_escape_doubles_every_percent() -> None:
    assert rpm.rpm_escape("100% %{name} %%") == "100%% %%{name} %%%%"


@pytest.mark.parametrize(
    ("day", "text"),
    [
        (date(2026, 9, 5), "Sat Sep 05 2026"),
        (date(2026, 1, 1), "Thu Jan 01 2026"),
        (date(2024, 2, 29), "Thu Feb 29 2024"),
    ],
)
def test_the_changelog_date_is_the_fixed_english_form(day: date, text: str) -> None:
    assert rpm.changelog_date(day) == text


@pytest.mark.parametrize(
    ("day", "text"),
    [
        (date(2026, 1, 5), "Mon Jan 05 2026"),
        (date(2026, 1, 6), "Tue Jan 06 2026"),
        (date(2026, 1, 7), "Wed Jan 07 2026"),
        (date(2026, 1, 8), "Thu Jan 08 2026"),
        (date(2026, 1, 9), "Fri Jan 09 2026"),
        (date(2026, 1, 10), "Sat Jan 10 2026"),
        (date(2026, 1, 11), "Sun Jan 11 2026"),
    ],
)
def test_the_changelog_date_names_each_weekday(day: date, text: str) -> None:
    assert rpm.changelog_date(day) == text


@pytest.mark.parametrize(
    ("month", "text"),
    [
        (1, "Thu Jan 01 2026"),
        (2, "Sun Feb 01 2026"),
        (3, "Sun Mar 01 2026"),
        (4, "Wed Apr 01 2026"),
        (5, "Fri May 01 2026"),
        (6, "Mon Jun 01 2026"),
        (7, "Wed Jul 01 2026"),
        (8, "Sat Aug 01 2026"),
        (9, "Tue Sep 01 2026"),
        (10, "Thu Oct 01 2026"),
        (11, "Sun Nov 01 2026"),
        (12, "Tue Dec 01 2026"),
    ],
)
def test_the_changelog_date_names_each_month(month: int, text: str) -> None:
    assert rpm.changelog_date(date(2026, month, 1)) == text


def test_the_changelog_date_defaults_to_the_fixed_form() -> None:
    days = "Mon|Tue|Wed|Thu|Fri|Sat|Sun"
    months = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"

    assert re.fullmatch(rf"({days}) ({months}) \d\d \d{{4}}", rpm.changelog_date())


def test_the_spec_escapes_every_value_rpm_parses(write_recipe: RecipeWriter) -> None:
    loaded = recipe.load(
        write_recipe(
            summary="Costs %version dollars",
            license="LicenseRef-%{x}",
            homepage="https://example.com/%7E",
            description="Attack of the %name monsters\n%prep",
        )
    )

    spec = rpm.render_spec(
        loaded, "Ada %{x} <ada@example.com>", icons=False, recipe_icon=False
    )

    assert "Summary:        Costs %%version dollars\n" in spec
    assert "License:        LicenseRef-%%{x}\n" in spec
    assert "URL:            https://example.com/%%7E\n" in spec
    assert "Packager:       Ada %%{x} <ada@example.com>\n" in spec
    assert "Attack of the %%name monsters\n%%prep\n" in spec
    assert "- Ada %%{x} <ada@example.com> - 1.0-1\n" not in spec
    assert " Ada %%{x} <ada@example.com> - 1.0-1\n" in spec


def test_the_spec_names_the_package_paths_and_dependency(
    project_version: str, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(write_recipe(id="dune2", version="1.07"))

    spec = rpm.render_spec(
        loaded, "Ada <ada@example.com>", icons=True, recipe_icon=False
    )

    assert "Name:           doskeep-game-dune2\n" in spec
    assert "Version:        1.07\n" in spec
    assert "License:        LicenseRef-Proprietary-Game-Data\n" in spec
    assert "URL:            https://github.com/michal-b-bozek/doskeep\n" in spec
    assert "BuildArch:      noarch\n" in spec
    assert f"Requires:       doskeep-runtime >= {project_version}\n" in spec
    assert 'exec /usr/bin/doskeep-run dune2 "$@"\n' in spec
    assert "%{_bindir}/doskeep-%{gameid}\n" in spec
    assert "%{_datadir}/doskeep/games/%{gameid}/\n" in spec
    assert "%{_mandir}/man6/doskeep-%{gameid}.6*\n" in spec
    assert "%{_metainfodir}/io.github.michal_b_bozek.doskeep.dune2.metainfo.xml" in spec
    assert "%{_datadir}/icons/hicolor/*/apps/doskeep-%{gameid}.*\n" in spec


def test_no_icon_line_without_icons(write_recipe: RecipeWriter) -> None:
    spec = rpm.render_spec(
        recipe.load(write_recipe()), "x", icons=False, recipe_icon=False
    )

    assert "hicolor/*/apps" not in spec


@pytest.mark.parametrize(
    ("licence", "recipe_icon", "expected"),
    [
        ("LicenseRef-Game", False, "LicenseRef-Game"),
        ("GPL-2.0-only OR Zlib", False, "GPL-2.0-only OR Zlib"),
        ("LicenseRef-Game", True, "LicenseRef-Game AND MIT"),
        ("GPL-2.0-only OR Zlib", True, "(GPL-2.0-only OR Zlib) AND MIT"),
    ],
)
def test_the_licence_adds_mit_only_for_a_shipped_recipes_icon(
    write_recipe: RecipeWriter, licence: str, *, recipe_icon: bool, expected: str
) -> None:
    loaded = recipe.load(write_recipe(license=licence))

    assert rpm.package_license(loaded, recipe_icon=recipe_icon) == expected


def test_the_install_hint_quotes_a_path_for_the_shell() -> None:
    assert rpm.install_command(Path("my out/x.rpm")) == (
        "sudo dnf install 'my out/x.rpm'"
    )


def test_a_missing_build_tool_names_the_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(BuildError, match="install the rpm-build package"):
        rpm.require_tools()


@pytest.fixture
def staged(tmp_path: Path, write_recipe: RecipeWriter) -> tuple[recipe.Recipe, Path]:
    media = tmp_path / "media"
    media.mkdir()
    _ = (media / "DEMO.EXE").write_bytes(b"mz")
    loaded = recipe.load(write_recipe())
    root = builder.stage(
        loaded,
        media,
        tmp_path / "work",
        host=BuildHost(packager="x", profile_dir=media),
    )
    return loaded, root


def test_a_failed_rpmbuild_is_a_build_error(
    tmp_path: Path, stub_tool: StubTool, staged: tuple[recipe.Recipe, Path]
) -> None:
    _ = stub_tool("rpmbuild", "echo 'error: bad spec' >&2; exit 1")
    loaded, root = staged

    with pytest.raises(BuildError, match=r"rpmbuild failed:\nerror: bad spec"):
        _ = rpm.build_package(loaded, root, tmp_path / "work", tmp_path, packager="x")


@pytest.mark.parametrize(
    ("icon", "licence"),
    [
        ("shipped", "LicenseRef-Proprietary-Game-Data AND MIT"),
        ("private", "LicenseRef-Proprietary-Game-Data"),
        ("", "LicenseRef-Proprietary-Game-Data"),
    ],
    ids=["shipped-recipe-icon", "private-recipe-icon", "stock-icon"],
)
@pytest.mark.usefixtures("package_tools")
def test_the_spec_names_mit_only_when_a_shipped_recipes_icon_is_packaged(
    monkeypatch: pytest.MonkeyPatch,
    svg: str,
    tmp_path: Path,
    write_recipe: RecipeWriter,
    icon: str,
    licence: str,
) -> None:
    media = tmp_path / "media"
    media.mkdir()
    _ = (media / "DEMO.EXE").write_bytes(b"mz")
    path = write_recipe()
    if icon:
        _ = path.with_name("icon.svg").write_text(svg, encoding="utf-8")
    if icon == "shipped":
        monkeypatch.setattr(builder, "SHIPPED_RECIPE_DIRS", (path.parent.parent,))
    loaded = recipe.load(path)
    work = tmp_path / "work"
    root = builder.stage(
        loaded, media, work, host=BuildHost(packager="x", profile_dir=media)
    )

    _ = rpm.build_package(loaded, root, work, tmp_path, packager="x")

    spec = (work / "rpmbuild/SPECS/doskeep-game-demo.spec").read_text("utf-8")
    assert f"License:        {licence}\n" in spec
    assert ("hicolor/*/apps" in spec) is bool(icon)
    shipped = icon == "shipped"
    assert ("\n%license LICENSE.icon\n" in spec) is shipped
    assert (root / "LICENSE.icon").is_file() is shipped


def test_the_icon_licence_file_holds_doskeeps_own_licence() -> None:
    about, licence = rpm.RECIPE_ICON_LICENCE_TEXT.split("\n\n", 1)

    assert about.startswith("The icon is the recipe's own, from doskeep")
    assert (
        "Any lettering in it is drawn with letter outlines from fonts under the SIL "
        + "Open Font License, Version 1.1"
    ) in " ".join(about.split())
    assert licence == (ROOT / "LICENSE").read_text(encoding="utf-8")
