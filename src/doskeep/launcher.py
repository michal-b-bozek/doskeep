# SPDX-License-Identifier: MIT
"""The `doskeep-run` command: start an installed game under DOSBox.

A thin adapter: it parses the command line, reads the settings, sets up
logging, calls `doskeep.game`, prints, and turns errors into exit statuses:
0 for success, 1 for a failure, 2 for a usage error.

Ctrl+C exits 130 with `doskeep-run: interrupted`. Any other error nothing
handled is one line, `doskeep-run: unexpected error: <type>: <message>`,
exit 1, with the traceback under `--verbose`.
"""

from collections.abc import Sequence
import sys
from typing import Annotated, Final, NoReturn

import typer

from doskeep import command, config, game, log
from doskeep.config import ConfigError, Settings
from doskeep.game import GameError

PROGRAM: Final = "doskeep-run"
# How to rerun `doskeep-run` for the traceback: its flags follow the id.
RERUN: Final = "with --verbose"

app = command.plain_app()


def fail(message: object) -> NoReturn:
    """Report a failure as `doskeep-run: message` and exit 1."""
    command.fail(message, program=PROGRAM)


@app.command()
def run(  # noqa: PLR0913  # one keyword per command-line switch
    game_id: Annotated[
        str, typer.Argument(metavar="ID", help="The game's id, such as dune.")
    ],
    *,
    setup: Annotated[
        bool, typer.Option("--setup", help="Run the game's own setup program.")
    ] = False,
    install: Annotated[
        bool,
        typer.Option(
            "--install",
            help="Run the game's own installer again, keeping its C: drive folder.",
        ),
    ] = False,
    reinstall: Annotated[
        bool,
        typer.Option(
            "--reinstall",
            help="Erase the game's C: drive folder, saves included, and start again.",
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Print what would run and the DOSBox command line, "
            + "and change nothing.",
        ),
    ] = False,
    where: Annotated[
        bool,
        typer.Option(
            "--where", help="Print the path of the game's C: drive folder and exit."
        ),
    ] = False,
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Show informational messages.")
    ] = False,
) -> None:
    """Start an installed DOS game under DOSBox.

    The first launch sets up the game's C: drive folder: it copies a game
    with no installer there, or runs the game's installer.
    """
    try:
        _ = game.check_id(game_id)
    except GameError as exc:
        fail(exc)
    if where:
        # The path needs the id and the data directory only, so no other
        # setting is read, and nothing is seeded or started.
        try:
            print(config.drive_c(game_id))
        except ConfigError as exc:
            fail(exc)
        raise typer.Exit(0)
    try:
        settings = config.load()
    except ConfigError as exc:
        fail(exc)
    log.configure(PROGRAM, log.level_for(settings.log_level, verbose=verbose))
    try:
        status = launch(
            settings,
            game_id,
            setup=setup,
            install=install,
            reinstall=reinstall,
            dry_run=dry_run,
        )
    except GameError as exc:
        fail(exc)
    raise typer.Exit(status)


def launch(
    settings: Settings,
    game_id: str,
    *,
    setup: bool,
    install: bool,
    reinstall: bool,
    dry_run: bool,
) -> int:
    """Plan the launch, then print it for a dry run or run it.

    Returns:
        The exit status.

    Raises:
        GameError: the game cannot be started.
    """
    installed = game.load_game(settings.games_dir, game_id)
    host = game.Host(
        dosbox=settings.dosbox,
        base_conf=settings.base_conf,
        user_conf=settings.user_conf(installed.id),
    )
    plan = game.prepare(
        installed,
        settings.drive_c(game_id),
        host=host,
        setup=setup,
        install=install,
        reinstall=reinstall,
        dry_run=dry_run,
    )
    if dry_run:
        print(f"phase: {plan.phase}")
        print(f"drive C: {plan.drive_c}")
        for key, value in sorted(plan.environment.items()):
            print(f"env: {key}={value}")
        for part in plan.argv:
            print(part)
        return 0
    if plan.phase == "install":
        print(
            f"Running the DOS installer of {installed.longname}. Install to C:\\ "
            + f"when it asks: that is your own copy, at {plan.drive_c}. Keep the "
            + "folder the installer suggests: the package looks for the game there.",
            file=sys.stderr,
        )
    return game.run(plan, settings.environment)


def main(argv: Sequence[str] | None = None) -> int:
    """Run `doskeep-run` and return its exit status."""
    return command.invoke(typer.main.get_command(app), argv, PROGRAM, rerun=RERUN)
