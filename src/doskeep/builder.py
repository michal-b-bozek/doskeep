# SPDX-License-Identifier: MIT
"""Stage a game from a recipe and the media a person supplies.

Everything here is format-neutral: it decides what a game package holds, not
how a distribution wraps it. It unpacks the media safely, finds the game in
it with DOS-style case-insensitive matching, and writes `game.ini`, the
composed DOSBox config, the desktop entry, the AppStream file, the man page
and the icons into a staged tree.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from fnmatch import fnmatch
from importlib import metadata
import logging
import lzma
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
from string import Template
import subprocess
import sys
import tarfile
from typing import TYPE_CHECKING, Final, cast
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as xml_escape
import zipfile
import zlib

from doskeep.config import SHARE
from doskeep.recipe import CONTROL_RE, DEFAULT_GENRE, ICON_FILE

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from doskeep.recipe import Recipe

logger = logging.getLogger(__name__)

RUNNABLE_SUFFIXES: Final = frozenset({".exe", ".com", ".bat"})
DISC_SUFFIXES: Final = frozenset({".iso", ".cue", ".bin", ".img"})
# A Media Descriptor sheet, with its .mdf data file beside it. DOSBox Staging
# mounts only ISO images and cue sheets, so doskeep refuses one.
MDS_SUFFIX: Final = ".mds"
TAR_SUFFIXES: Final = frozenset({".tar", ".gz", ".tgz", ".bz2", ".xz"})
# Formats only 7z unpacks; the standard library handles zip and tar.
SEVEN_ZIP_SUFFIXES: Final = frozenset({".7z", ".rar", ".lha", ".arj", ".cab"})
ARCHIVE_SUFFIXES: Final = frozenset({".zip"} | TAR_SUFFIXES | SEVEN_ZIP_SUFFIXES)
# Every ending a media file's name may have, compound tar names included;
# a drafted id leaves it out.
MEDIA_NAME_SUFFIXES: Final = frozenset(
    DISC_SUFFIXES | ARCHIVE_SUFFIXES | {".tar.gz", ".tar.bz2", ".tar.xz"}
)
# A diskette image is told from a CD image by its size: these are the
# standard PC diskette sizes, from 160 KB to 2.88 MB. doskeep cannot mount a
# diskette, so it never takes one for a disc image.
DISKETTE_SUFFIXES: Final = frozenset({".img", ".ima"})
DISKETTE_SIZES: Final = frozenset(
    {163840, 184320, 327680, 368640, 737280, 1228800, 1474560, 2949120}
)
# A cue sheet's FILE line: FILE "name with spaces.bin" BINARY, or
# FILE name.bin BINARY.
CUE_FILE_RE: Final = re.compile(rb'\s*FILE\s+(?:"([^"]*)"|(\S+))', re.IGNORECASE)

STOCK_ICON: Final = "applications-games"
ICON_SIZES: Final = (32, 48, 64, 128, 256)
# A recipe's own icon is a small drawing; anything larger is refused.
MIB: Final = 1024 * 1024
MAX_RECIPE_ICON_BYTES: Final = MIB
# gdk-pixbuf, which GNOME and GTK draw icons with, knows a file is an SVG
# only from an `<svg` in its first 256 bytes.
SVG_SNIFF_BYTES: Final = 256
SVG_NS: Final = "{http://www.w3.org/2000/svg}"
SVG_ROOT: Final = f"{SVG_NS}svg"
# Elements that would run code or pull in something from outside the file;
# the animation elements can set an attribute to a link.
UNSAFE_SVG_ELEMENTS: Final = frozenset(
    {
        "script",
        "image",
        "foreignObject",
        "use",
        "a",
        "style",
        "set",
        "animate",
        "animateMotion",
        "animateTransform",
    }
)
# The metadata namespaces drawing editors write and renderers ignore: an
# icon's elements are SVG or in one of these.
SVG_METADATA_NAMESPACES: Final = frozenset(
    {
        "{http://www.inkscape.org/namespaces/inkscape}",
        "{http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd}",
        "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}",
        "{http://purl.org/dc/elements/1.1/}",
        "{http://creativecommons.org/ns#}",
    }
)
# What may come before an SVG's first start tag: a byte order mark and an
# XML declaration, each optional, then whitespace and comments: the group
# `rest` holds these last, and ends where the first start tag must begin.
_SVG_PROLOGUE: Final = re.compile(
    rb"(?:\xef\xbb\xbf)?(?:<\?xml\s.*?\?>)?(?P<rest>(?:\s|<!--.*?-->)*)", re.DOTALL
)
_SVG_START_TAG: Final = re.compile(rb"<svg[\s/>]")
# A CSS escape: a backslash and up to six hex digits with one optional
# whitespace after them, or a backslash and any other character.
_CSS_ESCAPE: Final = re.compile(r"\\(?:([0-9A-Fa-f]{1,6})\s?|(.))", re.DOTALL)
# A CSS `url(` whose address is not a fragment of this file, `#...`.
_NONLOCAL_URL: Final = re.compile(r"url\((?!\s*['\"]?#)", re.IGNORECASE)
_PACKAGE: Final = Path(__file__).resolve().parent
# The recipes doskeep ships: installed, and in the source tree that is
# running, when doskeep runs from one. Only their icons are doskeep's MIT
# artwork; the icon of any other recipe is not doskeep's to license.
_SOURCE_RECIPES: Final = _PACKAGE.parents[1] / "recipes"
SHIPPED_RECIPE_DIRS: Final = (
    (SHARE / "recipes", _SOURCE_RECIPES)
    if _PACKAGE.parent.name == "src"
    else (SHARE / "recipes",)
)
# What a package that declares a shipped recipe's icon MIT says of it, in
# both formats: where the icon is from, who holds it, and doskeep's licence,
# as LICENSE words them.
RECIPE_ICON_ABOUT: Final = (
    "The icon is the recipe's own, from doskeep, not from the media.\n"
    + "Any lettering in it is drawn with letter outlines from fonts under\n"
    + "the SIL Open Font License, Version 1.1, which keep their own licence;\n"
    + "a comment in the icon names each such font.\n"
)
RECIPE_ICON_HOLDER: Final = "2026 Michał Bogusław Bożek and doskeep contributors"
MIT_PERMISSION: Final = """\
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""
# Recipe genre to the registered Game subcategories of the menu specification.
GENRE_CATEGORIES: Final[Mapping[str, str]] = {
    "action": "ActionGame",
    "adventure": "AdventureGame",
    "arcade": "ArcadeGame",
    "board": "BoardGame",
    "card": "CardGame",
    "puzzle": "LogicGame",
    "logic": "LogicGame",
    "role playing": "RolePlaying",
    "rpg": "RolePlaying",
    "shooter": "Shooter",
    "simulation": "Simulation",
    "sports": "SportsGame",
    "strategy": "StrategyGame",
}


