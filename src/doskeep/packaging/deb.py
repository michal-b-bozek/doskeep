# SPDX-License-Identifier: MIT
"""Build a Debian package from a staged game tree.

The layout matches the RPM's, except that the game command goes in
`/usr/games`, as Debian Policy 11.11 asks, and the desktop entry names it by
its full path. No maintainer scripts are written: the desktop and icon
caches are refreshed by triggers the distribution already ships.
"""

from __future__ import annotations

from datetime import datetime
from email.utils import format_datetime
import gzip
import re
import shlex
import shutil
from string import Template
from typing import TYPE_CHECKING, Final

from doskeep.builder import (
    MIT_PERMISSION,
    RECIPE_ICON_ABOUT,
    RECIPE_ICON_HOLDER,
    BuildError,
    declares_recipe_icon_mit,
    doskeep_version,
    render_wrapper,
    run_tool,
)

if TYPE_CHECKING:
    from pathlib import Path

    from doskeep.recipe import Recipe

# Debian Policy 5.6.12: an upstream version starts with a digit.
VERSION_RE: Final = re.compile(r"[0-9][A-Za-z0-9.+~]*")
GAMES_DIR: Final = "/usr/games"
PROVENANCE: Final = (
    "This package was assembled locally by doskeep from media supplied by\n"
    + "the person who built it. It is not redistributable."
)

CONTROL: Final = Template(
    """Package: $package
Version: $version
Section: games
Priority: optional
Architecture: all
Depends: doskeep-runtime (>= $runtime_version)
Installed-Size: $installed_size
Maintainer: $maintainer
Homepage: $homepage
Description: $description
"""
)

COPYRIGHT: Final = Template(
    """Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: $name

Files: *
Copyright: $notice
License: $license
 Assembled locally by doskeep from media supplied by the person who built
 this package. The game data is theirs; this package is not redistributable.
"""
)


def _continuation(text: str) -> str:
    """Indent text as a copyright field's continuation lines, a blank line as ` .`."""
    return "".join(
        f" {line}\n" if line else " .\n" for line in text.rstrip("\n").split("\n")
    )


# A shipped recipe's own icon is doskeep's artwork, not the game's: MIT, with the
# licence text in full, as the copyright format asks for a licence that
# Debian's common-licenses does not hold.
_ABOUT_FIRST, _, _ABOUT_REST = RECIPE_ICON_ABOUT.partition("\n")
RECIPE_ICON_COPYRIGHT: Final = Template(
    "\nFiles: usr/share/icons/hicolor/scalable/apps/$command.svg\n"
    + f"Copyright: {RECIPE_ICON_HOLDER}\n"
    + "License: MIT\n"
    + f"Comment: {_ABOUT_FIRST}\n"
    + _continuation(_ABOUT_REST)
    + "\nLicense: MIT\n"
    + _continuation(MIT_PERMISSION)
)

CHANGELOG: Final = Template(
    """$package ($version) unstable; urgency=medium

  * Assembled locally by doskeep from media the packager supplied.

 -- $packager  $date
"""
)


def check_recipe(recipe: Recipe) -> None:
    """Check the recipe's version against what dpkg accepts, before any work.

    Raises:
        BuildError: the version does not start with a digit, or holds
            something other than letters, digits and `. + ~`.
    """
    if not VERSION_RE.fullmatch(recipe.version):
        raise BuildError(
            f"{recipe.path}: version: {recipe.version!r} cannot be used in a deb, "
            + "where a version starts with a digit and holds only letters, "
            + "digits and . + ~; set it to something like '1.0'"
        )


def format_description(synopsis: str, body: str) -> str:
    """Render a control `Description:`: a one-line synopsis, then the body.

    Each body line is indented by one space and a blank line becomes ` .`,
    so nothing in the prose can end the field or start another.
    """
    lines = [" ".join(synopsis.split()) or "(no summary)"]
    for line in body.splitlines():
        text = line.rstrip()
        lines.append(f" {text}" if text.strip() else " .")
    return "\n".join(lines)


