from __future__ import annotations

import logging
from pathlib import Path
import re
import shutil
from typing import TYPE_CHECKING

import pytest

from doskeep import builder, packaging, recipe
from doskeep.builder import BuildError, BuildHost

if TYPE_CHECKING:
    from collections.abc import Callable

    from conftest import RecipeWriter

pytestmark = pytest.mark.unit


def test_the_format_names_are_the_two_formats() -> None:
    assert packaging.PACKAGE_FORMATS == ("rpm", "deb")


@pytest.mark.parametrize(
    ("text", "fmt"),
    [
        ('NAME="Fedora Linux"\nID=fedora\n', "rpm"),
        ("ID=debian\n", "deb"),
        ('ID=linuxmint\nID_LIKE="ubuntu debian"\n', "deb"),
        ("ID = 'ubuntu' \n", "deb"),
        ("ID=opensuse-tumbleweed\nID_LIKE='suse'\n", "rpm"),
    ],
)
def test_the_native_format_comes_from_os_release(
    tmp_path: Path, text: str, fmt: str
) -> None:
    path = tmp_path / "os-release"
    _ = path.write_text(text, encoding="utf-8")

    assert packaging.detect_format(path) == fmt


def test_an_unreadable_os_release_means_rpm(tmp_path: Path) -> None:
    assert packaging.detect_format(tmp_path / "missing") == "rpm"


@pytest.fixture
def media(tmp_path: Path) -> Path:
    game = tmp_path / "media/DEMO.EXE"
    game.parent.mkdir()
    _ = game.write_bytes(b"mz")
    return tmp_path / "media"


HOST = BuildHost(packager="Ada <ada@example.com>", profile_dir=Path("/none"))


@pytest.mark.usefixtures("package_tools")
def test_an_rpm_build_runs_rpmbuild_and_copies_the_package_out(
    scratch_left: Callable[[], list[str]],
    tmp_path: Path,
    media: Path,
    write_recipe: RecipeWriter,
) -> None:
    package = packaging.build(
        recipe.load(write_recipe()), media, tmp_path / "out", "rpm", host=HOST
    )

    # The package is the one file rpmbuild wrote, copied into the output.
    assert package.parent == tmp_path / "out"
    assert list(package.parent.iterdir()) == [package]
    assert "Packager:       Ada <ada@example.com>\n" in package.read_text("utf-8")
    assert scratch_left() == []


@pytest.mark.usefixtures("package_tools")
def test_a_deb_build_runs_dpkg_deb_into_the_output_directory(
    scratch_left: Callable[[], list[str]],
    tmp_path: Path,
    media: Path,
    write_recipe: RecipeWriter,
) -> None:
    package = packaging.build(
        recipe.load(write_recipe()), media, tmp_path / "out", "deb", host=HOST
    )

    assert package == tmp_path / "out/doskeep-game-demo_1.0_all.deb"
    assert "Maintainer: Ada <ada@example.com>\n" in package.read_text("utf-8")
    assert scratch_left() == []


@pytest.mark.needs_unprivileged
@pytest.mark.usefixtures("package_tools")
@pytest.mark.parametrize("fmt", ["rpm", "deb"])
def test_a_build_from_read_only_media_leaves_nothing_behind(
    scratch_left: Callable[[], list[str]],
    tmp_path: Path,
    media: Path,
    write_recipe: RecipeWriter,
    fmt: packaging.PackageFormat,
) -> None:
    (media / "DATA").mkdir()
    _ = (media / "DATA/LEVEL.DAT").write_bytes(b"l")
    for path in (media / "DATA", media):
        path.chmod(0o555)
    try:
        _ = packaging.build(
            recipe.load(write_recipe()), media, tmp_path / "out", fmt, host=HOST
        )
    finally:
        for path in (media, media / "DATA"):
            path.chmod(0o755)

    assert scratch_left() == []


@pytest.mark.usefixtures("package_tools")
def test_keep_leaves_the_build_tree_where_the_log_says(
    scratch_left: Callable[[], list[str]],
    tmp_path: Path,
    media: Path,
    write_recipe: RecipeWriter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING, logger="doskeep"):
        _ = packaging.build(
            recipe.load(write_recipe()),
            media,
            tmp_path / "out",
            "deb",
            host=HOST,
            keep=True,
        )

    (kept,) = scratch_left()
    assert f"build folder kept at {tmp_path / 'scratch' / kept}" in caplog.text
    assert (tmp_path / "scratch" / kept / "doskeep-game-demo-1.0/game.ini").is_file()