class BuildError(Exception):
    """The media cannot be turned into a package; the message says why."""


# ---------------------------------------------------------------------------
# Unpacking the media
# ---------------------------------------------------------------------------


def extract(source: Path, dest: Path) -> Path:
    """Make the media available as a directory tree under `dest`.

    A directory is copied, a bare disc image is placed as it is, and an
    archive is unpacked. A member that would land outside `dest` is refused;
    a name that merely contains `..`, such as `V1..0`, is kept.

    Returns:
        `dest`.

    Raises:
        BuildError: the media is missing, unknown, a diskette or .mds image,
            damaged or unsafe, or it cannot be copied or unpacked.
    """
    try:
        _extract(source, dest)
        # Media from a read-only disc copies with its read-only folders,
        # which nothing could remove afterwards.
        _make_owner_writable(dest)
    except OSError as exc:  # shutil.Error is an OSError too
        raise BuildError(f"cannot copy {source}: {describe_os_error(exc)}") from None
    return dest


def _make_owner_writable(root: Path) -> None:
    """Let the owner change and remove everything under `root`, links left alone."""
    _add_owner_rights(str(root))
    for directory, dirs, files in os.walk(root):
        for name in (*dirs, *files):
            _add_owner_rights(os.path.join(directory, name))  # noqa: PTH118


def _add_owner_rights(path: str) -> None:
    mode = os.lstat(path).st_mode
    if not stat.S_ISLNK(mode):
        os.chmod(path, mode | (0o700 if stat.S_ISDIR(mode) else 0o600))  # noqa: PTH101


def doskeep_version() -> str:
    """Return the version of the doskeep that is running.

    A game package needs a runtime at least this new to read its `game.ini`.
    """
    return metadata.version("doskeep")


def remove_temporary(path: Path, what: str) -> None:
    """Remove a temporary folder, warning rather than failing when it cannot be.

    `what` names the folder in the warning, such as `build folder`.
    """
    try:
        # A folder left without owner rights, even 0o000, is fixed before
        # it is entered.
        _make_owner_writable(path)
        shutil.rmtree(path)
    except OSError as exc:
        logger.warning(
            "could not remove the %s %s: %s", what, path, describe_os_error(exc)
        )


def _extract(source: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        _ = shutil.copytree(source, dest, dirs_exist_ok=True)
        return
    if not source.is_file():
        raise BuildError(f"no such file or directory: {source}")
    if is_diskette_image(source, source.stat().st_size):
        raise BuildError(diskette_refusal([source.name]))
    if is_mds_image(source):
        raise BuildError(mds_refusal([source.name]))
    suffix = source.suffix.lower()
    if suffix in DISC_SUFFIXES:
        _copy_disc(source, dest)
        return
    if suffix not in ARCHIVE_SUFFIXES:
        raise BuildError(
            f"cannot unpack {source.name!r}; doskeep takes a directory, a disc "
            + f"image ({', '.join(sorted(DISC_SUFFIXES))}) or an archive "
            + f"({', '.join(sorted(ARCHIVE_SUFFIXES))})"
        )
    if suffix in SEVEN_ZIP_SUFFIXES:
        _unpack_7z(source, dest)
        return
    _unpack_archive(source, dest)


def _copy_disc(image: Path, dest: Path) -> None:
    """Copy a disc image into dest; for a cue sheet, exactly the tracks it names.

    A cue sheet is useless without its tracks, and the folder beside it may be
    any folder at all, so nothing else is copied. The tracks are found before
    anything is written.
    """
    tracks = _cue_tracks(image) if image.suffix.lower() == ".cue" else []
    for path in (image, *tracks):
        _ = shutil.copy2(path, dest / path.name)


def _cue_tracks(cue: Path) -> list[Path]:
    """Return the files a cue sheet's `FILE` lines name, each beside the cue.

    Raises:
        BuildError: a named file is not beside the cue, the name holds a
            folder, or more than one file matches it ignoring case.
    """
    tracks: list[Path] = []
    for line in cue.read_bytes().splitlines():
        found = CUE_FILE_RE.match(line)
        if not found:
            continue
        name = os.fsdecode(found[1] if found[1] is not None else found[2])
        shown = printable(name)
        if "/" in name or "\\" in name or name in {"", ".", ".."}:
            raise BuildError(
                f"{cue.name}: the cue sheet names {shown!r}, which is not a file "
                + "beside it; doskeep takes only tracks in the cue sheet's folder"
            )
        track = cue.parent / name
        if not track.is_file():
            matches = [
                path
                for path in cue.parent.iterdir()
                if path.name.lower() == name.lower() and path.is_file()
            ]
            if not matches:
                raise BuildError(
                    f"{cue.name}: the cue sheet names {shown!r}, which is not "
                    + "beside it"
                )
            if len(matches) > 1:
                names = [repr(printable(path.name)) for path in sorted(matches)]
                listed = ", ".join(names[:-1]) + " and " + names[-1]
                each = "all" if names[2:] else "both"
                raise BuildError(
                    f"{cue.name}: the cue sheet names {shown!r}, and {listed} "
                    + f"{each} match it ignoring case; rename all but one"
                )
            track = matches[0]
        tracks.append(track)
    return tracks


def _unpack_archive(source: Path, dest: Path) -> None:
    """Unpack a zip or tar archive into dest, turning every failure into BuildError."""
    if source.suffix.lower() == ".zip":
        try:
            _unpack_zip(source, dest)
        except (NotImplementedError, RuntimeError, zlib.error):
            # zipfile raises these for members compressed by shrink, reduce
            # or implode, for encrypted members, and for a damaged deflate
            # stream.
            raise BuildError(
                f"{source.name!r} uses a compression method or encryption doskeep "
                + "cannot read; unpack it yourself and pass the directory, or use a .7z"
            ) from None
        # UnicodeDecodeError: a zip that says its names are UTF-8 when one
        # is not.
        except (zipfile.BadZipFile, EOFError, OSError, UnicodeDecodeError) as exc:
            raise BuildError(f"cannot unpack {source.name!r}: {exc}") from None
        return
    try:
        with tarfile.open(source) as archive:
            archive.extractall(dest, filter="data")
    except tarfile.FilterError as exc:
        raise BuildError(f"{source.name!r} holds an unsafe path: {exc}") from None
    except (tarfile.TarError, EOFError, OSError, zlib.error, lzma.LZMAError) as exc:
        # A stream damaged partway raises the decompressor's own error: gzip
        # gives zlib.error or BadGzipFile (an OSError), bz2 an OSError, and
        # xz an LZMAError.
        raise BuildError(f"cannot unpack {source.name!r}: {exc}") from None


def _unpack_zip(source: Path, dest: Path) -> None:
    root = dest.resolve()
    with zipfile.ZipFile(source) as archive:
        for member in archive.namelist():
            # A leading slash is stripped and contained, as tar's data
            # filter does; only a member that resolves outside is refused.
            if not (root / member.lstrip("/")).resolve().is_relative_to(root):
                raise BuildError(f"{source.name!r} holds an unsafe path: {member!r}")
        archive.extractall(dest)  # noqa: S202  # every member was checked above


def _unpack_7z(source: Path, dest: Path) -> None:
    extractor = shutil.which("7z") or shutil.which("7za")
    if extractor is None:
        raise BuildError(
            f"{source.suffix!r} archives need the 7z command; "
            + f"{source.name!r} cannot be unpacked without it"
        )
    run_tool(
        [extractor, "x", "-y", f"-o{dest}", str(source)],
        f"7z unpacking {source.name!r}",
    )
    root = dest.resolve()
    escaped = [
        path for path in dest.rglob("*") if not path.resolve().is_relative_to(root)
    ]
    if escaped:
        raise BuildError(f"{source.name!r} holds an unsafe path: {escaped[0]}")


# How much of a failed tool's output a BuildError quotes: the end of it, where
# the reason usually is.
TOOL_OUTPUT_LINES: Final = 40


def run_tool(argv: Sequence[str], what: str) -> None:
    """Run a build tool, quoting the end of its output if it fails.

    Raises:
        BuildError: the tool exited with a non-zero status.
    """
    result = subprocess.run(  # noqa: S603  # our own argv; tools come from PATH
        argv, capture_output=True, text=True, errors="replace", check=False
    )
    if result.returncode != 0:
        output = (result.stdout + result.stderr).splitlines()
        tail = "\n".join(output[-TOOL_OUTPUT_LINES:])
        raise BuildError(f"{what} failed:\n{tail}")


# ---------------------------------------------------------------------------
# Finding things in the media, ignoring case as DOS does
# ---------------------------------------------------------------------------


def find_ci(root: Path, name: str) -> list[Path]:
    """Return every entry under `root` with this name, ignoring case."""
    want = name.lower()
    return sorted(path for path in root.rglob("*") if path.name.lower() == want)


def files_matching(root: Path, pattern: str) -> list[Path]:
    """Return every file under `root` whose name matches a glob, ignoring case."""
    want = pattern.lower()
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and fnmatch(path.name.lower(), want)
    )


