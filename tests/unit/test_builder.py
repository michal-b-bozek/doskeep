from __future__ import annotations

import configparser
from datetime import date
import hashlib
import io
import logging
from pathlib import Path
import re
import shlex
import shutil
import struct
import sys
import tarfile
from typing import TYPE_CHECKING, Literal, cast, override
from xml.etree import ElementTree as ET
import zipfile

import pytest
import yaml

from doskeep import builder, recipe
from doskeep.builder import BuildError, BuildHost

if TYPE_CHECKING:
    from collections.abc import Callable
    import os

    from conftest import RecipeWriter, StubTool, Touch

pytestmark = pytest.mark.unit


def make_zip(path: Path, members: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def make_tar(path: Path, members: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path


class CaseKeepingParser(configparser.ConfigParser):
    def __init__(self) -> None:
        super().__init__(interpolation=None, delimiters=("=",))

    @override
    def optionxform(self, optionstr: str) -> str:
        return optionstr


def parse_ini(text: str) -> dict[str, dict[str, str]]:
    """Parse an ini-style file, keeping the case of keys and reading `%` as is."""
    parser = CaseKeepingParser()
    parser.read_string(text)
    sections: list[str] = parser.sections()
    return {section: dict(parser.items(section)) for section in sections}


# --- unpacking -------------------------------------------------------------


def test_extract_copies_a_directory(
    files_under: Callable[[Path], list[str]], touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "src/GAME/GAME.EXE")

    out = builder.extract(tmp_path / "src", tmp_path / "out")

    assert files_under(out) == ["GAME/GAME.EXE"]


def test_extract_leaves_a_copy_of_read_only_media_writable(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "src/GAME/GAME.EXE")
    (tmp_path / "src/GAME/GAME.EXE").chmod(0o444)
    (tmp_path / "src/GAME").chmod(0o555)
    try:
        out = builder.extract(tmp_path / "src", tmp_path / "out")
    finally:
        (tmp_path / "src/GAME").chmod(0o755)
        (tmp_path / "src/GAME/GAME.EXE").chmod(0o644)

    assert (out / "GAME").stat().st_mode & 0o700 == 0o700
    assert (out / "GAME/GAME.EXE").stat().st_mode & 0o600 == 0o600


@pytest.mark.needs_unprivileged
def test_a_temporary_folder_left_read_only_is_still_removed(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "work/GAME/GAME.EXE")
    (tmp_path / "work/GAME").chmod(0o555)

    builder.remove_temporary(tmp_path / "work", "build folder")

    assert not (tmp_path / "work").exists()


@pytest.mark.needs_unprivileged
def test_a_temporary_folder_holding_a_folder_without_rights_is_still_removed(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "work/GAME/SAVE/SLOT1.SAV")
    (tmp_path / "work/GAME/SAVE").chmod(0o000)
    (tmp_path / "work/GAME").chmod(0o000)

    builder.remove_temporary(tmp_path / "work", "build folder")

    assert not (tmp_path / "work").exists()


def test_a_temporary_folder_that_cannot_be_removed_is_a_warning(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    def refuse(path: Path, **_: object) -> None:
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(shutil, "rmtree", refuse)
    work = tmp_path / "work"
    work.mkdir()

    with caplog.at_level(logging.WARNING, logger="doskeep"):
        builder.remove_temporary(work, "build folder")

    assert caplog.messages == [
        f"could not remove the build folder {work}: "
        + f"[Errno 13] Permission denied: '{work}'"
    ]


def test_extract_places_a_bare_disc_image(
    files_under: Callable[[Path], list[str]], touch: Touch, tmp_path: Path
) -> None:
    image = touch(tmp_path / "GAME.ISO")

    assert files_under(builder.extract(image, tmp_path / "out")) == ["GAME.ISO"]


def test_extract_places_a_cue_sheet_with_the_tracks_it_names(
    files_under: Callable[[Path], list[str]], touch: Touch, tmp_path: Path
) -> None:
    media = tmp_path / "games"
    _ = touch(media / "GAME.BIN")
    _ = touch(media / "Track 02.bin")
    _ = touch(media / "OTHER.ISO")
    cue = media / "GAME.CUE"
    _ = cue.write_text(
        "FILE GAME.BIN BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n"
        + 'FILE "track 02.BIN" BINARY\n  TRACK 02 AUDIO\n    INDEX 01 00:00:00\n',
        encoding="utf-8",
    )

    assert files_under(builder.extract(cue, tmp_path / "out")) == [
        "GAME.BIN",
        "GAME.CUE",
        "Track 02.bin",
    ]


def test_extract_refuses_a_cue_sheet_whose_track_is_missing(
    touch: Touch, tmp_path: Path
) -> None:
    cue = tmp_path / "GAME.CUE"
    _ = cue.write_text("FILE GAME.BIN BINARY\n", encoding="utf-8")
    _ = touch(tmp_path / "OTHER.BIN")

    with pytest.raises(BuildError) as raised:
        _ = builder.extract(cue, tmp_path / "out")

    assert str(raised.value) == (
        "GAME.CUE: the cue sheet names 'GAME.BIN', which is not beside it"
    )


@pytest.mark.parametrize("name", ["../x.bin", "DISC\\TRACK.BIN", ".", "..", ""])
def test_extract_refuses_a_cue_sheet_naming_a_file_in_another_folder(
    touch: Touch, tmp_path: Path, name: str
) -> None:
    _ = touch(tmp_path / "x.bin")
    cue = tmp_path / "disc/GAME.CUE"
    cue.parent.mkdir()
    _ = cue.write_text(f'FILE "{name}" BINARY\n', encoding="utf-8")

    with pytest.raises(BuildError) as raised:
        _ = builder.extract(cue, tmp_path / "out")

    assert str(raised.value) == (
        f"GAME.CUE: the cue sheet names {name!r}, which is not a file beside it; "
        + "doskeep takes only tracks in the cue sheet's folder"
    )


def test_extract_refuses_a_cue_track_that_matches_two_files_ignoring_case(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME.BIN")
    _ = touch(tmp_path / "Game.Bin")
    cue = tmp_path / "GAME.CUE"
    _ = cue.write_text("FILE game.bin BINARY\n", encoding="utf-8")

    with pytest.raises(BuildError) as raised:
        _ = builder.extract(cue, tmp_path / "out")

    assert str(raised.value) == (
        "GAME.CUE: the cue sheet names 'game.bin', and 'GAME.BIN' and 'Game.Bin' "
        + "both match it ignoring case; rename all but one"
    )


def test_extract_unpacks_a_zip_and_a_tar(
    files_under: Callable[[Path], list[str]], tmp_path: Path
) -> None:
    members = {"GAME/GAME.EXE": b"mz", "GAME/DATA.DAT": b"d"}
    zipped = make_zip(tmp_path / "game.zip", members)
    tarred = make_tar(tmp_path / "game.tar.gz", members)

    assert files_under(builder.extract(zipped, tmp_path / "z")) == sorted(members)
    assert files_under(builder.extract(tarred, tmp_path / "t")) == sorted(members)


def test_extract_keeps_a_zip_member_whose_name_merely_contains_dots(
    files_under: Callable[[Path], list[str]],
    tmp_path: Path,
) -> None:
    members = {"GAME/V1..0/DATA.DAT": b"d", "GA..ME.EXE": b"mz"}

    out = builder.extract(make_zip(tmp_path / "g.zip", members), tmp_path / "out")

    assert files_under(out) == sorted(members)


@pytest.mark.parametrize("name", ["evil.zip", "evil.tar.gz"])
def test_extract_refuses_a_member_that_would_escape(tmp_path: Path, name: str) -> None:
    make = make_zip if name.endswith(".zip") else make_tar
    archive = make(tmp_path / name, {"../escaped.txt": b"x"})

    with pytest.raises(BuildError, match="unsafe path"):
        _ = builder.extract(archive, tmp_path / "out")
    assert not (tmp_path / "escaped.txt").exists()


def test_extract_contains_an_absolute_member(
    files_under: Callable[[Path], list[str]], tmp_path: Path
) -> None:
    zipped = make_zip(tmp_path / "abs.zip", {"/GAME/GAME.EXE": b"mz"})
    tarred = make_tar(tmp_path / "abs.tar.gz", {"/GAME/GAME.EXE": b"mz"})

    assert files_under(builder.extract(zipped, tmp_path / "z")) == ["GAME/GAME.EXE"]
    assert files_under(builder.extract(tarred, tmp_path / "t")) == ["GAME/GAME.EXE"]


def make_compressed_tar(
    path: Path, mode: Literal["w:xz", "w:bz2", "w:gz"], members: dict[str, bytes]
) -> Path:
    with tarfile.open(path, mode) as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path


@pytest.mark.parametrize(
    ("suffix", "mode"),
    [(".tar.xz", "w:xz"), (".tar.bz2", "w:bz2"), (".tar.gz", "w:gz")],
)
def test_extract_reports_an_archive_damaged_mid_stream(
    tmp_path: Path, suffix: str, mode: Literal["w:xz", "w:bz2", "w:gz"]
) -> None:
    # Data that compresses poorly, so the middle of the file is the middle of
    # the member's compressed stream, not of a header.
    data = hashlib.shake_256(b"doskeep").digest(256 * 1024)
    good = make_compressed_tar(tmp_path / f"good{suffix}", mode, {"GAME.DAT": data})
    damaged = bytearray(good.read_bytes())
    middle = len(damaged) // 2
    damaged[middle : middle + 64] = bytes(
        b ^ 0xFF for b in damaged[middle : middle + 64]
    )
    bad = tmp_path / f"bad{suffix}"
    _ = bad.write_bytes(bytes(damaged))

    with pytest.raises(BuildError, match=re.escape(f"cannot unpack 'bad{suffix}'")):
        _ = builder.extract(bad, tmp_path / "out")


def test_extract_reports_a_damaged_archive(tmp_path: Path) -> None:
    good = make_tar(tmp_path / "good.tar.gz", {"GAME.EXE": b"x" * 10_000})
    truncated = tmp_path / "cut.tar.gz"
    _ = truncated.write_bytes(good.read_bytes()[:40])
    corrupt = tmp_path / "corrupt.zip"
    _ = corrupt.write_bytes(b"PK\x03\x04 not really a zip")

    with pytest.raises(BuildError, match=re.escape("cannot unpack 'cut.tar.gz'")):
        _ = builder.extract(truncated, tmp_path / "a")
    with pytest.raises(BuildError, match=re.escape("cannot unpack 'corrupt.zip'")):
        _ = builder.extract(corrupt, tmp_path / "b")


def test_a_directory_that_cannot_be_copied_is_a_build_error(
    touch: Touch, tmp_path: Path
) -> None:
    source = tmp_path / "src"
    _ = touch(source / "GAME.EXE")
    (source / "DATA.DAT").symlink_to(tmp_path / "missing")

    with pytest.raises(
        BuildError, match=f"cannot copy {re.escape(str(source))}: .*DATA\\.DAT"
    ):
        _ = builder.extract(source, tmp_path / "out")


@pytest.mark.needs_unprivileged
def test_a_disc_image_that_cannot_be_copied_is_a_build_error(
    touch: Touch, tmp_path: Path
) -> None:
    image = touch(tmp_path / "GAME.ISO")
    image.chmod(0)
    try:
        with pytest.raises(
            BuildError, match=f"cannot copy {re.escape(str(image))}: .*Permission"
        ):
            _ = builder.extract(image, tmp_path / "out")
    finally:
        image.chmod(0o644)


def test_a_destination_that_cannot_be_made_is_a_build_error(
    touch: Touch, tmp_path: Path
) -> None:
    image = touch(tmp_path / "GAME.ISO")
    blocker = touch(tmp_path / "out")

    with pytest.raises(BuildError, match=f"cannot copy {re.escape(str(image))}"):
        _ = builder.extract(image, blocker / "media")


def test_a_staging_failure_is_a_build_error_naming_the_work_tree(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/DEMO.EXE")
    work = tmp_path / "work"
    _ = touch(work / "doskeep-game-demo-1.0/payload")

    with pytest.raises(
        BuildError, match=f"cannot stage demo in {re.escape(str(work))}"
    ):
        _ = builder.stage(
            recipe.load(write_recipe()), tmp_path / "media", work, host=host(tmp_path)
        )


def zip_with_flags(path: Path, *, method: int = 0, flags: int = 0) -> Path:
    """Write a one-member zip, then mark the member as compressed or encrypted.

    zipfile will not write the old methods or encryption, so the stored
    member's local and central headers are patched instead.
    """
    _ = make_zip(path, {"GAME.EXE": b"mz" * 50})
    data = bytearray(path.read_bytes())
    for signature, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        start = data.index(signature) + offset
        data[start : start + 4] = struct.pack("<HH", flags, method)
    _ = path.write_bytes(bytes(data))
    return path


@pytest.mark.parametrize(
    ("method", "flags"),
    [(1, 0), (6, 0), (0, 1)],
    ids=["shrunk", "imploded", "encrypted"],
)
def test_a_zip_member_doskeep_cannot_read_says_what_to_do(
    tmp_path: Path, method: int, flags: int
) -> None:
    archive = zip_with_flags(tmp_path / "old.zip", method=method, flags=flags)

    with pytest.raises(BuildError, match=r"'old\.zip' uses a compression method or "):
        _ = builder.extract(archive, tmp_path / "out")


def test_a_zip_whose_utf8_names_are_not_utf8_cannot_be_unpacked(
    tmp_path: Path,
) -> None:
    archive = zip_with_flags(tmp_path / "names.zip", flags=0x800)
    data = archive.read_bytes().replace(b"GAME.EXE", b"GAM\xff.EXE")
    _ = archive.write_bytes(data)

    with pytest.raises(BuildError, match=r"cannot unpack 'names\.zip'"):
        _ = builder.extract(archive, tmp_path / "out")


def test_a_damaged_deflate_stream_says_what_to_do(tmp_path: Path) -> None:
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr("GAME.EXE", bytes(range(256)) * 64)
    data = bytearray(archive.read_bytes())
    start = data.index(b"GAME.EXE") + len(b"GAME.EXE") + 10
    data[start : start + 40] = b"\xff" * 40
    _ = archive.write_bytes(bytes(data))

    with pytest.raises(BuildError, match=r"'bad\.zip' uses a compression method or "):
        _ = builder.extract(archive, tmp_path / "out")


def test_extract_reports_an_unknown_format_and_missing_media(
    touch: Touch, tmp_path: Path
) -> None:
    with pytest.raises(BuildError, match=re.escape("cannot unpack 'notes.txt'")):
        _ = builder.extract(touch(tmp_path / "notes.txt"), tmp_path / "out")
    with pytest.raises(BuildError, match="no such file or directory"):
        _ = builder.extract(tmp_path / "missing.zip", tmp_path / "out")


def test_a_7z_archive_without_7z_says_what_it_needs(
    touch: Touch, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))

    with pytest.raises(BuildError, match="need the 7z command"):
        _ = builder.extract(touch(tmp_path / "game.7z"), tmp_path / "out")


# --- finding things --------------------------------------------------------


def test_locate_disc_image_matches_ignoring_case(touch: Touch, tmp_path: Path) -> None:
    image = touch(tmp_path / "sub/Game.ISO")

    assert builder.locate_disc_image(tmp_path, "*.iso") == image


def test_locate_disc_image_prefers_a_cue_sheet(touch: Touch, tmp_path: Path) -> None:
    _ = touch(tmp_path / "GAME.BIN")
    cue = touch(tmp_path / "GAME.CUE")

    assert builder.locate_disc_image(tmp_path, "*") == cue
    assert builder.locate_disc_image(tmp_path, "*.iso") == cue


def test_locate_disc_image_says_when_there_is_none(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "README.TXT")

    with pytest.raises(BuildError, match=r"no disc image matching '\*\.iso'"):
        _ = builder.locate_disc_image(tmp_path, "*.iso")


DISKETTE = b"\0" * 1474560
REFUSAL = (
    "DISK1.IMG is a diskette image, which doskeep cannot use: copy the game's "
    + "files off it and give doskeep that directory instead"
)
NOTE = "DISK1.IMG is a diskette image, which doskeep does not use"


@pytest.mark.parametrize(
    "size", [163840, 184320, 327680, 368640, 737280, 1228800, 1474560, 2949120]
)
@pytest.mark.parametrize("name", ["DISK1.IMG", "disk1.ima"])
def test_a_diskette_sized_image_is_a_diskette(name: str, size: int) -> None:
    assert builder.is_diskette_image(Path(name), size)
    assert not builder.is_disc_image(Path(name), size)


def test_an_image_a_byte_past_a_diskette_size_is_a_disc_image() -> None:
    assert not builder.is_diskette_image(Path("DISK1.IMG"), 1474561)
    assert builder.is_disc_image(Path("DISK1.IMG"), 1474561)


def test_a_cd_sized_img_is_still_a_disc_image(touch: Touch, tmp_path: Path) -> None:
    image = touch(tmp_path / "GAME.IMG", b"\0" * 2048 * 300)

    assert builder.is_disc_image(image, image.stat().st_size)
    assert builder.locate_disc_image(tmp_path, "*.img") == image
    assert builder.survey(tmp_path).discs == (image,)


def test_locate_disc_image_passes_over_a_diskette_image(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "DISK1.IMG", DISKETTE)
    image = touch(tmp_path / "GAME.ISO")

    assert builder.locate_disc_image(tmp_path, "*.img") == image


def test_locate_disc_image_refuses_a_diskette_image(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "DISK1.IMG", DISKETTE)

    with pytest.raises(BuildError) as caught:
        _ = builder.locate_disc_image(tmp_path, "*.img")
    assert str(caught.value) == REFUSAL


def test_locate_tree_root_refuses_media_of_only_diskette_images(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/DISK1.IMG", DISKETTE)
    _ = touch(tmp_path / "media/sub/DISK2.IMA", DISKETTE)
    loaded = recipe.load(write_recipe(run={"exec": "GAME.EXE"}))

    with pytest.raises(BuildError) as caught:
        _ = builder.locate_tree_root(tmp_path / "media", loaded)
    assert str(caught.value) == (
        "DISK1.IMG and 1 more are diskette images, which doskeep cannot use: "
        + "copy the game's files off them and give doskeep that directory instead"
    )


def test_diskette_images_beside_no_program_are_refused_everywhere_alike(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/DISK1.IMG", DISKETTE)
    _ = touch(tmp_path / "media/README.TXT")
    loaded = recipe.load(write_recipe(run={"exec": "GAME.EXE"}))

    found = builder.survey(tmp_path / "media")
    assert found.only_unusable_images
    assert found.refusal() == REFUSAL
    with pytest.raises(BuildError) as by_image:
        _ = builder.locate_disc_image(tmp_path / "media", "*.iso")
    with pytest.raises(BuildError) as by_tree:
        _ = builder.locate_tree_root(tmp_path / "media", loaded)
    assert str(by_image.value) == str(by_tree.value) == REFUSAL


def test_locate_tree_root_names_the_program_beside_a_diskette_and_a_program(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/DISK1.IMG", DISKETTE)
    _ = touch(tmp_path / "media/INSTALL.EXE")
    loaded = recipe.load(write_recipe(run={"exec": "GAME.EXE"}))

    assert not builder.survey(tmp_path / "media").only_unusable_images
    with pytest.raises(BuildError, match=r"cannot find 'GAME\.EXE'"):
        _ = builder.locate_tree_root(tmp_path / "media", loaded)


def test_locate_disc_image_refuses_a_diskette_beside_a_program(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "DISK1.IMG", DISKETTE)
    _ = touch(tmp_path / "INSTALL.EXE")

    with pytest.raises(BuildError) as caught:
        _ = builder.locate_disc_image(tmp_path, "*.iso")
    assert str(caught.value) == REFUSAL


MDS_REFUSAL = (
    "GAME.MDS is a Media Descriptor (.mds) image, which DOSBox Staging cannot "
    + "mount: convert it to .iso, or to .cue and .bin, and give doskeep that "
    + "instead"
)
MDS_NOTE = (
    "GAME.MDS is a Media Descriptor (.mds) image, which DOSBox Staging cannot mount"
)


@pytest.mark.parametrize("name", ["GAME.MDS", "game.mds"])
def test_an_mds_image_is_not_a_disc_image(name: str) -> None:
    assert builder.is_mds_image(Path(name))
    assert not builder.is_disc_image(Path(name), 2048 * 300)


def test_a_bare_mds_image_is_refused(touch: Touch, tmp_path: Path) -> None:
    source = touch(tmp_path / "GAME.MDS")
    _ = touch(tmp_path / "GAME.MDF", b"\0" * 2048)

    with pytest.raises(BuildError) as caught:
        _ = builder.extract(source, tmp_path / "out")
    assert str(caught.value) == MDS_REFUSAL
    assert not (tmp_path / "out/GAME.MDS").exists()


def test_media_of_an_mds_image_is_refused_everywhere_alike(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/GAME.MDS")
    _ = touch(tmp_path / "media/GAME.MDF", b"\0" * 2048)
    loaded = recipe.load(write_recipe(run={"exec": "GAME.EXE"}))

    found = builder.survey(tmp_path / "media")
    assert found.discs == ()
    assert found.only_unusable_images
    assert found.refusal() == MDS_REFUSAL
    with pytest.raises(BuildError) as by_image:
        _ = builder.locate_disc_image(tmp_path / "media", "*.mds")
    with pytest.raises(BuildError) as by_tree:
        _ = builder.locate_tree_root(tmp_path / "media", loaded)
    assert str(by_image.value) == str(by_tree.value) == MDS_REFUSAL
    assert f"  # {MDS_REFUSAL}" in write_draft(tmp_path / "media").splitlines()


def test_several_mds_and_diskette_images_are_refused_together(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "DISK1.IMG", DISKETTE)
    _ = touch(tmp_path / "CD1.MDS")
    _ = touch(tmp_path / "CD2.MDS")

    assert builder.survey(tmp_path).refusal() == (
        f"{REFUSAL}; CD1.MDS and 1 more are Media Descriptor (.mds) images, "
        + "which DOSBox Staging cannot mount: convert them to .iso, or to .cue "
        + "and .bin, and give doskeep those instead"
    )


def test_locate_disc_image_passes_over_an_mds_image(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME.MDS")
    image = touch(tmp_path / "GAME.ISO")

    assert builder.locate_disc_image(tmp_path, "*.mds") == image


@pytest.mark.parametrize("name", ["DISK1.IMG", "DISK1.IMA"])
def test_a_bare_diskette_image_is_refused(
    touch: Touch, tmp_path: Path, name: str
) -> None:
    source = touch(tmp_path / name, DISKETTE)

    with pytest.raises(BuildError) as caught:
        _ = builder.extract(source, tmp_path / "out")
    assert str(caught.value) == REFUSAL.replace("DISK1.IMG", name)


def test_locate_tree_root_follows_the_program(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "dump/Dune2/dune2.exe")
    by_exec = recipe.load(write_recipe(run={"exec": "DUNE2.EXE"}))
    by_workdir = recipe.load(write_recipe(run={"exec": "D.EXE", "workdir": "DUNE2"}))
    by_path = recipe.load(write_recipe(run={"exec": "DUNE2\\DUNE2.EXE"}))

    assert builder.locate_tree_root(tmp_path, by_exec) == tmp_path / "dump/Dune2"
    assert builder.locate_tree_root(tmp_path, by_workdir) == tmp_path / "dump"
    assert builder.locate_tree_root(tmp_path, by_path) == tmp_path / "dump"


def test_locate_tree_root_says_when_the_program_is_absent(
    tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    with pytest.raises(BuildError, match=re.escape("cannot find 'DEMO.EXE'")):
        _ = builder.locate_tree_root(tmp_path, recipe.load(write_recipe()))


def test_media_root_matches_ignoring_case_and_picks_the_same_one(
    tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    (tmp_path / "b/Dune2").mkdir(parents=True)
    (tmp_path / "a/DUNE2").mkdir(parents=True)
    loaded = recipe.load(write_recipe(media={"root": "*/dune2"}))

    assert builder.locate_tree_root(tmp_path, loaded) == tmp_path / "a/DUNE2"
    with pytest.raises(BuildError, match="matched no directory"):
        _ = builder.locate_tree_root(
            tmp_path, recipe.load(write_recipe(media={"root": "*/NOPE"}))
        )


# --- inspect and drafts ----------------------------------------------------


def test_survey_separates_disc_images_from_programs(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "CD/GAME.ISO", b"12345")
    _ = touch(tmp_path / "GAME/GAME.EXE", b"mz")
    _ = touch(tmp_path / "README.TXT", b"r")

    found = builder.survey(tmp_path)

    assert found.discs == (tmp_path / "CD/GAME.ISO",)
    assert found.runnable == (tmp_path / "GAME/GAME.EXE",)
    assert found.top_level == ("CD", "GAME", "README.TXT")
    assert (found.file_count, found.total_bytes) == (3, 8)
    assert not found.looks_empty
    assert builder.survey(tmp_path / "CD").discs
    _ = touch(tmp_path / "empty/NOTES.TXT")
    assert builder.survey(tmp_path / "empty").looks_empty


def test_survey_records_every_size_and_directory(touch: Touch, tmp_path: Path) -> None:
    media = tmp_path / "media"
    _ = touch(media / "CD/GAME.ISO", b"12345")
    _ = touch(media / "GAME/GAME.EXE", b"mz")

    found = builder.survey(media)

    assert found.sizes == {media / "CD/GAME.ISO": 5, media / "GAME/GAME.EXE": 2}
    assert found.directories == (media / "CD", media / "GAME")


def test_media_that_cannot_be_read_is_a_build_error_naming_the_source(
    monkeypatch: pytest.MonkeyPatch, touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "media/GAME.EXE", b"mz")
    real_stat = Path.stat

    def stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path.name == "GAME.EXE":
            raise PermissionError(13, "Permission denied", "GAME.EXE")
        return real_stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", stat)

    with pytest.raises(BuildError) as raised:
        _ = builder.survey(tmp_path / "media", Path("game.zip"))
    assert str(raised.value) == (
        "cannot read game.zip: [Errno 13] Permission denied: 'GAME.EXE'"
    )


@pytest.mark.parametrize(
    "name", ["BAD\nDisc images:", "BELL\x07", "ESC\x1b[2J", "LS\u2028X", "S\udcff"]
)
def test_printable_cannot_forge_a_line(name: str) -> None:
    shown = builder.printable(name)

    assert "\n" not in shown
    assert all(ord(c) >= 0x20 and c != "\u2028" for c in shown)
    _ = shown.encode("utf-8")
    assert "\ufffd" in shown


def write_draft(root: Path, name: str = "My Game.zip") -> str:
    return builder.draft_recipe(builder.survey(root), name)


def fill_draft(text: str) -> dict[str, object]:
    # reason: safe_load is typed Any; naming it object forces the check below.
    loaded = cast("object", yaml.safe_load(text.replace("TODO", "Filled")))
    assert isinstance(loaded, dict)
    # reason: isinstance proved a dict; its YAML keys and values are anything.
    return {str(k): v for k, v in cast("dict[object, object]", loaded).items()}


def test_a_tree_draft_loads_once_its_todos_are_filled(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/MYGAME/MYGAME.EXE", b"x" * 100)
    _ = touch(tmp_path / "media/MYGAME/SETUP.EXE", b"x" * 500)

    text = write_draft(tmp_path / "media")

    with pytest.raises(recipe.RecipeError, match="drafted TODO"):
        _ = recipe.load(write_recipe(text))
    filled = text.replace("name: TODO", "name: My Game").replace(
        "summary: TODO", "summary: A game"
    )
    loaded = recipe.load(write_recipe(filled))
    assert loaded.id == "my-game"
    assert loaded.run.program == "MYGAME.EXE"
    assert loaded.media.root == ""
    assert loaded.maturity == "untested"
    assert builder.locate_tree_root(tmp_path / "media", loaded) == (
        tmp_path / "media/MYGAME"
    )


def test_a_draft_starts_with_the_licence_header(touch: Touch, tmp_path: Path) -> None:
    _ = touch(tmp_path / "GAME.EXE")

    assert write_draft(tmp_path).startswith("# SPDX-License-Identifier: MIT\n")


def test_a_draft_sets_a_root_when_the_program_is_in_two_directories(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/A/OLD/MYGAME.EXE", b"x")
    _ = touch(tmp_path / "media/MYGAME/MYGAME.EXE", b"x" * 100)

    text = write_draft(tmp_path / "media")
    filled = text.replace("name: TODO", "name: My Game").replace(
        "summary: TODO", "summary: A game"
    )
    loaded = recipe.load(write_recipe(filled))

    assert loaded.media.root == "*/MYGAME"
    assert builder.locate_tree_root(tmp_path / "media", loaded) == (
        tmp_path / "media/MYGAME"
    )


def test_a_draft_suggests_the_cpu_speed_settings(touch: Touch, tmp_path: Path) -> None:
    _ = touch(tmp_path / "media/MYGAME/MYGAME.EXE", b"x" * 100)

    text = write_draft(tmp_path / "media")
    suggested = "\n".join(
        line.removeprefix("#   ")
        for line in text.splitlines()
        if line.startswith("#   ")
    )

    assert suggested == "[cpu]\ncpu_cycles = 15000\ncpu_cycles_protected = auto"
    conf_line = next(line for line in text.splitlines() if "dosbox_conf" in line)
    assert conf_line.endswith("# most games of this time need a fixed speed; set one")


def test_the_program_guess_prefers_the_shallowest_then_the_largest(
    touch: Touch,
    tmp_path: Path,
) -> None:
    _ = touch(tmp_path / "SMALL.EXE", b"x")
    _ = touch(tmp_path / "BIG.EXE", b"x" * 50)
    _ = touch(tmp_path / "deep/HUGE.EXE", b"x" * 500)
    _ = touch(tmp_path / "INSTALL.EXE", b"x" * 900)

    assert 'exec: "BIG.EXE"' in write_draft(tmp_path)


def test_a_disc_draft_asks_for_the_installer_marker_and_program(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME.BIN")
    _ = touch(tmp_path / "GAME.CUE")
    _ = touch(tmp_path / "SETUP.EXE")
    _ = touch(tmp_path / "INSTALL.EXE")
    _ = touch(tmp_path / "GAMEPRG.EXE")

    text = write_draft(tmp_path)
    data = fill_draft(text)

    assert data["media"] == {"type": "disc", "image": "*.CUE"}
    assert data["install"] == {"exec": "INSTALL.EXE", "marker": "Filled"}
    assert data["run"] == {"exec": "Filled"}
    assert "GAMEPRG" not in text.split("run:")[1]
    (line,) = [line for line in text.splitlines() if "INSTALL.EXE" in line]
    assert line.endswith(
        "# guess: found beside the image; check it is on the disc "
        + "by listing the .iso or .bin, not the .cue, with 7z l"
    )


def test_a_disc_draft_without_an_installer_says_how_to_look_inside(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME.ISO")

    lines = write_draft(tmp_path).splitlines()

    (line,) = [
        line for line in lines if line.startswith("  exec: TODO") and "7z" in line
    ]
    assert line.endswith(
        "# no INSTALL or SETUP found beside the image, and doskeep "
        + "does not look inside it; list the .iso or .bin, not the .cue, with 7z l"
    )


def test_a_draft_never_calls_a_diskette_image_a_disc(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "DISK1.IMG", DISKETTE)

    text = write_draft(tmp_path)

    assert fill_draft(text)["media"] == {"type": "tree"}
    assert "install:" not in text
    assert f"  # {REFUSAL}" in text.splitlines()


def test_a_draft_with_a_program_names_a_diskette_image(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "DISK1.IMG", DISKETTE)
    _ = touch(tmp_path / "GAME.EXE")

    text = write_draft(tmp_path)

    assert fill_draft(text)["run"] == {"exec": "GAME.EXE"}
    assert f"  # {NOTE}" in text.splitlines()
    assert "instead" not in text


def test_a_draft_with_a_program_names_an_mds_image(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME.MDS")
    _ = touch(tmp_path / "GAME.MDF", b"\0" * 2048)
    _ = touch(tmp_path / "LOADER.EXE")

    text = write_draft(tmp_path)

    assert fill_draft(text)["run"] == {"exec": "LOADER.EXE"}
    assert f"  # {MDS_NOTE}" in text.splitlines()
    assert "instead" not in text


def test_a_disc_draft_names_a_diskette_image_beside_the_disc(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "DISK1.IMG", DISKETTE)
    _ = touch(tmp_path / "GAME.ISO")

    text = write_draft(tmp_path)

    assert fill_draft(text)["media"] == {"type": "disc", "image": "*.ISO"}
    assert f"  # {NOTE}" in text.splitlines()
    assert "instead" not in text


def test_the_short_notes_keep_the_plural(touch: Touch, tmp_path: Path) -> None:
    _ = touch(tmp_path / "DISK1.IMG", DISKETTE)
    _ = touch(tmp_path / "DISK2.IMG", DISKETTE)
    _ = touch(tmp_path / "CD1.MDS")
    _ = touch(tmp_path / "CD2.MDS")
    _ = touch(tmp_path / "GAME.ISO")

    assert builder.survey(tmp_path).image_note() == (
        "DISK1.IMG and 1 more are diskette images, which doskeep does not use; "
        + "CD1.MDS and 1 more are Media Descriptor (.mds) images, which DOSBox "
        + "Staging cannot mount"
    )


def test_only_the_build_refusal_advises_beside_a_program(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "DISK1.IMG", DISKETTE)
    _ = touch(tmp_path / "INSTALL.EXE")

    found = builder.survey(tmp_path)
    assert found.image_note() == NOTE
    assert found.refusal() == REFUSAL


@pytest.mark.parametrize(
    ("name", "drafted"),
    [
        ("mygame.tar.gz", "mygame"),
        ("MyGame.TAR.BZ2", "mygame"),
        ("my game.tar.xz", "my-game"),
        ("mygame.tgz", "mygame"),
        ("mygame.iso", "mygame"),
        ("my.game.v1", "my-game-v1"),
        ("Dune II", "dune-ii"),
        ("Café.zip", "caf"),
    ],
)
def test_a_drafted_id_drops_the_whole_media_suffix(
    touch: Touch, tmp_path: Path, name: str, drafted: str
) -> None:
    _ = touch(tmp_path / "GAME.EXE")

    assert fill_draft(write_draft(tmp_path, name))["id"] == drafted


def test_a_name_with_no_letter_or_digit_drafts_no_id(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME.EXE")

    assert "\nid: TODO" in write_draft(tmp_path, "---.tar.gz")


def test_a_draft_invents_nothing_about_the_game(touch: Touch, tmp_path: Path) -> None:
    _ = touch(tmp_path / "GAME.EXE")

    data = fill_draft(write_draft(tmp_path))

    assert set(data) == {"id", "name", "summary", "maturity", "media", "run"}
    assert data["name"] == "Filled"


def test_a_draft_says_when_nothing_looks_like_the_game(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "README.TXT")

    assert "nothing here looked like the game" in write_draft(tmp_path)


def test_a_draft_names_other_discs_and_counts_the_rest(
    touch: Touch, tmp_path: Path
) -> None:
    for number in range(7):
        _ = touch(tmp_path / f"DISC{number}.ISO")

    text = write_draft(tmp_path)

    assert "# other images here: DISC1.ISO, DISC2.ISO, DISC3.ISO, DISC4.ISO" in text
    assert ", and 2 more" in text


def test_a_draft_refuses_a_root_that_matches_a_second_directory(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "MYGAME/MYGAME.EXE", b"x" * 10)
    _ = touch(tmp_path / "BACKUP/MYGAME/MYGAME.EXE", b"x")

    text = write_draft(tmp_path)

    assert "\n  root:" not in text
    assert "also matches BACKUP/MYGAME" in text


def test_a_drafted_root_says_it_chose_among_directories(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME/GAME.EXE", b"x" * 10)
    _ = touch(tmp_path / "DEMO/GAME.EXE", b"x")

    (line,) = [line for line in write_draft(tmp_path).splitlines() if "  root:" in line]

    assert line.endswith(
        "# guess: the shallowest, then largest, of 2 directories holding GAME.EXE"
    )


def test_a_draft_refuses_a_root_it_cannot_write_as_a_pattern(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME*1/GAME.EXE")
    _ = touch(tmp_path / "OLD/SUB/GAME.EXE")

    text = write_draft(tmp_path)

    assert "\n  root:" not in text
    assert "cannot be written as a pattern" in text


def test_a_draft_derives_a_root_with_an_unpaired_bracket(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME[1/GAME.EXE")
    _ = touch(tmp_path / "OLD/SUB/GAME.EXE")

    assert fill_draft(write_draft(tmp_path))["media"] == {
        "type": "tree",
        "root": "*/GAME[1",
    }


@pytest.mark.parametrize(
    "name", ['A "quoted" #name.EXE', "BACK\\SLASH.EXE", "x: y.EXE", "*star.EXE"]
)
def test_a_draft_survives_the_names_media_carries(
    touch: Touch, tmp_path: Path, name: str
) -> None:
    _ = touch(tmp_path / name)

    assert fill_draft(write_draft(tmp_path))["run"] == {"exec": name}


def test_the_media_name_cannot_inject_keys_into_the_draft(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME.EXE")
    _ = touch(tmp_path / "X.ISO")

    data = fill_draft(write_draft(tmp_path, "evil\nlicense: Free\nsource:\n x.zip"))

    assert "license" not in data
    assert "source" not in data


def test_a_drafted_id_stays_a_string(touch: Touch, tmp_path: Path) -> None:
    _ = touch(tmp_path / "GAME.EXE")

    assert fill_draft(write_draft(tmp_path, "0x10.zip"))["id"] == "0x10"
    assert fill_draft(write_draft(tmp_path, "---.zip"))["id"] == "Filled"


def test_a_name_that_cannot_be_written_is_not_drafted(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "GAME\udcff.EXE")

    text = write_draft(tmp_path)

    _ = text.encode("utf-8")
    assert "its name cannot be written as YAML" in text


def test_no_drafted_note_is_glued_to_its_value(touch: Touch, tmp_path: Path) -> None:
    _ = touch(tmp_path / "GAME.EXE")

    text = write_draft(tmp_path, "a-very-long-name-for-an-archive-of-a-game.zip")

    assert fill_draft(text)["id"] == "a-very-long-name-for-an-archive-of-a-game"


# --- generated files -------------------------------------------------------


def test_game_ini_for_a_tree_game(write_recipe: RecipeWriter) -> None:
    loaded = recipe.load(
        write_recipe(
            run={"exec": "GAME.EXE", "workdir": "GAME"},
            setup={"exec": "SETUP.EXE"},
        )
    )

    assert parse_ini(builder.render_game_ini(loaded, None)) == {
        "game": {"id": "demo", "name": "Demo", "longname": "Demo"},
        "media": {"type": "tree", "tree": "data"},
        "setup": {"exec": "SETUP.EXE"},
        "run": {"workdir": "GAME", "exec": "GAME.EXE"},
    }


def test_game_ini_for_a_disc_game(write_recipe: RecipeWriter) -> None:
    loaded = recipe.load(
        write_recipe(
            media={"type": "disc", "image": "*.iso"},
            install={"exec": "INSTALL.EXE", "marker": "GAME\\GAME.BAT"},
        )
    )

    ini = parse_ini(builder.render_game_ini(loaded, "GAME.ISO"))

    assert ini["media"] == {"type": "disc", "image": "media/GAME.ISO"}
    assert ini["install"] == {
        "drive": "D",
        "exec": "INSTALL.EXE",
        "marker": "GAME\\GAME.BAT",
    }
    assert "setup" not in ini


@pytest.mark.parametrize(
    ("genre", "categories"),
    [
        ("Strategy", "Game;StrategyGame;"),
        (" adventure ", "Game;AdventureGame;"),
        ("RPG", "Game;RolePlaying;"),
        ("Interactive fiction", "Game;"),
    ],
)
def test_desktop_categories_use_only_registered_names(
    genre: str, categories: str
) -> None:
    assert builder.desktop_categories(genre) == categories


def test_the_default_genre_is_simply_a_game(write_recipe: RecipeWriter) -> None:
    entry = builder.render_desktop(recipe.load(write_recipe()), "x")

    assert parse_ini(entry)["Desktop Entry"]["GenericName"] == "Game"


def test_the_desktop_entry_starts_the_game_command(write_recipe: RecipeWriter) -> None:
    entry = builder.render_desktop(recipe.load(write_recipe(genre="Strategy")), "x")

    assert parse_ini(entry) == {
        "Desktop Entry": {
            "Type": "Application",
            "Version": "1.5",
            "Name": "Demo",
            "GenericName": "Strategy game",
            "Comment": "A demonstration game",
            "Exec": "doskeep-demo",
            "TryExec": "doskeep-demo",
            "Icon": "x",
            "Terminal": "false",
            "Categories": "Game;StrategyGame;",
            "Keywords": "DOS;DOSBox;retro;doskeep;",
            "StartupNotify": "true",
            "StartupWMClass": "doskeep-demo",
        }
    }


def test_the_metainfo_is_well_formed_for_hostile_prose(
    write_recipe: RecipeWriter,
) -> None:
    loaded = recipe.load(
        write_recipe(
            name="Tom & Jerry <3",
            summary="Cat </summary> mouse",
            description="A & B\n<p>break</p>",
            homepage="https://en.wikipedia.org/wiki/Dune_(video_game)?a=1&b=2",
        )
    )

    root = ET.fromstring(builder.render_metainfo(loaded))  # noqa: S314  # our own output

    assert root.findtext("id") == "io.github.michal_b_bozek.doskeep.demo"
    assert root.findtext("name") == "Tom & Jerry <3"
    assert root.findtext("summary") == "Cat </summary> mouse"
    assert root.findtext("url") == loaded.homepage
    assert root.findtext("launchable") == "doskeep-demo.desktop"
    assert root.findtext("project_license") == "LicenseRef-Proprietary-Game-Data"


def test_a_recipe_without_a_homepage_gets_the_repository(
    write_recipe: RecipeWriter,
) -> None:
    root = ET.fromstring(builder.render_metainfo(recipe.load(write_recipe())))  # noqa: S314

    assert root.findtext("url") == "https://github.com/michal-b-bozek/doskeep"


def test_the_man_page_heading_names_the_command_in_section_6(
    write_recipe: RecipeWriter,
) -> None:
    page = builder.render_manpage(recipe.load(write_recipe()), date(2026, 9, 5))

    (heading,) = [line for line in page.splitlines() if line.startswith(".TH ")]
    # Quoted words, as roff reads them; a backslash is roff's, not a shell's.
    words = shlex.shlex(heading, posix=True)
    words.escape = ""
    words.whitespace_split = True
    assert list(words) == [
        ".TH",
        "DOSKEEP\\-DEMO",
        "6",
        "2026-09-05",
        "doskeep",
        "doskeep games",
    ]


def test_roff_escape_neutralises_requests_and_escapes() -> None:
    assert builder.roff_escape("a\\b\n.TH x\n'quote\nplain") == (
        "a\\eb\n\\&.TH x\n\\&'quote\nplain"
    )


# --- icons -----------------------------------------------------------------


def write_png(path: Path, size: int) -> Path:
    from PIL import Image  # noqa: PLC0415

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (size, size), (255, 0, 0, 255)).save(path)
    return path


def test_icons_are_rendered_without_upscaling(tmp_path: Path) -> None:
    source = write_png(tmp_path / "ICON.PNG", 64)

    sizes = builder.render_icons(source, tmp_path / "icons", "doskeep-demo")

    assert sizes == [32, 48, 64]
    assert (tmp_path / "icons/64x64/apps/doskeep-demo.png").is_file()
    assert not (tmp_path / "icons/128x128").exists()


def test_a_tiny_icon_still_gets_the_smallest_size(tmp_path: Path) -> None:
    source = write_png(tmp_path / "ICON.PNG", 16)

    assert builder.render_icons(source, tmp_path / "icons", "x") == [32]


def test_an_unreadable_icon_is_not_a_failure(touch: Touch, tmp_path: Path) -> None:
    source = touch(tmp_path / "DUNE2.ICO", b"MZ this is a DOS program")

    assert builder.render_icons(source, tmp_path / "icons", "x") == []


def test_a_corrupt_png_falls_back_to_the_stock_icon(tmp_path: Path) -> None:
    source = write_png(tmp_path / "ICON.PNG", 64)
    data = bytearray(source.read_bytes())
    data[data.index(b"IDAT") + 6] ^= 0xFF
    _ = source.write_bytes(bytes(data))

    assert builder.render_icons(source, tmp_path / "icons", "x") == []
    assert not (tmp_path / "icons").exists()


def test_an_icon_that_would_decode_too_large_falls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image  # noqa: PLC0415

    source = write_png(tmp_path / "ICON.PNG", 64)
    # Pillow refuses an image over twice this many pixels as a bomb.
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)

    assert builder.render_icons(source, tmp_path / "icons", "x") == []


def test_an_icon_that_cannot_be_written_fails_rather_than_falls_back(
    tmp_path: Path,
) -> None:
    source = write_png(tmp_path / "ICON.PNG", 64)
    _ = (tmp_path / "icons").write_text("in the way", encoding="utf-8")

    with pytest.raises(OSError, match="icons"):
        _ = builder.render_icons(source, tmp_path / "icons", "x")


def test_the_icon_is_found_ignoring_case(touch: Touch, tmp_path: Path) -> None:
    icon = touch(tmp_path / "GAME/Game.Ico")

    assert builder.files_matching(tmp_path, "game.ico") == [icon]
    assert builder.files_matching(tmp_path, "other.ico") == []


def test_a_copy_error_names_its_first_failure_and_counts_the_rest() -> None:
    error = shutil.Error([("a", "b", "no space"), ("c", "d", "no space")])

    assert builder.describe_os_error(error) == "a: no space (and 1 more)"


def test_a_shutil_error_without_a_list_of_failures_is_its_text() -> None:
    error = shutil.SameFileError("a and b are the same file")

    assert builder.describe_os_error(error) == "a and b are the same file"


# --- composing the DOSBox config -------------------------------------------


def test_profiles_come_in_order_then_the_recipes_own_block(
    profiles: Path, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(
        write_recipe(
            dosbox_profiles=["dualopl2", "ega"],
            dosbox_conf="[cpu]\ncpu_cycles = 20000\ncpu_cycles_protected = auto\n",
        )
    )

    text = builder.compose_dosbox_conf(loaded, profiles)

    dual = text.index("# --- profile: dualopl2 ---\n[sblaster]\noplmode = dualopl2\n")
    ega = text.index("# --- profile: ega ---\n[dosbox]\nmachine = ega\n")
    own = text.index(
        "# --- this game's own settings ---\n[cpu]\ncpu_cycles = 20000\n"
        + "cpu_cycles_protected = auto\n"
    )
    assert dual < ega < own
    assert "~/.config/doskeep/demo.conf" in text


def test_a_recipe_with_nothing_to_compose_says_so(write_recipe: RecipeWriter) -> None:
    text = builder.compose_dosbox_conf(recipe.load(write_recipe()), Path("/none"))

    assert text == builder.NO_OVERRIDES


def test_an_unknown_profile_lists_the_real_ones(
    profiles: Path, write_recipe: RecipeWriter
) -> None:
    path = write_recipe(dosbox_profiles=["vga"])

    with pytest.raises(
        BuildError, match=r"no DOSBox profile named 'vga'.*dualopl2, ega"
    ):
        _ = builder.compose_dosbox_conf(recipe.load(path), profiles)


def test_a_missing_profile_directory_is_not_blamed_on_the_name(
    tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(write_recipe(dosbox_profiles=["ega"]))

    with pytest.raises(BuildError, match=r"there is no profile directory at"):
        _ = builder.compose_dosbox_conf(loaded, tmp_path / "absent")


def test_a_directory_named_like_a_profile_is_not_one(
    profiles: Path, write_recipe: RecipeWriter
) -> None:
    (profiles / "vga.conf").mkdir()

    with pytest.raises(BuildError, match="no DOSBox profile named 'vga'"):
        _ = builder.compose_dosbox_conf(
            recipe.load(write_recipe(dosbox_profiles="vga")), profiles
        )


def test_a_profile_that_is_not_utf8_names_itself(
    profiles: Path, write_recipe: RecipeWriter
) -> None:
    _ = (profiles / "bad.conf").write_bytes(b"[cpu]\n# caf\xe9\n")

    with pytest.raises(BuildError, match=r"bad\.conf: cannot be read"):
        _ = builder.compose_dosbox_conf(
            recipe.load(write_recipe(dosbox_profiles="bad")), profiles
        )


# --- staging ---------------------------------------------------------------


def host(tmp_path: Path) -> BuildHost:
    return BuildHost(packager="Ada <ada@example.com>", profile_dir=tmp_path / "none")


@pytest.fixture
def staged_tree(touch: Touch, tmp_path: Path, write_recipe: RecipeWriter) -> Path:
    media = tmp_path / "media"
    _ = touch(media / "Demo/demo.exe")
    _ = touch(media / "Demo/SAVE/.keep")
    _ = write_png(media / "Demo/DEMO.PNG", 48)
    loaded = recipe.load(
        write_recipe(icon="demo.png", dosbox_conf="[cpu]\ncpu_cycles = 3000\n")
    )
    return builder.stage(loaded, media, tmp_path / "work", host=host(tmp_path))


def test_staging_a_tree_game_lays_out_every_file(
    files_under: Callable[[Path], list[str]], staged_tree: Path
) -> None:
    assert staged_tree.name == "doskeep-game-demo-1.0"
    ini = parse_ini((staged_tree / "game.ini").read_text(encoding="utf-8"))
    assert ini["media"] == {"type": "tree", "tree": "data"}
    assert files_under(staged_tree) == [
        "dosbox.conf",
        "doskeep-demo.6",
        "doskeep-demo.desktop",
        "game.ini",
        "icons/32x32/apps/doskeep-demo.png",
        "icons/48x48/apps/doskeep-demo.png",
        "io.github.michal_b_bozek.doskeep.demo.metainfo.xml",
        "payload/data/DEMO.PNG",
        "payload/data/SAVE/.keep",
        "payload/data/demo.exe",
    ]


def test_a_staged_tree_has_predictable_modes(staged_tree: Path) -> None:
    paths = list(staged_tree.rglob("*"))

    assert {p.stat().st_mode & 0o777 for p in paths if p.is_dir()} == {0o755}
    assert {p.stat().st_mode & 0o777 for p in paths if p.is_file()} == {0o644}


def test_a_staged_tree_carries_the_recipes_conf_and_icon(
    staged_tree: Path,
) -> None:
    conf = parse_ini((staged_tree / "dosbox.conf").read_text(encoding="utf-8"))
    desktop = (staged_tree / "doskeep-demo.desktop").read_text(encoding="utf-8")

    assert conf == {"cpu": {"cpu_cycles": "3000"}}
    assert parse_ini(desktop)["Desktop Entry"]["Icon"] == "doskeep-demo"


def test_staging_falls_back_to_a_stock_icon(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/DEMO.EXE")
    loaded = recipe.load(write_recipe(icon="missing.ico"))

    staged = builder.stage(
        loaded, tmp_path / "media", tmp_path / "w", host=host(tmp_path)
    )

    desktop = (staged / "doskeep-demo.desktop").read_text(encoding="utf-8")
    assert parse_ini(desktop)["Desktop Entry"]["Icon"] == "applications-games"
    assert not (staged / "icons").exists()


def test_staging_uses_the_recipes_own_svg_when_the_media_has_none(
    svg: str, touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/DEMO.EXE")
    path = write_recipe()
    _ = path.with_name("icon.svg").write_text(svg, encoding="utf-8")

    staged = builder.stage(
        recipe.load(path), tmp_path / "media", tmp_path / "w", host=host(tmp_path)
    )

    desktop = (staged / "doskeep-demo.desktop").read_text(encoding="utf-8")
    icon = staged / "icons/scalable/apps/doskeep-demo.svg"
    assert parse_ini(desktop)["Desktop Entry"]["Icon"] == "doskeep-demo"
    assert icon.read_text(encoding="utf-8") == svg


def test_the_recipes_own_icon_is_icon_svg_in_its_folder(
    svg: str, touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/DEMO.EXE")
    path = write_recipe()
    _ = path.with_name("demo.svg").write_text(svg, encoding="utf-8")
    _ = path.parent.with_name("demo.svg").write_text(svg, encoding="utf-8")
    loaded = recipe.load(path)

    staged = builder.stage(
        loaded, tmp_path / "media", tmp_path / "w", host=host(tmp_path)
    )

    assert builder.recipe_icon_source(loaded) == path.parent / "icon.svg"
    assert not (staged / "icons").exists()


def test_the_medias_icon_wins_over_the_recipes_svg(
    svg: str, touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/DEMO.EXE")
    _ = write_png(tmp_path / "media/DEMO.PNG", 32)
    path = write_recipe(icon="demo.png")
    _ = path.with_name("icon.svg").write_text(svg, encoding="utf-8")

    staged = builder.stage(
        recipe.load(path), tmp_path / "media", tmp_path / "w", host=host(tmp_path)
    )

    assert (staged / "icons/32x32/apps/doskeep-demo.png").is_file()
    assert not (staged / "icons/scalable").exists()


def without_pillow(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make `from PIL import Image` fail, as on a machine without Pillow."""
    monkeypatch.setitem(sys.modules, "PIL", None)
    monkeypatch.setitem(sys.modules, "PIL.Image", None)


def test_without_pillow_no_icon_is_rendered(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = write_png(tmp_path / "ICON.PNG", 64)
    without_pillow(monkeypatch)

    assert builder.render_icons(source, tmp_path / "icons", "doskeep-demo") == []
    assert not (tmp_path / "icons").exists()


def test_without_pillow_the_recipes_svg_is_still_the_icon(
    monkeypatch: pytest.MonkeyPatch,
    svg: str,
    touch: Touch,
    tmp_path: Path,
    write_recipe: RecipeWriter,
) -> None:
    _ = touch(tmp_path / "media/DEMO.EXE")
    _ = write_png(tmp_path / "media/DEMO.PNG", 32)
    path = write_recipe(icon="demo.png")
    _ = path.with_name("icon.svg").write_text(svg, encoding="utf-8")
    without_pillow(monkeypatch)

    staged = builder.stage(
        recipe.load(path), tmp_path / "media", tmp_path / "w", host=host(tmp_path)
    )

    desktop = (staged / "doskeep-demo.desktop").read_text(encoding="utf-8")
    assert parse_ini(desktop)["Desktop Entry"]["Icon"] == "doskeep-demo"
    assert [
        p.relative_to(staged).as_posix() for p in (staged / "icons").rglob("*.*")
    ] == ["icons/scalable/apps/doskeep-demo.svg"]


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (b"<svg", "it is not well-formed XML"),
        (b'<html xmlns="http://www.w3.org/1999/xhtml"/>', "it is not an SVG image"),
        (b'<!DOCTYPE svg [<!ENTITY x "y">]><svg/>', "it declares a document type"),
        ("<svg/>".encode("utf-16"), "it is not UTF-8 text"),
        ("<svg/>".encode("utf-16-le"), "it is not UTF-8 text"),
        (
            '<!DOCTYPE svg [<!ENTITY x "y">]><svg/>'.encode("utf-16-le"),
            "it is not UTF-8 text",
        ),
        (
            b'<?xml version="1.0" encoding="ISO-8859-1"?>'
            + b"<svg><title>\xe9</title></svg>",
            "it is not UTF-8 text",
        ),
        (b" " * (builder.MAX_RECIPE_ICON_BYTES + 1), "it is larger than 1 MiB"),
    ],
    ids=[
        "malformed",
        "not-svg",
        "doctype",
        "utf-16",
        "utf-16-without-a-byte-order-mark",
        "utf-16-doctype-without-a-byte-order-mark",
        "latin-1",
        "too-large",
    ],
)
def test_a_recipe_icon_that_is_not_a_plain_svg_is_refused_with_a_warning(
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    write_recipe: RecipeWriter,
    content: bytes,
    problem: str,
) -> None:
    path = write_recipe()
    _ = path.with_name("icon.svg").write_bytes(content)

    with caplog.at_level("WARNING", logger="doskeep"):
        placed = builder.place_recipe_icon(recipe.load(path), tmp_path / "icons")

    assert not placed
    assert not (tmp_path / "icons").exists()
    assert [record.levelname for record in caplog.records] == ["WARNING"]
    assert f"{problem}; the package gets the stock games icon" in caplog.text


def svg_at(svg: str, offset: int) -> bytes:
    """Return the SVG with a comment before it, so `<svg` starts at offset."""
    padding = "<!--" + "x" * (offset - 7) + "-->" if offset else ""
    data = (padding + svg).encode("utf-8")
    assert data.index(b"<svg") == offset
    return data


@pytest.mark.parametrize(
    "offset",
    [0, builder.SVG_SNIFF_BYTES - 1],
    ids=["first-byte", "last-byte-of-the-window"],
)
def test_an_svg_tag_within_the_first_256_bytes_passes(svg: str, offset: int) -> None:
    assert builder.svg_problem(svg_at(svg, offset)) == ""


def test_an_svg_tag_after_the_first_256_bytes_is_refused(svg: str) -> None:
    data = svg_at(svg, builder.SVG_SNIFF_BYTES)

    assert "after the first 256 bytes" in builder.svg_problem(data)


SVG_URI = "http://www.w3.org/2000/svg"
NS = f'xmlns="{SVG_URI}" xmlns:xlink="http://www.w3.org/1999/xlink"'


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        ("<script>x()</script>", "it uses the <script> element"),
        ('<image href="a.png"/>', "it uses the <image> element"),
        ("<foreignObject/>", "it uses the <foreignObject> element"),
        ('<use href="#a"/>', "it uses the <use> element"),
        ("<a/>", "it uses the <a> element"),
        ("<style>rect{}</style>", "it uses the <style> element"),
        (
            '<set attributeName="href" to="https://example.com/x"/>',
            "it uses the <set> element",
        ),
        (
            '<animate attributeName="href" to="https://example.com/x"/>',
            "it uses the <animate> element",
        ),
        (
            '<animateMotion attributeName="href" to="https://example.com/x"/>',
            "it uses the <animateMotion> element",
        ),
        (
            '<animateTransform attributeName="href" to="https://example.com/x"/>',
            "it uses the <animateTransform> element",
        ),
        ('<rect href="a.svg"/>', "it links to another file"),
        ('<rect xlink:href="a.svg"/>', "it links to another file"),
        ('<rect xlink:HREF="a.svg"/>', "it links to another file"),
        ('<rect fill="url(a.svg#p)"/>', "it links to another file"),
        ('<rect fill="URL(a.svg#p)"/>', "it links to another file"),
        ('<rect fill="url(#p) url(http://x)"/>', "it links to another file"),
        (
            '<rect style="url(#p);background:url(http://x)"/>',
            "it links to another file",
        ),
        ('<rect style="fill:\\75 rl(a.svg#p)"/>', "it links to another file"),
        ('<rect fill="u\\rl(a.svg#p)"/>', "it links to another file"),
        ('<rect fill="\\110000 url(a.svg#p)"/>', "it links to another file"),
        ('<rect onclick="x()"/>', "its onclick attribute would run code"),
        ('<rect ONCLICK="x()"/>', "its onclick attribute would run code"),
        (
            f'<rect s:onload="x()" xmlns:s="{SVG_URI}"/>',
            "its onload attribute would run code",
        ),
        (
            '<h:script xmlns:h="http://www.w3.org/1999/xhtml"/>',
            "its <script> element is not SVG",
        ),
        ('<g xmlns=""><rect/></g>', "its <g> element is not SVG"),
        ('<rect fill="url(#p)"/>', ""),
        ("<rect fill=\"url( '#p')\"/>", ""),
        ('<rect fill="url(  a.svg#p)"/>', "it links to another file"),
        ('<rect style="fill:url(#p)"/>', ""),
    ],
    ids=[
        "script",
        "image",
        "foreign-object",
        "use",
        "a",
        "style",
        "set",
        "animate",
        "animate-motion",
        "animate-transform",
        "href",
        "xlink-href",
        "xlink-href-upper-case",
        "url",
        "url-upper-case",
        "url-after-a-local-one",
        "url-in-style-after-a-local-one",
        "url-css-escaped",
        "url-css-escaped-letter",
        "url-after-an-out-of-range-escape",
        "event-handler",
        "event-handler-upper-case",
        "event-handler-prefixed",
        "xhtml-element",
        "element-in-no-namespace",
        "local-url",
        "local-url-quoted",
        "url-after-whitespace",
        "local-url-in-style",
    ],
)
def test_an_svg_that_could_run_code_or_reach_another_file_is_refused(
    body: str, problem: str
) -> None:
    data = f"<svg {NS}>{body}</svg>".encode()

    assert builder.svg_problem(data) == problem


PREFIXED_ROOT = "its root element must be written <svg, with no namespace prefix"


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        (f'<s:svg xmlns:s="{SVG_URI}"/>', PREFIXED_ROOT),
        (f'<!-- <svg --><s:svg xmlns:s="{SVG_URI}"/>', PREFIXED_ROOT),
        (
            f'<?xml-stylesheet href="a.css"?><svg {NS}/>',
            "it holds a processing instruction",
        ),
        (
            f'<?xml version="1.0"?>\n<svg {NS}><?xml-stylesheet href="a.css"?></svg>',
            "it holds a processing instruction",
        ),
        (f'\ufeff<?xml version="1.0"?>\n<!-- a -->\n<svg {NS}/>', ""),
    ],
    ids=[
        "prefixed-root",
        "prefixed-root-after-a-commented-svg",
        "stylesheet-first",
        "stylesheet-inside",
        "declaration-and-comment",
    ],
)
def test_an_svg_is_read_as_written_before_it_is_parsed(text: str, problem: str) -> None:
    assert builder.svg_problem(text.encode()) == problem


def test_an_inkscape_icon_with_its_editor_metadata_is_allowed() -> None:
    data = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg {NS} viewBox="0 0 128 128"
     xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"
     xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"
     xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
     xmlns:dc="http://purl.org/dc/elements/1.1/"
     xmlns:cc="http://creativecommons.org/ns#"
     inkscape:version="1.3" sodipodi:docname="demo.svg">
  <sodipodi:namedview id="view" inkscape:zoom="4">
    <inkscape:page x="0" y="0" width="128" height="128"/>
  </sodipodi:namedview>
  <metadata>
    <rdf:RDF>
      <cc:Work rdf:about="">
        <dc:title>Demo</dc:title>
        <cc:license rdf:resource="http://creativecommons.org/publicdomain/zero/1.0/"/>
      </cc:Work>
    </rdf:RDF>
  </metadata>
  <rect inkscape:label="Layer 1" style="fill:url(#g)" width="128" height="128"/>
</svg>
""".encode()

    assert builder.svg_problem(data) == ""


def test_a_recipe_icon_that_is_a_symlink_is_refused(
    svg: str, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    secret = tmp_path / "secret"
    _ = secret.write_text(svg, encoding="utf-8")
    path = write_recipe()
    path.with_name("icon.svg").symlink_to(secret)

    assert not builder.place_recipe_icon(recipe.load(path), tmp_path / "icons")
    assert not (tmp_path / "icons").exists()


def test_a_recipe_icon_that_is_a_dangling_symlink_is_refused_with_a_warning(
    caplog: pytest.LogCaptureFixture, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    path = write_recipe()
    icon = path.with_name("icon.svg")
    icon.symlink_to(tmp_path / "missing.svg")
    loaded = recipe.load(path)

    assert builder.read_recipe_icon(icon) == (None, "it is a symbolic link")
    assert builder.recipe_icon_problem(loaded) == f"{icon}: it is a symbolic link"
    with caplog.at_level("WARNING", logger="doskeep"):
        assert not builder.place_recipe_icon(loaded, tmp_path / "icons")
    assert [record.levelname for record in caplog.records] == ["WARNING"]
    assert f"not using {icon}: it is a symbolic link" in caplog.text
    assert not (tmp_path / "icons").exists()


def test_a_recipe_icon_that_is_a_directory_is_refused(
    write_recipe: RecipeWriter,
) -> None:
    icon = write_recipe().with_name("icon.svg")
    icon.mkdir()

    assert builder.read_recipe_icon(icon) == (None, "it is not a regular file")


@pytest.mark.needs_unprivileged
def test_a_recipe_icon_that_cannot_be_read_is_refused(
    svg: str, write_recipe: RecipeWriter
) -> None:
    icon = write_recipe().with_name("icon.svg")
    _ = icon.write_text(svg, encoding="utf-8")
    icon.chmod(0)

    assert builder.read_recipe_icon(icon) == (
        None,
        "it cannot be read (Permission denied)",
    )


SHIPPED_RECIPES = Path(__file__).resolve().parents[2] / "recipes"


def test_a_shipped_recipes_icon_is_declared_mit(tmp_path: Path) -> None:
    loaded = recipe.load(SHIPPED_RECIPES / "dune" / "recipe.yaml")
    assert builder.place_recipe_icon(loaded, tmp_path / "icons")

    assert builder.declares_recipe_icon_mit(loaded, tmp_path)


def test_an_icon_beside_a_recipe_doskeep_does_not_ship_is_not_declared_mit(
    tmp_path: Path,
) -> None:
    private = tmp_path / "private" / "dune"
    _ = shutil.copytree(SHIPPED_RECIPES / "dune", private)
    loaded = recipe.load(private / "recipe.yaml")
    assert builder.place_recipe_icon(loaded, tmp_path / "stage" / "icons")

    assert not builder.declares_recipe_icon_mit(loaded, tmp_path / "stage")


def test_a_shipped_recipe_without_its_icon_staged_declares_no_mit(
    tmp_path: Path,
) -> None:
    loaded = recipe.load(SHIPPED_RECIPES / "dune" / "recipe.yaml")

    assert not builder.declares_recipe_icon_mit(loaded, tmp_path)


def test_the_recipe_icon_problem_names_the_file_and_the_reason(
    write_recipe: RecipeWriter,
) -> None:
    path = write_recipe()
    _ = path.with_name("icon.svg").write_bytes(b"<svg")

    assert builder.recipe_icon_problem(recipe.load(path)) == (
        f"{path.with_name('icon.svg')}: it is not well-formed XML"
    )


def test_a_recipe_without_an_svg_has_no_icon_problem(
    write_recipe: RecipeWriter,
) -> None:
    assert builder.recipe_icon_problem(recipe.load(write_recipe())) == ""


def disc_recipe(write_recipe: RecipeWriter) -> recipe.Recipe:
    return recipe.load(
        write_recipe(
            media={"type": "disc", "image": "*.iso"},
            install={"exec": "INSTALL.EXE", "marker": "GAME\\GAME.BAT"},
        )
    )


def test_staging_a_cue_rip_keeps_the_tracks_with_the_sheet(
    files_under: Callable[[Path], list[str]],
    touch: Touch,
    tmp_path: Path,
    write_recipe: RecipeWriter,
) -> None:
    (tmp_path / "media/rip").mkdir(parents=True)
    _ = (tmp_path / "media/rip/GAME.CUE").write_text(
        'FILE "GAME (Track 1).BIN" BINARY\n  TRACK 01 MODE1/2352\n'
        + 'FILE "game (track 2).bin" BINARY\n  TRACK 02 AUDIO\n',
        encoding="utf-8",
    )
    _ = touch(tmp_path / "media/rip/GAME (Track 1).BIN")
    _ = touch(tmp_path / "media/rip/GAME (Track 2).BIN")
    _ = touch(tmp_path / "media/rip/README.TXT")
    _ = touch(tmp_path / "media/other/OTHER.BIN")

    staged = builder.stage(
        disc_recipe(write_recipe),
        tmp_path / "media",
        tmp_path / "w",
        host=host(tmp_path),
    )

    ini = parse_ini((staged / "game.ini").read_text(encoding="utf-8"))
    assert ini["media"]["image"] == "media/GAME.CUE"
    assert files_under(staged / "payload") == [
        "media/GAME (Track 1).BIN",
        "media/GAME (Track 2).BIN",
        "media/GAME.CUE",
    ]


def test_staging_a_cue_rip_whose_track_is_missing_fails_the_build(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    rip = tmp_path / "media/rip"
    rip.mkdir(parents=True)
    _ = (rip / "GAME.CUE").write_text("FILE GAME.BIN BINARY\n", encoding="utf-8")
    _ = touch(rip / "OTHER.BIN")

    with pytest.raises(BuildError) as raised:
        _ = builder.stage(
            disc_recipe(write_recipe),
            tmp_path / "media",
            tmp_path / "w",
            host=host(tmp_path),
        )

    assert str(raised.value) == (
        "GAME.CUE: the cue sheet names 'GAME.BIN', which is not beside it"
    )


@pytest.mark.parametrize("name", ["DISC\udcff.ISO", "DISC\n.ISO"])
def test_a_disc_image_that_cannot_be_recorded_fails_the_build(
    touch: Touch, tmp_path: Path, write_recipe: RecipeWriter, name: str
) -> None:
    _ = touch(tmp_path / "media" / name)

    with pytest.raises(BuildError, match="cannot be recorded in the package"):
        _ = builder.stage(
            disc_recipe(write_recipe),
            tmp_path / "media",
            tmp_path / "w",
            host=host(tmp_path),
        )


def test_staging_composes_the_profiles_the_host_points_at(
    touch: Touch, tmp_path: Path, profiles: Path, write_recipe: RecipeWriter
) -> None:
    _ = touch(tmp_path / "media/DEMO.EXE")
    loaded = recipe.load(write_recipe(dosbox_profiles=["ega"]))
    with_profiles = BuildHost(packager="x", profile_dir=profiles)

    staged = builder.stage(
        loaded, tmp_path / "media", tmp_path / "w", host=with_profiles
    )

    conf = parse_ini((staged / "dosbox.conf").read_text(encoding="utf-8"))
    assert conf == {"dosbox": {"machine": "ega"}}


def test_a_tool_whose_output_is_not_utf8_is_still_reported(stub_tool: StubTool) -> None:
    _ = stub_tool("doskeep-stub", r"printf 'bad \377 byte\n' >&2; exit 1")

    with pytest.raises(BuildError, match="doskeep-stub failed:\nbad \ufffd byte"):
        builder.run_tool(["doskeep-stub"], "doskeep-stub")