def test_a_missing_tool_is_reported_before_the_media_is_unpacked(
    scratch_left: Callable[[], list[str]],
    tmp_path: Path,
    media: Path,
    monkeypatch: pytest.MonkeyPatch,
    write_recipe: RecipeWriter,
    package_tools: Path,
) -> None:
    for tool in package_tools.iterdir():
        tool.unlink()
    monkeypatch.setenv("PATH", str(package_tools))

    with pytest.raises(BuildError, match="rpmbuild is not installed"):
        _ = packaging.build(
            recipe.load(write_recipe()), media, tmp_path / "out", "rpm", host=HOST
        )
    with pytest.raises(BuildError, match="dpkg-deb is not installed"):
        _ = packaging.build(
            recipe.load(write_recipe()), media, tmp_path / "out", "deb", host=HOST
        )
    assert scratch_left() == []
    assert not (tmp_path / "out").exists()


@pytest.mark.usefixtures("package_tools")
def test_a_version_dpkg_refuses_is_reported_before_the_media_is_unpacked(
    scratch_left: Callable[[], list[str]],
    tmp_path: Path,
    media: Path,
    monkeypatch: pytest.MonkeyPatch,
    write_recipe: RecipeWriter,
) -> None:
    staged: list[Path] = []

    def stage(_recipe: object, source: Path, *_args: object, **_kwargs: object) -> None:
        staged.append(source)

    monkeypatch.setattr(builder, "stage", stage)

    with pytest.raises(BuildError, match="version: 'beta' cannot be used in a deb"):
        _ = packaging.build(
            recipe.load(write_recipe(version="beta")),
            media,
            tmp_path / "out",
            "deb",
            host=HOST,
        )
    assert staged == []
    assert scratch_left() == []
    assert not (tmp_path / "out").exists()


@pytest.mark.usefixtures("package_tools")
def test_an_outdir_that_is_a_file_is_a_build_error(
    scratch_left: Callable[[], list[str]],
    tmp_path: Path,
    media: Path,
    write_recipe: RecipeWriter,
) -> None:
    outdir = tmp_path / "out"
    _ = outdir.write_text("not a directory", encoding="utf-8")

    with pytest.raises(
        BuildError,
        match=f"cannot build doskeep-game-demo into {re.escape(str(outdir))}",
    ):
        _ = packaging.build(
            recipe.load(write_recipe()), media, outdir, "rpm", host=HOST
        )
    assert scratch_left() == []


@pytest.mark.needs_unprivileged
@pytest.mark.usefixtures("package_tools")
def test_an_unwritable_outdir_is_a_build_error(
    scratch_left: Callable[[], list[str]],
    tmp_path: Path,
    media: Path,
    write_recipe: RecipeWriter,
) -> None:
    outdir = tmp_path / "out"
    outdir.mkdir(mode=0o500)
    try:
        with pytest.raises(
            BuildError,
            match=f"cannot build doskeep-game-demo into {re.escape(str(outdir))}",
        ):
            _ = packaging.build(
                recipe.load(write_recipe()), media, outdir, "rpm", host=HOST
            )
    finally:
        outdir.chmod(0o700)
    assert scratch_left() == []


def test_a_build_tool_that_cannot_start_is_a_build_error(
    tmp_path: Path,
    media: Path,
    write_recipe: RecipeWriter,
    package_tools: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Only the stub directory on PATH, so no other rpmbuild is tried instead.
    _ = (package_tools / "rpmbuild").write_text("#!/nonexistent/sh\n", "utf-8")
    for tool in ("tar", "gzip"):
        (package_tools / tool).symlink_to(shutil.which(tool) or f"/usr/bin/{tool}")
    monkeypatch.setenv("PATH", str(package_tools))

    with pytest.raises(BuildError, match="cannot build doskeep-game-demo into"):
        _ = packaging.build(
            recipe.load(write_recipe()), media, tmp_path / "out", "rpm", host=HOST
        )