def _selects(pattern: str, path: Path) -> bool:
    """Tell whether a `media.root` pattern selects a directory, ignoring case."""
    return PurePosixPath(path.as_posix().lower()).match(pattern.lower())


def directories_matching(root: Path, pattern: str) -> list[Path]:
    """Return every directory under `root` a `media.root` pattern selects."""
    return sorted(
        path for path in root.rglob("*") if path.is_dir() and _selects(pattern, path)
    )


def is_diskette_image(path: Path, size: int) -> bool:
    """Tell whether a file of `size` bytes is a diskette image, by suffix and size."""
    return path.suffix.lower() in DISKETTE_SUFFIXES and size in DISKETTE_SIZES


def is_disc_image(path: Path, size: int) -> bool:
    """Tell whether a file of `size` bytes is a disc image doskeep can mount."""
    return path.suffix.lower() in DISC_SUFFIXES and not is_diskette_image(path, size)


def is_mds_image(path: Path) -> bool:
    """Tell whether a file is a Media Descriptor sheet, which doskeep refuses."""
    return path.suffix.lower() == MDS_SUFFIX


def diskette_refusal(names: Sequence[str], *, advise: bool = True) -> str:
    """Say that the media is diskette images, which doskeep cannot use.

    Without `advise`, for media that holds something usable beside them,
    say only that doskeep does not use them.
    """
    first = printable(names[0])
    if len(names) == 1:
        subject, them = f"{first} is a diskette image", "it"
    else:
        subject, them = f"{first} and {len(names) - 1} more are diskette images", "them"
    if not advise:
        return f"{subject}, which doskeep does not use"
    return (
        f"{subject}, which doskeep cannot use: copy the game's files off {them} "
        + "and give doskeep that directory instead"
    )


def mds_refusal(names: Sequence[str], *, advise: bool = True) -> str:
    """Say that the media is .mds images, which DOSBox Staging cannot mount.

    Without `advise`, for media that holds something usable beside them,
    leave out how to convert them.
    """
    first = printable(names[0])
    kind = "Media Descriptor (.mds) image"
    if len(names) == 1:
        subject, them, those = f"{first} is a {kind}", "it", "that"
    else:
        subject = f"{first} and {len(names) - 1} more are {kind}s"
        them, those = "them", "those"
    if not advise:
        return f"{subject}, which DOSBox Staging cannot mount"
    return (
        f"{subject}, which DOSBox Staging cannot mount: convert {them} to .iso, "
        + f"or to .cue and .bin, and give doskeep {those} instead"
    )


def locate_disc_image(root: Path, pattern: str) -> Path:
    """Pick the disc image `media.image` names, preferring a cue sheet.

    When nothing matches the pattern, any disc image will do, so a recipe
    written against `*.iso` still builds from a `.cue` and `.bin` rip.

    A diskette image or an .mds image is never taken, even when the pattern
    names it. When no disc image is found and the media holds one of those,
    the error says why doskeep cannot use it, even beside a program: a
    program cannot stand in for the disc image a disc recipe needs.

    Raises:
        BuildError: the media holds no usable disc image.
    """
    matches = [
        path
        for path in files_matching(root, pattern)
        if not is_diskette_image(path, path.stat().st_size) and not is_mds_image(path)
    ] or [
        path
        for path in sorted(root.rglob("*"))
        if path.is_file() and is_disc_image(path, path.stat().st_size)
    ]
    if not matches:
        found = survey(root)
        if found.unusable_images:
            raise BuildError(found.refusal())
        raise BuildError(
            f"no disc image matching {pattern!r} in the media you supplied; "
            + "run `doskeep inspect <media>` to see what it holds"
        )
    cues = [path for path in matches if path.suffix.lower() == ".cue"]
    return (cues or matches)[0]


