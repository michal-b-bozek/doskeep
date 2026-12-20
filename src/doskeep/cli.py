# SPDX-License-Identifier: MIT
"""The `doskeep` command: build, inspect, validate and list recipes.

A thin adapter: it parses the command line, reads the settings, sets up
logging, calls the library, prints results on standard output, and turns
errors into exit statuses: 0 for success, 1 for a failure, 2 for a usage
error. Log messages and diagnostics go to standard error.

Ctrl+C exits 130 with `doskeep: interrupted`. Any other error nothing
handled is one line, `doskeep: unexpected error: <type>: <message>`,
exit 1, with the traceback under `--verbose`; without it, the line ends
`(rerun as doskeep --verbose <command> to see the traceback)`.
"""

from collections.abc import Sequence
from enum import StrEnum
import logging
from pathlib import Path
import tempfile
from typing import Annotated, Final, NoReturn, cast

import typer

from doskeep import builder, command, config, lint, log, packaging, recipe
from doskeep.builder import BuildError
from doskeep.config import ConfigError, Settings
from doskeep.recipe import Recipe, RecipeError

PROGRAM: Final = "doskeep"
MIB: Final = 1_048_576
# How many top-level entries `inspect` names before it gives a count.
TOP_LEVEL_SHOWN: Final = 20
INDENT: Final = "       "
# How to rerun for the traceback: `--verbose` belongs before the command.
RERUN: Final = f"as {PROGRAM} --verbose <command>"
logger = logging.getLogger("doskeep.cli")

app = command.plain_app()


class PackageFormatOption(StrEnum):
    """The `--format` values accepted by `doskeep build`.

    Using `StrEnum` rather than `typer.Option(click_type=...)` keeps
    `--format` working on both Typer 0.15 (Debian 13) and Typer 0.29
    (Fedora 45), which removed `click_type`.
    """

    RPM = "rpm"
    DEB = "deb"


def fail(message: object) -> NoReturn:
    """Report a failure as `doskeep: message` and exit 1."""
    command.fail(message, program=PROGRAM)


def settings_of(ctx: typer.Context) -> Settings:
    """Return the settings the top-level callback stored."""
    # reason: Click types the context's obj as Any; it is checked below.
    found = cast("object", ctx.find_root().obj)
    if not isinstance(found, Settings):
        msg = "the doskeep callback did not run"
        raise TypeError(msg)
    return found


@app.callback()
def main_callback(
    ctx: typer.Context,
    *,
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Show informational messages.")
    ] = False,
) -> None:
    """Build installable Linux packages of DOS games from media you own.

    doskeep never uses the network: it packages only media you supply.
    """
    try:
        settings = config.load()
    except ConfigError as exc:
        fail(exc)
    log.configure(PROGRAM, log.level_for(settings.log_level, verbose=verbose))
    ctx.obj = settings


def find_recipe(name: str, settings: Settings) -> Recipe:
    """Find a recipe by name or path in the recipe directories and load it.

    Raises:
        RecipeError: there is no such recipe, or it does not load.
    """
    return recipe.load(recipe.find(name, settings.recipe_dirs))


def load_recipe(name: str, settings: Settings) -> Recipe:
    """Find and load one recipe, or fail with the reason."""
    try:
        return find_recipe(name, settings)
    except RecipeError as exc:
        fail(exc)


@app.command()
def build(
    ctx: typer.Context,
    recipe_name: Annotated[
        str, typer.Argument(metavar="RECIPE", help="A recipe's id or path.")
    ],
    *,
    source: Annotated[
        Path,
        typer.Option(
            "--source",
            "-s",
            metavar="MEDIA",
            help="Your media: a directory, a disc image or an archive.",
        ),
    ],
    fmt: Annotated[
        PackageFormatOption | None,
        typer.Option(
            "--format",
            help="The package format; the default is this machine's.",
        ),
    ] = None,
    outdir: Annotated[
        Path,
        typer.Option("--outdir", "-o", help="Where to write the package."),
    ] = Path("out"),
    keep: Annotated[
        bool, typer.Option("--keep", help="Keep the build folder, for debugging.")
    ] = False,
) -> None:
    """Build a package of a game from a recipe and your own media."""
    settings = settings_of(ctx)
    game = load_recipe(recipe_name, settings)
    if game.maturity == "untested":
        logger.warning(
            "%s is marked untested; once it builds, set maturity: builds in %s",
            game.id,
            game.path,
        )
    if not source.exists():
        hint = f" (expected: {game.source_hint})" if game.source_hint else ""
        fail(f"no such media: {source}{hint}")
    chosen: packaging.PackageFormat = (
        fmt.value if fmt is not None else packaging.detect_format()
    )
    host = builder.BuildHost(
        packager=config.packager(settings), profile_dir=settings.profile_dir
    )
    try:
        package = packaging.build(game, source, outdir, chosen, host=host, keep=keep)
    except BuildError as exc:
        fail(exc)
    size = package.stat().st_size / MIB
    print(f"Built {package} ({size:.1f} MiB)")
    print(f"Install with: {packaging.BACKENDS[chosen].install_command(package)}")
    print(f"Then play: {game.command}")


