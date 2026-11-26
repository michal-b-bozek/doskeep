# SPDX-License-Identifier: MIT
"""Build a noarch RPM from a staged game tree.

The spec escapes `%` in every value taken from the recipe or the builder's
identity, so RPM never expands it as a macro.
"""

from __future__ import annotations

from datetime import date, datetime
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

SPEC: Final = Template(
    """%global debug_package %{nil}
%global gameid $id
# Game data is mostly compressed art and sound already; a lighter zstd level
# keeps a large payload from costing minutes and gigabytes of memory.
%define _binary_payload w10.zstdio

Name:           $package
Version:        $version
Release:        1%{?dist}
Summary:        $summary
License:        $license
URL:            $homepage
Packager:       $packager
BuildArch:      noarch
Source0:        %{name}-%{version}.tar.gz

Requires:       doskeep-runtime >= $runtime_version
BuildRequires:  desktop-file-utils
BuildRequires:  groff-base
BuildRequires:  libappstream-glib

%description
$description

This package was assembled locally by doskeep from media supplied by the
person who built it. It is not redistributable.

%prep
%autosetup

%build

%install
install -d %{buildroot}%{_datadir}/doskeep/games/%{gameid}
cp -a payload/. %{buildroot}%{_datadir}/doskeep/games/%{gameid}/
install -pm 0644 game.ini dosbox.conf %{buildroot}%{_datadir}/doskeep/games/%{gameid}/
install -d %{buildroot}%{_bindir}
cat > %{buildroot}%{_bindir}/doskeep-%{gameid} <<'WRAPPER'
${wrapper}WRAPPER
chmod 0755 %{buildroot}%{_bindir}/doskeep-%{gameid}
desktop-file-install --dir=%{buildroot}%{_datadir}/applications \\
    doskeep-%{gameid}.desktop
if [ -d icons ]; then
    install -d %{buildroot}%{_datadir}/icons/hicolor
    cp -a icons/. %{buildroot}%{_datadir}/icons/hicolor/
fi
install -Dpm 0644 $appstream_id.metainfo.xml \\
    %{buildroot}%{_metainfodir}/$appstream_id.metainfo.xml
install -Dpm 0644 doskeep-%{gameid}.6 %{buildroot}%{_mandir}/man6/doskeep-%{gameid}.6

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/doskeep-%{gameid}.desktop
appstream-util validate-relax --nonet \\
    %{buildroot}%{_metainfodir}/$appstream_id.metainfo.xml
LC_ALL=C groff -mandoc -ww -z doskeep-%{gameid}.6

%files
%{_bindir}/doskeep-%{gameid}
%{_mandir}/man6/doskeep-%{gameid}.6*
%{_datadir}/doskeep/games/%{gameid}/
%{_datadir}/applications/doskeep-%{gameid}.desktop
%{_metainfodir}/$appstream_id.metainfo.xml
$icon_files$icon_licence
%changelog
* $date $packager - $version-1
- Built locally by doskeep from media the packager supplied
"""
)


# The licence file of a shipped recipe's icon, in the source tree and, as
# %license, in the package's licence directory.
RECIPE_ICON_LICENCE_FILE: Final = "LICENSE.icon"
# What that file holds: where the icon is from, then doskeep's licence as
# LICENSE words it.
RECIPE_ICON_LICENCE_TEXT: Final = (
    f"{RECIPE_ICON_ABOUT}\nMIT License\n\nCopyright (c) {RECIPE_ICON_HOLDER}\n\n"
    + MIT_PERMISSION
)

# Day and month names for the RPM changelog, which wants English whatever
# the builder's locale.
DAYS: Final = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS: Final = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def rpm_escape(text: str) -> str:
    """Escape `%` so RPM takes it literally rather than as a macro."""
    return text.replace("%", "%%")


def changelog_date(today: date | None = None) -> str:
    """Return a date in the fixed English form an RPM %changelog wants."""
    day = today or datetime.now().astimezone().date()
    return f"{DAYS[day.weekday()]} {MONTHS[day.month - 1]} {day.day:02d} {day.year}"