def locate_tree_root(root: Path, recipe: Recipe) -> Path:
    """Return the directory whose contents become the game's C: drive.

    `media.root` names it outright. Otherwise it is the directory holding
    `run.workdir`, or the program itself when there is no working directory.

    Raises:
        BuildError: nothing in the media matches, or the media holds only
            images doskeep cannot use.
    """
    if recipe.media.root:
        matches = directories_matching(root, recipe.media.root)
        if not matches:
            raise BuildError(
                f"media.root {recipe.media.root!r} matched no directory "
                + "(matching ignores case)"
            )
        return matches[0]
    target = (recipe.run.workdir or recipe.run.program).split("\\")[0]
    hits = find_ci(root, target)
    if not hits:
        found = survey(root)
        if found.only_unusable_images:
            raise BuildError(found.refusal())
        raise BuildError(
            f"cannot find {target!r} in the media you supplied, so the directory "
            + "that becomes C: is unknown; set media.root, or run "
            + "`doskeep inspect <media>` to see what it holds"
        )
    return hits[0].parent


# ---------------------------------------------------------------------------
# Describing media for `doskeep inspect`
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MediaSurvey:
    """What a piece of media holds, as far as writing a recipe goes."""

    root: Path
    discs: tuple[Path, ...]
    diskettes: tuple[Path, ...]
    mds_images: tuple[Path, ...]
    runnable: tuple[Path, ...]
    top_level: tuple[str, ...]
    directories: tuple[Path, ...]
    sizes: Mapping[Path, int]

    @property
    def file_count(self) -> int:
        """The number of files in the media."""
        return len(self.sizes)

    @property
    def total_bytes(self) -> int:
        """The size of every file in the media, added up."""
        return sum(self.sizes.values())

    @property
    def looks_empty(self) -> bool:
        """Tell whether nothing worth naming in a recipe was found."""
        return not self.discs and not self.runnable

    @property
    def unusable_images(self) -> tuple[Path, ...]:
        """The diskette and .mds images, which doskeep cannot use."""
        return self.diskettes + self.mds_images

    @property
    def only_unusable_images(self) -> bool:
        """Tell whether the media holds images doskeep cannot use and nothing it can.

        That is, a diskette or .mds image, and no disc image and no program.
        """
        return bool(self.unusable_images) and self.looks_empty

    def refusal(self, *, advise: bool = True) -> str:
        """Say why doskeep cannot use the media's diskette and .mds images.

        Without `advise`, say only that they are not used, not what to do.
        """
        reasons: list[str] = []
        if self.diskettes:
            names = self._names(self.diskettes)
            reasons.append(diskette_refusal(names, advise=advise))
        if self.mds_images:
            names = self._names(self.mds_images)
            reasons.append(mds_refusal(names, advise=advise))
        return "; ".join(reasons)

    def image_note(self) -> str:
        """Say why the media's diskette and .mds images are not used.

        The advice on what to give doskeep instead comes only when the media
        holds nothing usable; beside a disc image or a program, it would
        contradict the choice of that.
        """
        return self.refusal(advise=self.only_unusable_images)

    def _names(self, paths: tuple[Path, ...]) -> list[str]:
        return [str(path.relative_to(self.root)) for path in paths]


def survey(root: Path, source: Path | None = None) -> MediaSurvey:
    """Inventory unpacked media: sizes, disc images and DOS programs.

    Every read happens here, so a report or a draft made from the result
    reads nothing more. `source` is the media as the person named it, for
    the message; it defaults to `root`.

    Raises:
        BuildError: the unpacked media cannot be read.
    """
    try:
        entries = sorted(root.rglob("*"))
        files = [path for path in entries if path.is_file()]
        directories = tuple(path for path in entries if path.is_dir())
        sizes = {path: path.stat().st_size for path in files}
    except OSError as exc:
        shown = root if source is None else source
        raise BuildError(f"cannot read {shown}: {describe_os_error(exc)}") from None
    return MediaSurvey(
        root=root,
        discs=tuple(p for p in files if is_disc_image(p, sizes[p])),
        diskettes=tuple(p for p in files if is_diskette_image(p, sizes[p])),
        mds_images=tuple(p for p in files if is_mds_image(p)),
        runnable=tuple(p for p in files if p.suffix.lower() in RUNNABLE_SUFFIXES),
        top_level=tuple(sorted({p.relative_to(root).parts[0] for p in files})),
        directories=directories,
        sizes=sizes,
    )


def _breaks_a_line(char: str) -> bool:
    return CONTROL_RE.match(char) is not None


def _writable(char: str) -> bool:
    # Lone surrogates come from undecodable bytes in a tar member name; they
    # and the two non-characters cannot go into a UTF-8 file at all.
    code = ord(char)
    return not (0xD800 <= code <= 0xDFFF or code in {0xFFFE, 0xFFFF})  # noqa: PLR2004


def representable(value: str) -> bool:
    """Tell whether every character of a name can be written as UTF-8."""
    return all(_writable(char) for char in value)


def printable(value: str) -> str:
    """Render a name taken from media so it cannot forge a line of a report.

    Line breaks, control characters and unwritable characters become U+FFFD,
    so the reader sees that something was there.
    """
    return "".join(
        char if _writable(char) and not _breaks_a_line(char) else "\ufffd"
        for char in value
    )


def _one_line(text: str) -> str:
    """Flatten text for a trailing `# ...` note in a drafted recipe."""
    return "".join(
        " " if _breaks_a_line(char) or not _writable(char) else char for char in text
    ).strip()


YAML_ESCAPES: Final[Mapping[str, str]] = {
    "\\": "\\\\",
    '"': '\\"',
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
}


def yaml_scalar(value: str) -> str:
    """Render a string as a double-quoted YAML scalar, escaping what must be."""
    out: list[str] = []
    for char in value:
        if char in YAML_ESCAPES:
            out.append(YAML_ESCAPES[char])
        elif _breaks_a_line(char):
            out.append(f"\\u{ord(char):04x}")
        else:
            out.append(char)
    return f'"{"".join(out)}"'


# Where the trailing notes of a drafted recipe line up.
NOTE_COLUMN: Final = 25
# How many other disc images a draft names before it gives a count.
DRAFTED_DISCS: Final = 4
INSTALLER_NAMES: Final = ("INSTALL.EXE", "INSTALL.BAT", "SETUP.EXE", "SETUP.BAT")
NOT_THE_GAME: Final = frozenset(
    {
        *INSTALLER_NAMES,
        "README.BAT",
        "README.EXE",
        "UNINSTAL.EXE",
        "UNZIP.EXE",
        "PKUNZIP.EXE",
        "LHA.EXE",
        "ARJ.EXE",
        "COMMAND.COM",
    }
)


def _noted(text: str, note: str) -> str:
    # The space before `#` matters: glued to a value it would not be a comment.
    return f"{text.ljust(NOTE_COLUMN)} # {_one_line(note)}"


def _guess_program(found: MediaSurvey) -> Path | None:
    """Pick the program most likely to be the game: shallowest, then largest."""
    candidates = [p for p in found.runnable if p.name.upper() not in NOT_THE_GAME]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda p: (len(p.relative_to(found.root).parts), -found.sizes[p]),
    )


