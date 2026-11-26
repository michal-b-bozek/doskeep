from __future__ import annotations

import configparser
from datetime import UTC, datetime
import gzip
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from doskeep import builder, recipe
from doskeep.builder import BuildError, BuildHost
from doskeep.packaging import deb

if TYPE_CHECKING:
    from collections.abc import Callable

    from conftest import RecipeWriter, StubTool

pytestmark = pytest.mark.unit


def parse_stanza(text: str) -> dict[str, str]:
    """Parse one deb control stanza: continuation lines join their field."""
    fields: dict[str, str] = {}
    name = ""
    for line in text.splitlines():
        if line.startswith(" "):
            fields[name] += "\n" + line[1:]
        else:
            name, _, value = line.partition(":")
            assert name not in fields, f"{name} appears twice"
            fields[name] = value.strip()
    return fields


def desktop_entry(text: str) -> dict[str, str]:
    """Parse a desktop entry's one group into its keys and values."""
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    parser.read_string(text)
    pairs: list[tuple[str, str]] = parser.items("Desktop Entry")
    # Keys come back folded to lower case; the entry's own spelling is kept.
    spelled = {line.split("=", 1)[0] for line in text.splitlines() if "=" in line}
    by_fold = {key.lower(): key for key in spelled}
    return {by_fold[key]: value for key, value in pairs}


def test_the_description_body_is_indented_and_blank_lines_are_dots() -> None:
    assert deb.format_description("One\n line", "First\n\n  Indented\n") == (
        "One line\n First\n .\n   Indented"
    )
    assert deb.format_description("  ", "x").startswith("(no summary)\n")


