# SPDX-License-Identifier: MIT
"""Wrap a staged game tree in the package format a distribution installs.

`doskeep.builder` decides what a game package holds; the modules here only
wrap it, `rpm` for Fedora and `deb` for Debian and Ubuntu, so both formats
install the same files in the same places.
"""

from __future__ import annotations

import logging
from pathlib import Path
import tempfile
from typing import TYPE_CHECKING, Final, Literal, Protocol

from doskeep import builder
from doskeep.builder import BuildError, BuildHost
from doskeep.packaging import deb, rpm

if TYPE_CHECKING:
    from collections.abc import Mapping

    from doskeep.recipe import Recipe

type PackageFormat = Literal["rpm", "deb"]
# Distributions whose own format is deb, by their os-release ID or ID_LIKE.
DEB_DISTRIBUTIONS: Final = frozenset({"debian", "ubuntu"})
OS_RELEASE: Final = Path("/etc/os-release")

logger = logging.getLogger(__name__)


class Backend(Protocol):
    """What each package format's module offers: `rpm` and `deb` both."""

    def require_tools(self) -> None:
        """Fail before any work when the format's build tool is missing."""
        ...

    def check_recipe(self, recipe: Recipe) -> None:
        """Fail before any work when the format cannot hold this recipe."""
        ...

    def install_command(self, package: Path) -> str:
        """Return the command that installs a built package."""
        ...

    def build_package(
        self,
        recipe: Recipe,
        stage_dir: Path,
        workdir: Path,
        outdir: Path,
        *,
        packager: str,
    ) -> Path:
        """Wrap a staged tree in a package written into `outdir`."""
        ...


BACKENDS: Final[Mapping[PackageFormat, Backend]] = {"rpm": rpm, "deb": deb}
PACKAGE_FORMATS: Final = tuple(BACKENDS)


def _os_release_ids(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    fields: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            fields[key.strip()] = value.strip().strip("\"'")
    return [fields.get("ID", ""), *fields.get("ID_LIKE", "").split()]


def detect_format(os_release: Path = OS_RELEASE) -> PackageFormat:
    """Return the package format this machine installs, rpm when unsure."""
    if any(name in DEB_DISTRIBUTIONS for name in _os_release_ids(os_release)):
        return "deb"
    return "rpm"


def build(
    recipe: Recipe,
    source: Path,
    outdir: Path,
    fmt: PackageFormat,
    *,
    host: BuildHost,
    keep: bool = False,
) -> Path:
    """Build one game package from a recipe and media.

    Returns:
        The package written into `outdir`.

    Raises:
        BuildError: a tool is missing, the format cannot hold the recipe, or
            the media or the build failed.
    """
    backend = BACKENDS[fmt]
    backend.require_tools()
    backend.check_recipe(recipe)
    workdir: Path | None = None
    try:
        outdir.mkdir(parents=True, exist_ok=True)
        workdir = Path(tempfile.mkdtemp(prefix=f"doskeep-{recipe.id}-"))
        root = builder.stage(recipe, source, workdir, host=host)
        return backend.build_package(
            recipe, root, workdir, outdir, packager=host.packager
        )
    # Making the directories, writing the tree or the package, or starting a tool.
    except OSError as exc:
        raise BuildError(
            f"cannot build {recipe.package_name} into {outdir}: "
            + builder.describe_os_error(exc)
        ) from None
    finally:
        if workdir is not None:
            if keep:
                logger.warning("build folder kept at %s", workdir)
            else:
                builder.remove_temporary(workdir, "build folder")