def _guess_installer(found: MediaSurvey) -> Path | None:
    by_name = {path.name.upper(): path for path in found.runnable}
    return next((by_name[name] for name in INSTALLER_NAMES if name in by_name), None)


def _rel(found: MediaSurvey, path: Path) -> str:
    return _one_line(str(path.relative_to(found.root)))


def _draft_media(found: MediaSurvey, program: Path | None) -> list[str]:
    if found.discs:
        cues = [d for d in found.discs if d.suffix.lower() == ".cue"]
        image = (cues or list(found.discs))[0]
        lines = [
            _noted("  type: disc", "derived: a disc image is present"),
            _noted(
                f"  image: {yaml_scalar('*' + image.suffix)}",
                f"derived from {_rel(found, image)}",
            ),
        ]
        rest = [d for d in found.discs if d != image]
        if rest:
            more = len(rest) - DRAFTED_DISCS
            names = ", ".join(_rel(found, d) for d in rest[:DRAFTED_DISCS])
            lines.append(
                f"  # other images here: {names}"
                + (f", and {more} more" if more > 0 else "")
            )
        if found.unusable_images:
            lines.append(f"  # {_one_line(found.image_note())}")
        return lines
    lines = [_noted("  type: tree", "derived: no disc image found")]
    if found.unusable_images:
        lines.append(f"  # {_one_line(found.image_note())}")
    # Without media.root, the build takes the directory of the first entry
    # named like the program, so a root is needed only when there are several.
    if program is None or program.parent == found.root:
        return lines
    holding = _directories_holding(found, program)
    if holding < 2:  # noqa: PLR2004
        return lines
    posix = program.parent.relative_to(found.root).as_posix()
    pattern = f"*/{posix}"
    others = [
        d for d in found.directories if d != program.parent and _selects(pattern, d)
    ]
    if others:
        names = ", ".join(_rel(found, d) for d in others[:DRAFTED_DISCS])
        lines.append(_noted("  # root: TODO", f"{pattern!r} also matches {names}"))
    elif _globbable(posix) and representable(posix):
        lines.append(
            _noted(
                f"  root: {yaml_scalar(pattern)}",
                f"guess: the shallowest, then largest, of {holding} directories "
                + f"holding {program.name}",
            )
        )
    else:
        lines.append(
            _noted(
                "  # root: TODO",
                f"{_one_line(posix)} cannot be written as a pattern; write one",
            )
        )
    return lines


def _directories_holding(found: MediaSurvey, program: Path) -> int:
    """Count the directories that hold an entry named like the program."""
    want = program.name.lower()
    entries = (*found.sizes, *found.directories)
    return len({path.parent for path in entries if path.name.lower() == want})


def _globbable(value: str) -> bool:
    """Tell whether a path, used as a pattern, matches itself and nothing else."""
    if any(wildcard in value for wildcard in "*?"):
        return False
    pattern = value.lower()
    return PurePosixPath(f"x/{pattern}").match(f"*/{pattern}")


def _without_media_suffix(name: str) -> str:
    """Drop the longest media suffix a lower-cased name ends with, if any."""
    ending = max(
        (suffix for suffix in MEDIA_NAME_SUFFIXES if name.endswith(suffix)),
        key=len,
        default="",
    )
    return name[: len(name) - len(ending)]