def test_control_carries_the_fields_dpkg_and_apt_read(
    project_version: str, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(
        write_recipe(
            homepage="https://en.wikipedia.org/wiki/Dune_II",
            description="Para one.\n\nPackage: evil\n",
            version="1.07",
        )
    )

    control = deb.render_control(loaded, 42, "Ada <ada@example.com>")

    fields = parse_stanza(control)
    assert list(fields) == [
        "Package",
        "Version",
        "Section",
        "Priority",
        "Architecture",
        "Depends",
        "Installed-Size",
        "Maintainer",
        "Homepage",
        "Description",
    ]
    assert fields["Package"] == "doskeep-game-demo"
    assert fields["Version"] == "1.07"
    assert fields["Section"] == "games"
    assert fields["Architecture"] == "all"
    assert fields["Depends"] == f"doskeep-runtime (>= {project_version})"
    assert fields["Installed-Size"] == "42"
    assert fields["Maintainer"] == "Ada <ada@example.com>"
    assert fields["Homepage"] == "https://en.wikipedia.org/wiki/Dune_II"


def test_the_description_cannot_start_another_field(
    write_recipe: RecipeWriter,
) -> None:
    loaded = recipe.load(write_recipe(description="Para one.\n\nPackage: evil\n"))

    fields = parse_stanza(deb.render_control(loaded, 1, "x"))

    assert fields["Package"] == "doskeep-game-demo"
    assert fields["Description"].splitlines() == [
        "A demonstration game",
        "Para one.",
        ".",
        "Package: evil",
        ".",
        "This package was assembled locally by doskeep from media supplied by",
        "the person who built it. It is not redistributable.",
    ]


@pytest.mark.parametrize("version", ["1.0", "1.07", "2+dfsg", "1~beta"])
def test_versions_dpkg_accepts_pass(write_recipe: RecipeWriter, version: str) -> None:
    deb.check_recipe(recipe.load(write_recipe(version=version)))


@pytest.mark.parametrize("version", ["beta", "1_0"])
def test_a_version_dpkg_refuses_is_named_before_the_build(
    write_recipe: RecipeWriter, version: str
) -> None:
    rule = "starts with a digit and holds only letters, digits and \\. \\+ ~"
    with pytest.raises(
        BuildError, match=f"version: '{version}' cannot be used in a deb, where.*{rule}"
    ):
        deb.check_recipe(recipe.load(write_recipe(version=version)))


def test_installed_size_counts_whole_kib_per_file(tmp_path: Path) -> None:
    _ = (tmp_path / "a").write_bytes(b"x")
    _ = (tmp_path / "b").write_bytes(b"x" * 1025)
    (tmp_path / "empty").mkdir()

    assert deb.installed_size_kib(tmp_path) == 3
    assert deb.installed_size_kib(tmp_path / "empty") == 0


@pytest.mark.parametrize(
    ("fields", "notice"),
    [
        ({"year": 1992, "developer": "Westwood"}, "1992 Westwood"),
        ({"publisher": "Virgin"}, "Virgin"),
        ({"year": 1996}, "1996 the rights holders of Demo"),
        ({}, "the rights holders of Demo"),
    ],
)
def test_the_copyright_names_who_holds_the_rights(
    write_recipe: RecipeWriter, fields: dict[str, object], notice: str
) -> None:
    assert deb.copyright_notice(recipe.load(write_recipe(**fields))) == notice


def test_the_changelog_date_is_rfc_2822_in_english() -> None:
    moment = datetime(2026, 9, 5, 14, 3, 9, tzinfo=UTC)

    assert deb.changelog_date(moment) == "Sat, 05 Sep 2026 14:03:09 +0000"


def test_the_install_hint_gives_apt_a_path() -> None:
    assert deb.install_command(Path("out/x.deb")) == "sudo apt install ./out/x.deb"
    assert deb.install_command(Path("/srv/x.deb")) == "sudo apt install /srv/x.deb"
    assert deb.install_command(Path("my out/x.deb")) == (
        "sudo apt install './my out/x.deb'"
    )


def stage_demo(tmp_path: Path, loaded: recipe.Recipe, *, icon: bool = False) -> Path:
    media = tmp_path / "media"
    media.mkdir()
    _ = (media / "DEMO.EXE").write_bytes(b"mz")
    if icon:
        from PIL import Image  # noqa: PLC0415

        Image.new("RGBA", (32, 32)).save(media / "DEMO.PNG")
    host = BuildHost(packager="x", profile_dir=media)
    return builder.stage(loaded, media, tmp_path / "work", host=host)


def test_the_layout_puts_the_command_in_usr_games(
    files_under: Callable[[Path], list[str]], tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(write_recipe(icon="demo.png"))
    root = tmp_path / "deb"

    deb.lay_out(loaded, stage_demo(tmp_path, loaded, icon=True), root, "Ada <a@b>")

    assert files_under(root) == [
        "usr/games/doskeep-demo",
        "usr/share/applications/doskeep-demo.desktop",
        "usr/share/doc/doskeep-game-demo/changelog.gz",
        "usr/share/doc/doskeep-game-demo/copyright",
        "usr/share/doskeep/games/demo/data/DEMO.EXE",
        "usr/share/doskeep/games/demo/data/DEMO.PNG",
        "usr/share/doskeep/games/demo/dosbox.conf",
        "usr/share/doskeep/games/demo/game.ini",
        "usr/share/icons/hicolor/32x32/apps/doskeep-demo.png",
        "usr/share/man/man6/doskeep-demo.6.gz",
        "usr/share/metainfo/io.github.michal_b_bozek.doskeep.demo.metainfo.xml",
    ]
    wrapper = root / "usr/games/doskeep-demo"
    assert wrapper.stat().st_mode & 0o777 == 0o755
    assert wrapper.read_text(encoding="utf-8") == (
        '#!/bin/sh\nexec /usr/bin/doskeep-run demo "$@"\n'
    )
    entry = (root / "usr/share/applications/doskeep-demo.desktop").read_text("utf-8")
    fields = desktop_entry(entry)
    assert fields["Exec"] == "/usr/games/doskeep-demo"
    assert fields["TryExec"] == "/usr/games/doskeep-demo"


def test_the_layout_carries_a_recipes_scalable_icon(
    svg: str, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    path = write_recipe()
    _ = path.with_name("icon.svg").write_text(svg, encoding="utf-8")
    loaded = recipe.load(path)
    root = tmp_path / "deb"

    deb.lay_out(loaded, stage_demo(tmp_path, loaded), root, "x")

    icon = root / "usr/share/icons/hicolor/scalable/apps/doskeep-demo.svg"
    assert icon.read_text(encoding="utf-8") == svg
    entry = (root / "usr/share/applications/doskeep-demo.desktop").read_text("utf-8")
    assert desktop_entry(entry)["Icon"] == "doskeep-demo"


def test_no_icon_directory_without_icons(
    tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(write_recipe())

    deb.lay_out(loaded, stage_demo(tmp_path, loaded), tmp_path / "deb", "x")

    assert not (tmp_path / "deb/usr/share/icons").exists()


def copyright_stanzas(root: Path) -> list[dict[str, str]]:
    text = (root / "usr/share/doc/doskeep-game-demo/copyright").read_text("utf-8")
    return [parse_stanza(stanza) for stanza in text.split("\n\n")]


def test_the_documents_debian_requires_are_shipped(
    tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(write_recipe(year=1992, developer="Cryo"))
    root = tmp_path / "deb"

    deb.lay_out(loaded, stage_demo(tmp_path, loaded), root, "Ada <ada@example.com>")

    docs = root / "usr/share/doc/doskeep-game-demo"
    header, files = copyright_stanzas(root)
    assert header["Upstream-Name"] == "Demo"
    assert files["Files"] == "*"
    assert files["Copyright"] == "1992 Cryo"
    assert files["License"].splitlines()[0] == "LicenseRef-Proprietary-Game-Data"
    changelog = gzip.decompress((docs / "changelog.gz").read_bytes()).decode()
    assert changelog.startswith("doskeep-game-demo (1.0) unstable; urgency=medium\n")
    assert " -- Ada <ada@example.com>  " in changelog
    assert all(len(line) <= 80 for line in changelog.splitlines())
    page = gzip.decompress((root / "usr/share/man/man6/doskeep-demo.6.gz").read_bytes())
    assert b".TH DOSKEEP\\-DEMO 6" in page


def test_the_copyright_says_a_shipped_recipes_icon_is_mit(
    monkeypatch: pytest.MonkeyPatch,
    svg: str,
    tmp_path: Path,
    write_recipe: RecipeWriter,
) -> None:
    path = write_recipe()
    _ = path.with_name("icon.svg").write_text(svg, encoding="utf-8")
    monkeypatch.setattr(builder, "SHIPPED_RECIPE_DIRS", (path.parent.parent,))
    loaded = recipe.load(path)
    root = tmp_path / "deb"

    deb.lay_out(loaded, stage_demo(tmp_path, loaded), root, "x")

    _, game, icon, licence = copyright_stanzas(root)
    assert game["Files"] == "*"
    assert game["License"].splitlines()[0] == "LicenseRef-Proprietary-Game-Data"
    assert icon["Files"] == "usr/share/icons/hicolor/scalable/apps/doskeep-demo.svg"
    assert (root / icon["Files"]).is_file()
    assert icon["License"] == "MIT"
    assert licence["License"].startswith("MIT\n")


ROOT = Path(__file__).resolve().parents[2]


def test_the_icon_stanza_holds_doskeeps_own_licence() -> None:
    _, holder, body = (ROOT / "LICENSE").read_text(encoding="utf-8").split("\n\n", 2)
    lines = [f" {line}" if line else " ." for line in body.rstrip("\n").split("\n")]
    expected = "\n".join(
        [
            "",
            "Files: usr/share/icons/hicolor/scalable/apps/doskeep-demo.svg",
            f"Copyright: {holder.removeprefix('Copyright (c) ')}",
            "License: MIT",
            "Comment: The icon is the recipe's own, from doskeep, not from the media.",
            " Any lettering in it is drawn with letter outlines from fonts under",
            " the SIL Open Font License, Version 1.1, which keep their own licence;",
            " a comment in the icon names each such font.",
            "",
            "License: MIT",
            *lines,
            "",
        ]
    )

    assert holder.startswith("Copyright (c) ")
    assert deb.RECIPE_ICON_COPYRIGHT.substitute(command="doskeep-demo") == expected


@pytest.mark.parametrize("icon", ["private", "media"])
def test_the_copyright_names_no_mit_for_an_icon_doskeep_does_not_ship(
    monkeypatch: pytest.MonkeyPatch,
    svg: str,
    tmp_path: Path,
    write_recipe: RecipeWriter,
    icon: str,
) -> None:
    from_media = icon == "media"
    path = write_recipe(icon="demo.png") if from_media else write_recipe()
    _ = path.with_name("icon.svg").write_text(svg, encoding="utf-8")
    if from_media:
        monkeypatch.setattr(builder, "SHIPPED_RECIPE_DIRS", (path.parent.parent,))
    loaded = recipe.load(path)
    root = tmp_path / "deb"

    deb.lay_out(loaded, stage_demo(tmp_path, loaded, icon=from_media), root, "x")

    scalable = root / "usr/share/icons/hicolor/scalable/apps/doskeep-demo.svg"
    assert scalable.is_file() is not from_media
    assert [stanza.get("Files") for stanza in copyright_stanzas(root)] == [None, "*"]
    assert "MIT" not in (root / "usr/share/doc/doskeep-game-demo/copyright").read_text(
        "utf-8"
    )


def test_the_gzipped_files_carry_no_timestamp(
    tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(write_recipe())
    root = tmp_path / "deb"

    deb.lay_out(loaded, stage_demo(tmp_path, loaded), root, "x")

    for path in root.rglob("*.gz"):
        assert path.read_bytes()[4:8] == b"\0\0\0\0"


def test_a_failed_dpkg_deb_is_a_build_error(
    tmp_path: Path, stub_tool: StubTool, write_recipe: RecipeWriter
) -> None:
    _ = stub_tool("dpkg-deb", "echo 'dpkg-deb: error: bad' >&2; exit 2")
    loaded = recipe.load(write_recipe())

    with pytest.raises(BuildError, match=r"dpkg-deb failed:\ndpkg-deb: error: bad"):
        _ = deb.build_package(
            loaded,
            stage_demo(tmp_path, loaded),
            tmp_path / "work",
            tmp_path,
            packager="x",
        )


def test_a_missing_dpkg_deb_says_where_it_comes_from(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(BuildError, match="Fedora packages it as dpkg"):
        deb.require_tools()