@app.command(name="inspect")
def inspect_media(
    source: Annotated[
        Path,
        typer.Argument(
            metavar="MEDIA", help="A directory, a disc image or an archive."
        ),
    ],
    *,
    limit: Annotated[
        int, typer.Option("--limit", min=0, help="How many programs to list.")
    ] = 25,
    draft: Annotated[
        bool,
        typer.Option("--draft", help="Print a recipe skeleton instead of a report."),
    ] = False,
) -> None:
    """Report what media holds, to write a recipe against."""
    try:
        workdir = Path(tempfile.mkdtemp(prefix="doskeep-inspect-"))
    except OSError as exc:
        fail(f"cannot make a directory to unpack {source} in: {exc}")
    try:
        found = builder.survey(builder.extract(source, workdir / "media"), source)
    except BuildError as exc:
        fail(exc)
    finally:
        builder.remove_temporary(workdir, "inspect folder")
    text = (
        builder.draft_recipe(found, source.name)
        if draft
        else report(found, source.name, limit)
    )
    print(text, end="")


def report(found: builder.MediaSurvey, name: str, limit: int) -> str:
    """Return an inspect report; every name from the media is shown escaped."""
    shown = builder.printable
    files = "1 file" if found.file_count == 1 else f"{found.file_count} files"
    lines = [f"{shown(name)}: {files}, {found.total_bytes / MIB:.1f} MiB"]
    if found.discs:
        lines += ["", "Disc images:"]
        for disc in found.discs:
            size = found.sizes[disc] / MIB
            lines.append(
                f"  {shown(str(disc.relative_to(found.root)))}  ({size:.1f} MiB)"
            )
    if found.runnable:
        # Only a disc game has an installer, so install.exec needs a disc image.
        fields = "run.exec and install.exec" if found.discs else "run.exec"
        lines += ["", f"Programs (candidates for {fields}):"]
        lines += [
            f"  {shown(str(program.relative_to(found.root)))}"
            for program in found.runnable[:limit]
        ]
        if len(found.runnable) > limit:
            more = len(found.runnable) - limit
            lines.append(f"  ... and {more} more (--limit shows more)")
    top = found.top_level[:TOP_LEVEL_SHOWN]
    elided = len(found.top_level) - len(top)
    more = f", ... and {elided} more" if elided > 0 else ""
    lines += ["", f"Top-level entries: {', '.join(shown(t) for t in top)}{more}"]
    if found.unusable_images:
        lines += ["", f"{found.image_note()}."]
    elif found.looks_empty:
        lines += [
            "",
            "Nothing here looks runnable. If the media holds a disc image "
            + "with an unusual suffix, or an archive inside an archive, unpack "
            + "it yourself and point doskeep at the directory.",
        ]
    return "\n".join(lines) + "\n"


@app.command()
def validate(
    ctx: typer.Context,
    names: Annotated[
        list[str],
        typer.Argument(metavar="RECIPE...", help="Recipe ids or paths."),
    ],
) -> None:
    """Check recipes and the base config against the installed DOSBox."""
    settings = settings_of(ctx)
    probe = lint.DosboxProbe(settings.dosbox, settings.probe_environment())
    failed = False
    base = settings.validated_base_conf()
    verdict = lint.check_base_conf(base, probe)
    if verdict is not None:
        failed = bool(verdict.problems)
        for problem in verdict.problems:
            print(f"FAIL {base}: {problem}")
        if not verdict.problems:
            print(f"ok   {base}{verdict.note}")
    for name in names:
        try:
            game = find_recipe(name, settings)
        except RecipeError as exc:
            print(f"FAIL {exc}")
            failed = True
            continue
        verdict = lint.check_recipe(game, settings.profile_dir, probe)
        if verdict.problems:
            print(f"FAIL {game.id}:")
            for problem in verdict.problems:
                print(f"{INDENT}{problem}")
            failed = True
        else:
            print(f"ok   {game.id:<16} {game.display_name}{verdict.note}")
    raise typer.Exit(1 if failed else 0)


@app.command(name="list")
def list_recipes(ctx: typer.Context) -> None:
    """List the recipes doskeep can see.

    Recipes are grouped by directory, in precedence order.
    """
    settings = settings_of(ctx)
    found = False
    for directory in settings.recipe_dirs:
        if not directory.is_dir():
            continue
        recipes, problems = recipe.load_all(directory)
        for problem in problems:
            logger.warning("skipping %s", problem)
        if not recipes:
            continue
        found = True
        print(f"{directory}:")
        for game in recipes:
            year = f" ({game.year})" if game.year else ""
            print(f"  {game.id:<16} {game.display_name}{year}  [{game.maturity}]")
    if not found:
        searched = ", ".join(str(d) for d in settings.recipe_dirs)
        fail(f"no recipes found; looked in: {searched}")


def main(argv: Sequence[str] | None = None) -> int:
    """Run `doskeep` and return its exit status."""
    return command.invoke(typer.main.get_command(app), argv, PROGRAM, rerun=RERUN)