def draft_recipe(found: MediaSurvey, source_name: str) -> str:
    """Render a recipe skeleton from what the media shows.

    Every line is either derived from the media or marked TODO; nothing
    about the game itself is guessed. The result does not load until a
    person fills in the TODOs.
    """
    program = _guess_program(found)
    stem = re.sub(r"[^a-z0-9]+", "-", _without_media_suffix(source_name.lower()))
    stem = stem.strip("-")
    lines = [
        "# SPDX-License-Identifier: MIT",
        f"# Drafted by `doskeep inspect --draft` from {_one_line(source_name)}.",
        "#",
        "# Every TODO needs a person: it describes the game, and the files",
        "# cannot say it. The derived lines are guesses from the media; check",
        "# them against what the game does before trusting the package.",
        "# Save it as <id>/recipe.yaml in a recipe directory: the folder is",
        "# named after its id.",
        "",
        _noted(
            f"id: {yaml_scalar(stem)}" if stem else "id: TODO",
            "TODO: check; becomes doskeep-<id>",
        ),
        "name: TODO",
        _noted("summary: TODO", "one line, becomes the package summary"),
        "# year: 1992",
        "# developer: TODO",
        "# publisher: TODO",
        _noted("# genre: Strategy", "sets the applications-menu category"),
        "",
        _noted("maturity: untested", "untested | builds | plays | verified"),
        "",
        "media:",
        *_draft_media(found, program),
        "",
    ]
    if found.discs:
        lines += [_noted("install:", "a disc game runs its own installer")]
        installer = _guess_installer(found)
        if installer is None:
            lines.append(
                _noted(
                    "  exec: TODO",
                    "no INSTALL or SETUP found beside the image, and doskeep "
                    + "does not look inside it; list the .iso or .bin, not the .cue, "
                    + "with 7z l",
                )
            )
        elif representable(installer.name):
            lines.append(
                _noted(
                    f"  exec: {yaml_scalar(installer.name)}",
                    "guess: found beside the image; check it is on the disc "
                    + "by listing the .iso or .bin, not the .cue, with 7z l",
                )
            )
        else:
            lines.append(_noted("  exec: TODO", "its name cannot be written as YAML"))
        lines += [
            _noted("  marker: TODO", "a file the installer leaves on C: when done"),
            "",
            "run:",
            # The program to run is one the installer writes to C:, so
            # nothing on the disc can say what it is.
            _noted("  exec: TODO", "what the installer leaves on C: to start it"),
            _noted("  # workdir: TODO", "the directory it installs into"),
        ]
    else:
        lines.append("run:")
        if program is None:
            lines.append(_noted("  exec: TODO", "nothing here looked like the game"))
        elif not representable(program.name):
            lines.append(_noted("  exec: TODO", "its name cannot be written as YAML"))
        else:
            lines.append(
                _noted(
                    f"  exec: {yaml_scalar(program.name)}",
                    f"guess: {_rel(found, program)}",
                )
            )
    lines += [
        "",
        _noted(
            "# dosbox_conf: |", "most games of this time need a fixed speed; set one"
        ),
        "#   [cpu]",
        "#   cpu_cycles = 15000",
        "#   cpu_cycles_protected = auto",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# The generated files
# ---------------------------------------------------------------------------


def render_game_ini(recipe: Recipe, image_name: str | None) -> str:
    """Render the `game.ini` that `doskeep-run` reads to start the game."""
    lines = [
        "# Generated by doskeep. Tells doskeep-run how to start this game.",
        "",
        "[game]",
        f"id = {recipe.id}",
        f"name = {recipe.name}",
        f"longname = {recipe.display_name}",
        "",
        "[media]",
        f"type = {recipe.media.type}",
        f"image = media/{image_name}" if image_name else "tree = data",
    ]
    if recipe.install is not None:
        lines += [
            "",
            "[install]",
            f"drive = {recipe.install.drive}",
            f"exec = {recipe.install.program}",
            f"marker = {recipe.install.marker}",
        ]
    for section, program in (("setup", recipe.setup), ("run", recipe.run)):
        if program is None:
            continue
        lines += ["", f"[{section}]"]
        if program.workdir:
            lines.append(f"workdir = {program.workdir}")
        lines.append(f"exec = {program.program}")
    return "\n".join(lines) + "\n"


def desktop_categories(genre: str) -> str:
    """Return the desktop entry's Categories for a genre, registered names only."""
    sub = GENRE_CATEGORIES.get(genre.strip().lower())
    return f"Game;{sub};" if sub else "Game;"


def _desktop_value(text: str) -> str:
    return text.replace("\\", "\\\\")


DESKTOP: Final = Template(
    """[Desktop Entry]
Type=Application
Version=1.5
Name=$name
GenericName=$genre
Comment=$summary
Exec=$command
TryExec=$command
Icon=$icon
Terminal=false
Categories=$categories
Keywords=DOS;DOSBox;retro;doskeep;
StartupNotify=true
StartupWMClass=$command
"""
)


def generic_name(genre: str) -> str:
    """Return the desktop entry's GenericName: `Strategy game`, or just `Game`."""
    return "Game" if genre.strip().lower() == DEFAULT_GENRE.lower() else f"{genre} game"


def render_wrapper(recipe: Recipe) -> str:
    """Render the game command: a shell script that hands over to doskeep-run."""
    return f'#!/bin/sh\nexec /usr/bin/doskeep-run {recipe.id} "$@"\n'


def render_desktop(recipe: Recipe, icon: str) -> str:
    """Render the desktop entry that puts the game in the applications menu."""
    return DESKTOP.substitute(
        name=_desktop_value(recipe.display_name),
        genre=_desktop_value(generic_name(recipe.genre)),
        summary=_desktop_value(recipe.summary),
        command=recipe.command,
        icon=icon,
        categories=desktop_categories(recipe.genre),
    )


METAINFO: Final = Template(
    """<?xml version="1.0" encoding="UTF-8"?>
<!-- Generated by doskeep -->
<component type="desktop-application">
  <id>$appstream_id</id>
  <metadata_license>CC0-1.0</metadata_license>
  <project_license>$license</project_license>
  <name>$name</name>
  <summary>$summary</summary>
  <description>
    <p>$description</p>
  </description>
  <url type="homepage">$homepage</url>
  <launchable type="desktop-id">$command.desktop</launchable>
  <categories>
    <category>Game</category>
  </categories>
</component>
"""
)


def render_metainfo(recipe: Recipe) -> str:
    """Render the AppStream metainfo that software centres read."""
    return METAINFO.substitute(
        appstream_id=recipe.appstream_id,
        license=xml_escape(recipe.license),
        name=xml_escape(recipe.display_name),
        summary=xml_escape(recipe.summary),
        description=xml_escape(recipe.description or recipe.summary),
        homepage=xml_escape(recipe.homepage),
        command=recipe.command,
    )


def manpage_date(today: date | None = None) -> str:
    """Return the man page date as ISO 8601, which no locale changes."""
    day = today or datetime.now().astimezone().date()
    return day.isoformat()


def roff_escape(text: str) -> str:
    r"""Make prose safe for a man page.

    A backslash becomes `\e`, and a line starting with `.` or `'`, which roff
    would read as a request, gets a leading `\&`.
    """
    lines = text.replace("\\", "\\e").splitlines() or [""]
    return "\n".join(f"\\&{line}" if line[:1] in {".", "'"} else line for line in lines)


MANPAGE: Final = Template(
    """.\\" Generated by doskeep. Section 6 is games.
.TH DOSKEEP\\-$idupper 6 "$date" "doskeep" "doskeep games"
.SH NAME
doskeep\\-$id \\- play $name under DOSBox
.SH SYNOPSIS
.B doskeep\\-$id
.RI [ options ]
.SH DESCRIPTION
.B doskeep\\-$id
starts $name in DOSBox Staging with the configuration this package was
built with. It runs \\fBdoskeep\\-run $id\\fR, and every option below is that
command's.
.PP
$description
.SH OPTIONS
.TP
.B \\-\\-setup
Run the game's own sound or video setup program, where the game has one.
.TP
.B \\-\\-install
Run the game's own installer again, keeping the C: drive as it is.
.TP
.B \\-\\-reinstall
Erase this game's writable C: drive and start again from the packaged copy.
.B This deletes your saved games for this title.
.TP
.B \\-\\-dry\\-run
Print the DOSBox command line that would run, and change nothing.
.TP
.B \\-\\-where
Print the path of this game's writable C: drive, and exit.
.TP
.B \\-\\-verbose
Show informational messages on standard error.
.SH FILES
.TP
.I ~/.local/share/doskeep/$id/c/
Your writable C: drive.
Saved games live here, outside the package.
.TP
.I ~/.config/doskeep/$id.conf
Your own DOSBox settings for this game, layered last.
.TP
.I /usr/share/doskeep/games/$id/
The game as installed: read\\-only, and never written to while playing.
.SH ENVIRONMENT
.TP
.B DOSKEEP_DOSBOX
The DOSBox program to run, executed directly rather than through a shell.
.TP
.B DOSKEEP_LOG_LEVEL
debug, info, warning (the default) or error.
.SH SEE ALSO
.BR dosbox (1)
.SH NOTES
This package was assembled locally from media supplied by whoever built it.
The game data is not redistributable.
"""
)


def render_manpage(recipe: Recipe, today: date | None = None) -> str:
    """Render the game command's man page, section 6."""
    return MANPAGE.substitute(
        id=recipe.id,
        idupper=recipe.id.upper().replace("-", "\\-"),
        name=roff_escape(recipe.display_name),
        date=manpage_date(today),
        description=roff_escape(recipe.description or recipe.summary),
    )


def render_icons(source: Path, dest_root: Path, name: str) -> list[int]:
    """Write hicolor PNGs of an icon, returning the sizes written.

    Sizes larger than the source are skipped, except the smallest. An icon
    that cannot be converted, or a machine without Pillow, writes nothing,
    and the package falls back to the recipe's own icon or a stock one.

    Raises:
        OSError: the converted icons could not be written.
    """
    try:
        from PIL import Image  # noqa: PLC0415  # optional at run time
    except ImportError:
        logger.info("Pillow is not installed, so %s gets no icon from the media", name)
        return []
    try:
        with Image.open(source) as image:
            master = image.convert("RGBA")
            resized = {
                # reason: Pillow types resize()'s size argument as partly Unknown.
                size: master.resize((size, size), Image.Resampling.LANCZOS)  # pyright: ignore[reportUnknownMemberType]
                for size in ICON_SIZES
                if max(master.size) >= size or size == ICON_SIZES[0]
            }
    # Pillow raises SyntaxError for some malformed files, and a
    # DecompressionBombError for one that would decode to a huge image.
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        logger.info("cannot convert %s (%s)", source.name, exc)
        return []
    # Only decoding is caught above: a failure to write the icons is the
    # build's own failure, not a reason to fall back.
    for size, picture in resized.items():
        out = dest_root / f"{size}x{size}" / "apps"
        out.mkdir(parents=True, exist_ok=True)
        picture.save(out / f"{name}.png")
    return list(resized)


def recipe_icon_source(recipe: Recipe) -> Path:
    """Return where a recipe's own icon is: `icon.svg` beside `recipe.yaml`."""
    return recipe.path.parent / ICON_FILE


def _scalable_icon(icons: Path, recipe: Recipe) -> Path:
    """Return where a staged tree's icon directory holds the recipe's SVG."""
    return icons / "scalable" / "apps" / f"{recipe.command}.svg"


def recipe_icon_problem(recipe: Recipe) -> str:
    """Say why a recipe's `icon.svg` cannot be its icon, or return ''.

    A recipe folder with no `icon.svg` has no problem: it gets another icon.
    """
    source = recipe_icon_source(recipe)
    _, problem = read_recipe_icon(source)
    return f"{printable(str(source))}: {problem}" if problem else ""


def place_recipe_icon(recipe: Recipe, dest_root: Path) -> bool:
    """Copy the recipe's `icon.svg`, if there is one, as a scalable icon.

    It is the recipe's own artwork, used when the media has no icon of its own.
    Recipes are shared, so a file that is not a small, plain SVG is refused
    rather than packaged.
    """
    source = recipe_icon_source(recipe)
    data, problem = read_recipe_icon(source)
    if data is None:
        if not problem:
            return False
        # A warning, so the person building sees why without --verbose.
        logger.warning(
            "not using %s: %s; the package gets the stock games icon",
            printable(str(source)),
            problem,
        )
        return False
    out = _scalable_icon(dest_root, recipe)
    out.parent.mkdir(parents=True, exist_ok=True)
    _ = out.write_bytes(data)
    return True


def declares_recipe_icon_mit(recipe: Recipe, root: Path) -> bool:
    """Tell whether a package from this staged tree declares its icon MIT.

    Only the icon of a recipe doskeep ships is doskeep's MIT artwork, and
    only `place_recipe_icon` writes a scalable icon: one from the media
    becomes PNGs. The icon of any other recipe is packaged under the
    package's own licence.
    """
    shipped = {directory.resolve() for directory in SHIPPED_RECIPE_DIRS}
    return (
        recipe.path.parent.parent.resolve() in shipped
        and _scalable_icon(root / "icons", recipe).is_file()
    )


def read_recipe_icon(source: Path) -> tuple[bytes | None, str]:
    """Read a recipe's SVG icon, or say why it cannot be used.

    Returns `(None, "")` when there is no file: a dangling symbolic link
    still counts as one, and is refused.
    """
    if source.is_symlink():
        return None, "it is a symbolic link"
    if not source.exists():
        return None, ""
    if not source.is_file():
        return None, "it is not a regular file"
    try:
        if source.stat().st_size > MAX_RECIPE_ICON_BYTES:
            return None, f"it is larger than {MAX_RECIPE_ICON_BYTES // MIB} MiB"
        data = source.read_bytes()
    except OSError as exc:
        return None, f"it cannot be read ({exc.strerror})"
    problem = svg_problem(data)
    return (None, problem) if problem else (data, "")


def svg_problem(data: bytes) -> str:
    """Say why these bytes are not a plain SVG image, or return ''."""
    # UTF-8 with no NUL byte first, so the byte checks below see the text as
    # written. UTF-16 of ASCII text without a byte order mark is valid UTF-8,
    # but its every other byte is NUL: the `<!DOCTYPE` check would miss it,
    # and the parser would read it as UTF-16 and expand its entities.
    if b"\0" in data:
        return "it is not UTF-8 text"
    try:
        _ = data.decode("utf-8")
    except UnicodeDecodeError:
        return "it is not UTF-8 text"
    # No document type, so no entity can expand or reach another file.
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        return "it declares a document type"
    try:
        root = ET.fromstring(data)  # noqa: S314  # no DOCTYPE, checked above
    except ET.ParseError:
        return "it is not well-formed XML"
    if root.tag != SVG_ROOT:
        return "it is not an SVG image"
    return _svg_bytes_problem(data) or _unsafe_svg(root)


def _svg_bytes_problem(data: bytes) -> str:
    """Say what the raw bytes of an SVG hide from its parsed tree, or return ''.

    The parser drops processing instructions and comments, and resolves
    namespace prefixes, so these are read from the bytes as written.
    """
    # The pattern matches the empty string, so this match is never None; the
    # fallback is only for the type checker.
    prologue = _SVG_PROLOGUE.match(data)
    after, first = prologue.span("rest") if prologue else (0, 0)
    # A processing instruction such as <?xml-stylesheet?> can pull in a file.
    if b"<?" in data[after:]:
        return "it holds a processing instruction"
    if not _SVG_START_TAG.match(data, first):
        return "its root element must be written <svg, with no namespace prefix"
    # The first start tag must begin inside the window desktops look at.
    if first >= SVG_SNIFF_BYTES:
        return (
            f"its <svg> tag starts after the first {SVG_SNIFF_BYTES} bytes, "
            + "so desktops cannot tell it is an SVG"
        )
    return ""


def _unsafe_svg(root: ET.Element) -> str:
    """Say what in an SVG could run code or reach another file, or return ''."""
    for element in root.iter():
        # `{namespace}name`, or a bare name for an element in no namespace.
        namespace = element.tag[: element.tag.find("}") + 1]
        name = element.tag.removeprefix(namespace)
        if namespace == SVG_NS:
            if name in UNSAFE_SVG_ELEMENTS:
                return f"it uses the <{name}> element"
        elif namespace not in SVG_METADATA_NAMESPACES:
            return f"its <{name}> element is not SVG"
        for attribute, value in element.attrib.items():
            local = attribute.rpartition("}")[2].lower()
            if "href" in local:
                return "it links to another file"
            if local.startswith("on"):
                return f"its {local} attribute would run code"
            if _NONLOCAL_URL.search(_css_unescape(value)):
                return "it links to another file"
    return ""


def _css_unescape(value: str) -> str:
    r"""Return a CSS value with its escapes undone, so `\75 rl(` reads `url(`."""

    def character(match: re.Match[str]) -> str:
        digits, other = match.group(1, 2)
        if digits is None:
            return other
        code = int(digits, 16)
        return chr(code) if code <= sys.maxunicode else "\ufffd"

    return _CSS_ESCAPE.sub(character, value)


# ---------------------------------------------------------------------------
# Composing the DOSBox config
# ---------------------------------------------------------------------------

MARKER_PREFIX: Final = "# --- "
PROFILE_MARKER: Final = "# --- profile: "
OWN_SETTINGS: Final = "this game's own settings"
OWN_MARKER: Final = f"# --- {OWN_SETTINGS} ---"
NO_OVERRIDES: Final = "# No game-specific DOSBox settings for this title.\n"


def compose_dosbox_conf(recipe: Recipe, profile_dir: Path) -> str:
    """Build a game's DOSBox config: its profiles in order, then its own block.

    Each part opens with a label naming where it came from, so a complaint
    about a line can name its file. A label-like line inside a part is
    commented out one level deeper, so it cannot pose as a label.

    Raises:
        BuildError: a named profile is missing or unreadable.
    """
    parts: list[str] = []
    for name in recipe.dosbox_profiles:
        path = profile_dir / f"{name}.conf"
        if not path.is_file():
            if not profile_dir.is_dir():
                raise BuildError(
                    f"{recipe.path} names the DOSBox profile {name!r}, but there "
                    + f"is no profile directory at {profile_dir}; install doskeep, "
                    + "run from a checkout, or set DOSKEEP_PROFILE_DIR"
                )
            available = ", ".join(sorted(p.stem for p in profile_dir.glob("*.conf")))
            raise BuildError(
                f"{recipe.path}: no DOSBox profile named {name!r} in {profile_dir}; "
                + f"available: {available or 'none'}"
            )
        try:
            fragment = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise BuildError(f"{path}: cannot be read: {exc}") from None
        parts.append(f"{PROFILE_MARKER}{name} ---\n{_no_markers(fragment)}")
    if recipe.dosbox_conf:
        parts.append(f"{OWN_MARKER}\n{_no_markers(recipe.dosbox_conf)}\n")
    if not parts:
        return NO_OVERRIDES
    header = (
        "# Generated by doskeep. Layered over base.conf, and overridden in turn\n"
        + f"# by ~/.config/doskeep/{recipe.id}.conf\n\n"
    )
    return header + "\n".join(
        part if part.endswith("\n") else part + "\n" for part in parts
    )


def _no_markers(text: str) -> str:
    return "".join(
        "#" + line if line.strip().startswith(MARKER_PREFIX) else line
        for line in text.splitlines(keepends=True)
    )


# ---------------------------------------------------------------------------
# Staging
# ---------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class BuildHost:
    """What a build needs to know about the machine: who builds, and profiles."""

    packager: str
    profile_dir: Path


def stage(recipe: Recipe, source: Path, workdir: Path, *, host: BuildHost) -> Path:
    """Lay out what a package of this game holds, whatever its format.

    Media supplied by the person building is never checked against a
    checksum: their own copy of a disc may differ from any published one.

    Returns:
        The root of the staged tree.

    Raises:
        BuildError: the media does not hold what the recipe describes.
    """
    extracted = extract(source, workdir / "extract")
    try:
        return _stage(recipe, extracted, workdir, host)
    except OSError as exc:  # shutil.Error is an OSError too
        raise BuildError(
            f"cannot stage {recipe.id} in {workdir}: {describe_os_error(exc)}"
        ) from None


def describe_os_error(exc: OSError) -> str:
    """Say what went wrong in one line, for shutil.Error's list of failures too."""
    # copytree raises shutil.Error with its list of (source, destination,
    # why) failures; other shutil errors, such as SameFileError, carry text.
    # reason: an exception's args are typed Any; object makes each use checked.
    args = cast("tuple[object, ...]", exc.args)
    found = args[0] if isinstance(exc, shutil.Error) and args else None
    if not isinstance(found, list) or not found:
        return str(exc)
    # reason: isinstance proved a list; copytree fills it with these triples.
    failures = cast("list[tuple[object, object, object]]", found)
    first = failures[0]
    more = f" (and {len(failures) - 1} more)" if len(failures) > 1 else ""
    return f"{first[0]}: {first[2]}{more}"


def _stage(recipe: Recipe, extracted: Path, workdir: Path, host: BuildHost) -> Path:
    root = workdir / f"{recipe.package_name}-{recipe.version}"
    payload = root / "payload"
    payload.mkdir(parents=True)
    image_name = _place_media(recipe, extracted, payload)

    # The media's own icon, else the recipe's SVG, else the stock one.
    icons = root / "icons"
    own_icon = _media_icon(recipe, extracted, icons) or place_recipe_icon(recipe, icons)
    if not own_icon:
        logger.info("%s gets the stock games icon", recipe.id)
    icon = recipe.command if own_icon else STOCK_ICON
    files = {
        "game.ini": render_game_ini(recipe, image_name),
        "dosbox.conf": compose_dosbox_conf(recipe, host.profile_dir),
        f"{recipe.command}.6": render_manpage(recipe),
        f"{recipe.command}.desktop": render_desktop(recipe, icon),
        f"{recipe.appstream_id}.metainfo.xml": render_metainfo(recipe),
    }
    for name, text in files.items():
        _ = (root / name).write_text(text, encoding="utf-8")
    for path in root.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)
    return root


def _media_icon(recipe: Recipe, extracted: Path, icons: Path) -> bool:
    """Render the icon `recipe.icon` names in the media, telling whether it did."""
    if not recipe.icon:
        return False
    matches = files_matching(extracted, recipe.icon)
    if not matches:
        logger.info("no file matching icon %r in the media", recipe.icon)
        return False
    return bool(render_icons(matches[0], icons, recipe.command))


def _place_media(recipe: Recipe, extracted: Path, payload: Path) -> str | None:
    if recipe.media.type == "tree":
        _ = shutil.copytree(locate_tree_root(extracted, recipe), payload / "data")
        return None
    image = locate_disc_image(extracted, recipe.media.image)
    if printable(image.name) != image.name:
        raise BuildError(
            f"{recipe.id}: the disc image is named {printable(image.name)!r}, "
            + "which cannot be recorded in the package; rename it and build again"
        )
    media = payload / "media"
    media.mkdir()
    _copy_disc(image, media)
    return image.name