def require_tools() -> None:
    """Fail, naming the package to install, when a build tool is missing.

    Raises:
        BuildError: rpmbuild or tar is not on PATH.
    """
    for tool, package in (("rpmbuild", "rpm-build"), ("tar", "tar")):
        if shutil.which(tool) is None:
            raise BuildError(f"{tool} is not installed; install the {package} package")


def check_recipe(recipe: Recipe) -> None:
    """Accept any recipe: every version a recipe can hold suits an RPM."""


def install_command(package: Path) -> str:
    """Return the command that installs a built RPM, quoted for a shell."""
    return f"sudo dnf install {shlex.quote(str(package))}"


def package_license(recipe: Recipe, *, recipe_icon: bool) -> str:
    """Return the package's licence: the game's, and MIT for a shipped recipe's icon.

    A compound licence is put in parentheses, since SPDX's AND binds more
    tightly than OR.
    """
    if not recipe_icon:
        return recipe.license
    game = recipe.license
    if any(char.isspace() for char in game):
        game = f"({game})"
    return f"{game} AND MIT"


def render_spec(
    recipe: Recipe,
    packager: str,
    *,
    icons: bool,
    recipe_icon: bool,
    today: date | None = None,
) -> str:
    """Render the spec file for a game package.

    `recipe_icon` says the icon is the SVG of a recipe doskeep ships,
    doskeep's MIT artwork, which the licence then names too, and whose
    licence text the package then carries.
    """
    return SPEC.substitute(
        id=recipe.id,
        wrapper=render_wrapper(recipe),
        package=recipe.package_name,
        version=recipe.version,
        summary=rpm_escape(" ".join(recipe.summary.split())),
        license=rpm_escape(package_license(recipe, recipe_icon=recipe_icon)),
        homepage=rpm_escape(recipe.homepage),
        packager=rpm_escape(packager),
        description=rpm_escape(recipe.description or recipe.summary),
        appstream_id=recipe.appstream_id,
        icon_files=(
            "%{_datadir}/icons/hicolor/*/apps/doskeep-%{gameid}.*\n" if icons else ""
        ),
        icon_licence=f"%license {RECIPE_ICON_LICENCE_FILE}\n" if recipe_icon else "",
        date=changelog_date(today),
        runtime_version=doskeep_version(),
    )


def build_package(
    recipe: Recipe, stage_dir: Path, workdir: Path, outdir: Path, *, packager: str
) -> Path:
    """Run rpmbuild over a staged tree.

    Returns:
        The RPM, copied into `outdir`.

    Raises:
        BuildError: archiving or rpmbuild failed.
    """
    recipe_icon = declares_recipe_icon_mit(recipe, stage_dir)
    if recipe_icon:
        _ = (stage_dir / RECIPE_ICON_LICENCE_FILE).write_text(
            RECIPE_ICON_LICENCE_TEXT, encoding="utf-8"
        )
    topdir = workdir / "rpmbuild"
    for sub in ("SOURCES", "SPECS", "BUILD", "BUILDROOT", "RPMS", "SRPMS"):
        (topdir / sub).mkdir(parents=True, exist_ok=True)
    tarball = topdir / "SOURCES" / f"{recipe.package_name}-{recipe.version}.tar.gz"
    run_tool(
        ["tar", "czf", str(tarball), "-C", str(stage_dir.parent), stage_dir.name],
        "archiving the staged tree",
    )
    spec = topdir / "SPECS" / f"{recipe.package_name}.spec"
    _ = spec.write_text(
        render_spec(
            recipe,
            packager,
            icons=(stage_dir / "icons").is_dir(),
            recipe_icon=recipe_icon,
        ),
        encoding="utf-8",
    )
    run_tool(
        ["rpmbuild", "-bb", "--define", f"_topdir {topdir}", str(spec)],
        "rpmbuild",
    )
    built = sorted((topdir / "RPMS").rglob("*.rpm"))
    if not built:
        raise BuildError("rpmbuild reported success but wrote no package")
    final = outdir / built[0].name
    _ = shutil.copy2(built[0], final)
    return final