def installed_size_kib(root: Path) -> int:
    """Estimate `Installed-Size` in KiB, each file rounded up to a whole KiB."""
    return sum(
        -(-path.stat().st_size // 1024)
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
    )


def render_control(recipe: Recipe, installed_size: int, packager: str) -> str:
    """Render `DEBIAN/control` for a game package."""
    body = f"{recipe.description or recipe.summary}\n\n{PROVENANCE}"
    return CONTROL.substitute(
        package=recipe.package_name,
        version=recipe.version,
        installed_size=installed_size,
        maintainer=packager,
        homepage=recipe.homepage,
        description=format_description(recipe.summary, body),
        runtime_version=doskeep_version(),
    )


def copyright_notice(recipe: Recipe) -> str:
    """Return a copyright line naming whoever holds the rights, as far as known."""
    year = f"{recipe.year} " if recipe.year else ""
    who = (
        recipe.developer
        or recipe.publisher
        or f"the rights holders of {recipe.display_name}"
    )
    return year + who


def render_copyright(recipe: Recipe, *, recipe_icon: bool) -> str:
    """Render `copyright`, with a stanza for a shipped recipe's icon when it is used."""
    text = COPYRIGHT.substitute(
        name=recipe.display_name,
        notice=copyright_notice(recipe),
        license=recipe.license,
    )
    if recipe_icon:
        text += RECIPE_ICON_COPYRIGHT.substitute(command=recipe.command)
    return text


def changelog_date(now: datetime | None = None) -> str:
    """Return an RFC 2822 date, in English whatever the builder's locale."""
    return format_datetime(now or datetime.now().astimezone())


def _gzip(path: Path, data: bytes) -> None:
    # mtime=0, so two builds of the same input give the same bytes.
    with gzip.GzipFile(filename=str(path), mode="wb", compresslevel=9, mtime=0) as out:
        _ = out.write(data)
    path.chmod(0o644)


def lay_out(recipe: Recipe, stage_dir: Path, root: Path, packager: str) -> None:
    """Copy a staged tree into the layout the package installs."""
    games = root / "usr/share/doskeep/games" / recipe.id
    _ = shutil.copytree(stage_dir / "payload", games)
    for name in ("game.ini", "dosbox.conf"):
        _ = shutil.copy2(stage_dir / name, games / name)

    bindir = root / GAMES_DIR.lstrip("/")
    bindir.mkdir(parents=True)
    wrapper = bindir / recipe.command
    _ = wrapper.write_text(render_wrapper(recipe), encoding="utf-8")
    wrapper.chmod(0o755)

    # A menu launch is not a login shell, so /usr/games may not be on its
    # PATH: the entry names the command by its full path.
    entry = (stage_dir / f"{recipe.command}.desktop").read_text(encoding="utf-8")
    for key in ("Exec", "TryExec"):
        entry = entry.replace(
            f"{key}={recipe.command}\n", f"{key}={GAMES_DIR}/{recipe.command}\n"
        )
    applications = root / "usr/share/applications"
    applications.mkdir(parents=True)
    _ = (applications / f"{recipe.command}.desktop").write_text(entry, "utf-8")

    docs = root / "usr/share/doc" / recipe.package_name
    docs.mkdir(parents=True)
    _ = (docs / "copyright").write_text(
        render_copyright(
            recipe, recipe_icon=declares_recipe_icon_mit(recipe, stage_dir)
        ),
        encoding="utf-8",
    )
    changelog = CHANGELOG.substitute(
        package=recipe.package_name,
        version=recipe.version,
        packager=packager,
        date=changelog_date(),
    )
    _gzip(docs / "changelog.gz", changelog.encode("utf-8"))

    man = root / "usr/share/man/man6"
    man.mkdir(parents=True)
    page = (stage_dir / f"{recipe.command}.6").read_bytes()
    _gzip(man / f"{recipe.command}.6.gz", page)

    metainfo = root / "usr/share/metainfo"
    metainfo.mkdir(parents=True)
    name = f"{recipe.appstream_id}.metainfo.xml"
    _ = shutil.copy2(stage_dir / name, metainfo / name)

    if (stage_dir / "icons").is_dir():
        _ = shutil.copytree(stage_dir / "icons", root / "usr/share/icons/hicolor")


def require_tools() -> None:
    """Fail, naming what to install, when dpkg-deb is missing.

    Raises:
        BuildError: dpkg-deb is not on PATH.
    """
    if shutil.which("dpkg-deb") is None:
        raise BuildError(
            "dpkg-deb is not installed; it is part of Debian and Ubuntu, "
            + "and Fedora packages it as dpkg"
        )


def install_command(package: Path) -> str:
    """Return the command that installs a built deb.

    apt reads an argument as a file only when it looks like a path, so a
    relative one gets a leading `./`. The path is quoted for a shell.
    """
    shown = str(package) if package.is_absolute() else f"./{package}"
    return f"sudo apt install {shlex.quote(shown)}"


def build_package(
    recipe: Recipe, stage_dir: Path, workdir: Path, outdir: Path, *, packager: str
) -> Path:
    """Run dpkg-deb over a staged tree.

    Returns:
        The deb, written into `outdir`.

    Raises:
        BuildError: dpkg-deb failed.
    """
    root = workdir / "deb"
    lay_out(recipe, stage_dir, root, packager)
    control = root / "DEBIAN/control"
    control.parent.mkdir()
    _ = control.write_text(
        render_control(recipe, installed_size_kib(root), packager),
        encoding="utf-8",
    )
    control.chmod(0o644)
    final = outdir / f"{recipe.package_name}_{recipe.version}_all.deb"
    run_tool(
        ["dpkg-deb", "--build", "--root-owner-group", str(root), str(final)],
        "dpkg-deb",
    )
    if not final.is_file():
        raise BuildError("dpkg-deb reported success but wrote no package")
    return final
