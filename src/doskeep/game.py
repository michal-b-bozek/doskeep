# SPDX-License-Identifier: MIT
"""An installed game: read its `game.ini` and work out how to start it.

The packaged copy under `/usr/share/doskeep/games/<id>/` stays read-only. On
first run a tree game is seeded into the player's writable C: drive, and
that copy is what DOSBox mounts; a disc image is mounted read-only from the
package and never copied. A game with an installer runs it first, until the
file it leaves behind, the marker, exists.
"""

from __future__ import annotations

import configparser
from dataclasses import dataclass, field
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import TYPE_CHECKING, Final, Literal, override

if TYPE_CHECKING:
    from collections.abc import Mapping

type MediaType = Literal["tree", "disc"]
type Phase = Literal["install", "setup", "play"]
# game.ini is written by one doskeep and read by another, so the reader
# decides for itself which media types it understands.
MEDIA_TYPES: Final[tuple[MediaType, ...]] = ("tree", "disc")
BATCH_SUFFIX: Final = ".bat"
# A game id names directories under the games and data directories, so only
# a plain name is accepted: never `..`, a slash or anything else that could
# point outside them. The same pattern recipes are checked against.
ID_RE: Final = re.compile(r"[a-z0-9][a-z0-9-]*")
# A seed is copied here, beside the C: drive, and renamed into place only
# when complete, so an interrupted copy is never taken for a seeded drive.
# The name carries the copying process's id, so a later launch removes only
# the copies of processes that have gone.
SEEDING_PREFIX: Final = ".seeding-"

logger = logging.getLogger(__name__)


class GameError(Exception):
    """An installed game cannot be started; the message is for the player."""


class _IniParser(configparser.ConfigParser):
    """Keeps the case of keys, and reads `%` literally."""

    def __init__(self) -> None:
        super().__init__(interpolation=None)

    @override
    def optionxform(self, optionstr: str) -> str:
        return optionstr


@dataclass(frozen=True, kw_only=True)
class Host:
    """What the machine supplies to a launch: DOSBox and two config layers."""

    dosbox: str
    base_conf: Path
    user_conf: Path


@dataclass(frozen=True, kw_only=True)
class Game:
    """One installed game, as its `game.ini` describes it."""

    id: str
    name: str
    longname: str
    directory: Path
    media_type: MediaType = "tree"
    media: Mapping[str, str] = field(default_factory=dict[str, str])
    install: Mapping[str, str] = field(default_factory=dict[str, str])
    setup: Mapping[str, str] = field(default_factory=dict[str, str])
    run: Mapping[str, str] = field(default_factory=dict[str, str])

    @property
    def ini_path(self) -> Path:
        """The file this game was read from."""
        return self.directory / "game.ini"

    @property
    def marker(self) -> str:
        """The DOS path that proves the installer has run, or ""."""
        return self.install.get("marker", "")


def resolve_ci(root: Path, dos_path: str) -> Path | None:
    r"""Resolve a DOS path such as `DUNE\DUNE.EXE` under `root`, ignoring case.

    Returns:
        The path, or None when a component is missing.
    """
    current = root
    for part in (p for p in dos_path.replace("\\", "/").split("/") if p):
        if not current.is_dir():
            return None
        want = part.lower()
        match = next(
            (
                entry
                for entry in sorted(current.iterdir())
                if entry.name.lower() == want
            ),
            None,
        )
        if match is None:
            return None
        current = match
    return current


def _section(parser: configparser.ConfigParser, name: str) -> dict[str, str]:
    if not parser.has_section(name):
        return {}
    return {key: value.strip() for key, value in parser.items(name)}


def _media_type(ini: Path, kind: str) -> MediaType:
    for known in MEDIA_TYPES:
        if kind == known:
            return known
    raise GameError(
        f"{ini}: unknown media type {kind!r} "
        + f"(this doskeep understands {', '.join(MEDIA_TYPES)})"
    )


def check_id(game_id: str) -> str:
    """Return a game id once it is known to be a plain name.

    Raises:
        GameError: the id could name a path outside doskeep's directories.
    """
    if not ID_RE.fullmatch(game_id):
        raise GameError(
            f"{game_id!r} is not a game id: lowercase letters, digits and dashes"
        )
    return game_id


def load_game(games_dir: Path, game_id: str) -> Game:
    """Read and check the `game.ini` of one installed game.

    Raises:
        GameError: the id is not a plain name, the game is not installed,
            or its `game.ini` is unusable or names another game.
    """
    directory = games_dir / check_id(game_id)
    ini = directory / "game.ini"
    if not ini.is_file():
        installed = sorted(path.parent.name for path in games_dir.glob("*/game.ini"))
        raise GameError(
            f"no game {game_id!r} is installed "
            + f"(installed: {', '.join(installed) or 'none'})"
        )
    parser = _IniParser()
    # Read, then parsed: ConfigParser.read skips a file it cannot open in
    # silence, which would report the game as broken rather than say why.
    try:
        parser.read_string(ini.read_text(encoding="utf-8"), source=str(ini))
    except (configparser.Error, UnicodeDecodeError, OSError) as exc:
        raise GameError(f"{ini}: unreadable game.ini: {exc}") from None
    info = _section(parser, "game")
    media = _section(parser, "media")
    run = _section(parser, "run")
    if not info.get("id"):
        raise GameError(f"{ini}: missing [game] id")
    if info["id"] != game_id:
        raise GameError(f"{ini}: names the game {info['id']!r}, not {game_id!r}")
    if not run.get("exec"):
        raise GameError(f"{ini}: missing [run] exec")
    install = _section(parser, "install")
    if install.get("marker") and not install.get("exec"):
        raise GameError(f"{ini}: names a marker but no [install] exec")
    media_type = _media_type(ini, media.get("type", "tree"))
    name = info.get("name") or game_id
    return Game(
        id=info["id"],
        name=name,
        longname=info.get("longname") or name,
        directory=directory,
        media_type=media_type,
        media=media,
        install=install,
        setup=_section(parser, "setup"),
        run=run,
    )


def seed(game: Game, drive_c: Path) -> bool:
    """Copy a tree game's packaged files into the writable C: drive, once.

    The files are copied into a directory beside the drive and renamed into
    place only when the copy is complete, so an interrupted seed leaves no
    drive behind and the next launch seeds again. The copies are made
    writable by their owner, so saving works whatever the package's modes
    and the umask. A disc game's C: starts empty, for its installer to fill.

    Returns:
        True when files were copied.

    Raises:
        GameError: the packaged tree is missing, or the copy failed.
    """
    try:
        return _seed(game, drive_c)
    except OSError as exc:  # shutil.Error is an OSError too
        raise GameError(f"cannot copy the game to {drive_c}: {exc}") from None


def _packaged_tree(game: Game) -> Path:
    tree = game.directory / game.media.get("tree", "data")
    if not tree.is_dir():
        raise GameError(f"the packaged game files are missing: {tree}")
    return tree


def _seed(game: Game, drive_c: Path) -> bool:
    drive_c.parent.mkdir(parents=True, exist_ok=True)
    for staging in drive_c.parent.glob(f"{SEEDING_PREFIX}*"):
        if not _alive(_seeding_pid(staging)):
            shutil.rmtree(staging)
    if game.media_type != "tree":
        drive_c.mkdir(exist_ok=True)
        return False
    if drive_c.is_dir() and any(drive_c.iterdir()):
        return False
    tree = _packaged_tree(game)
    staging = Path(
        tempfile.mkdtemp(prefix=f"{SEEDING_PREFIX}{os.getpid()}-", dir=drive_c.parent)
    )
    try:
        _ = shutil.copytree(tree, staging, dirs_exist_ok=True)
        # The owner bits builder._make_owner_writable adds; game may not
        # import builder. copytree followed any links, so the copy holds none.
        for path in (staging, *staging.rglob("*")):
            path.chmod(path.stat().st_mode | (0o700 if path.is_dir() else 0o600))
        if drive_c.is_dir():
            drive_c.rmdir()
        _ = staging.rename(drive_c)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return True


def _seeding_pid(staging: Path) -> int:
    """Return the process id in a seeding directory's name, or 0 if none."""
    pid = staging.name.removeprefix(SEEDING_PREFIX).partition("-")[0]
    return int(pid) if pid.isdigit() else 0


def _alive(pid: int) -> bool:
    """Tell whether a process with this id exists."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def erase(drive_c: Path) -> bool:
    """Delete a game's writable C: drive, saves included.

    Returns:
        True when there was a drive to delete.

    Raises:
        GameError: the drive could not be deleted.
    """
    if not drive_c.exists():
        return False
    try:
        shutil.rmtree(drive_c)
    except OSError as exc:
        raise GameError(f"cannot erase {drive_c}: {exc}") from None
    return True


def is_installed(game: Game, drive_c: Path) -> bool:
    """Tell whether the game's installer has run: its marker exists on C:."""
    return not game.marker or resolve_ci(drive_c, game.marker) is not None


def _require_program(
    game: Game, *, setup: bool, install: bool, reinstall: bool
) -> None:
    if setup and not game.setup.get("exec"):
        raise GameError(f"{game.id!r} has no setup program")
    if setup and reinstall and game.install.get("exec"):
        # The erased C: would hold nothing for the setup program to set up.
        raise GameError(
            f"--setup with --reinstall for {game.id!r}: the installer must run "
            + "first; use --reinstall alone, then --setup"
        )
    if install and not setup and not game.install.get("exec"):
        raise GameError(f"{game.id!r} has no installer")


def choose_phase(
    game: Game, drive_c: Path, *, setup: bool, install: bool, reinstall: bool
) -> Phase:
    """Decide what this launch runs: the installer, the setup program or the game.

    `install` asks for the installer even when its marker is there, keeping
    C: as it is. `reinstall` means the caller has already erased C:. A game
    with an installer then runs it again; a tree game was simply seeded
    afresh. That the program asked for exists is `require_launchable`'s
    check, made before anything is erased.

    Raises:
        GameError: setup was asked for before the game's installer has run.
    """
    if setup:
        if game.install.get("exec") and not is_installed(game, drive_c):
            # The setup program sets up what the installer put on C:.
            raise GameError(
                f"--setup for {game.id!r}: the installer must run first; "
                + "start the game once, then use --setup"
            )
        return "setup"
    if install:
        return "install"
    # load_game refuses a marker with no installer, so a game without one is
    # always installed.
    if game.install.get("exec") and (reinstall or not is_installed(game, drive_c)):
        return "install"
    return "play"


def window_environment(game: Game) -> dict[str, str]:
    """Return the variables that give each game its own window class.

    SDL 2 reads the X11 and Wayland pair, SDL 3 reads SDL_APP_ID; each makes
    the window group with its own desktop entry.
    """
    name = f"doskeep-{game.id}"
    return {
        "SDL_VIDEO_X11_WMCLASS": name,
        "SDL_VIDEO_WAYLAND_WMCLASS": name,
        "SDL_APP_ID": name,
    }


def build_command(game: Game, drive_c: Path, *, phase: Phase, host: Host) -> list[str]:
    """Assemble the DOSBox command line for one launch.

    Configs layer as base, then the game's own, then the player's, each only
    when it exists. `--noprimaryconf --nolocalconf` keep DOSBox's own
    configuration files out.

    The packaged disc image is `require_launchable`'s check.

    Raises:
        GameError: the phase's program is missing.
    """
    argv = [host.dosbox, "--noprimaryconf", "--nolocalconf"]
    for conf in (host.base_conf, game.directory / "dosbox.conf", host.user_conf):
        if conf.is_file():
            argv += ["--conf", str(conf)]
    argv += ["-c", f'MOUNT C "{drive_c}"']
    image = game.media.get("image")
    if image:
        argv += ["-c", f'IMGMOUNT D "{game.directory / image}" -t iso']
    if phase == "install":
        argv += ["-c", f"{game.install.get('drive', 'D')}:"]
        argv += ["-c", _program(game, game.install, "install")]
    else:
        block = game.setup if phase == "setup" else game.run
        # A setup program usually sits beside the game, so it shares its
        # working directory unless it names its own.
        workdir = block.get("workdir") or game.run.get("workdir", "")
        argv += ["-c", "C:"]
        if workdir:
            argv += ["-c", f"CD \\{workdir}"]
        argv += ["-c", _program(game, block, "setup" if phase == "setup" else "run")]
    return [*argv, "--exit"]


def _program(game: Game, block: Mapping[str, str], section: str) -> str:
    program = block.get("exec", "")
    if not program:
        raise GameError(f"{game.ini_path}: missing [{section}] exec")
    # A batch file started without CALL replaces the startup batch, so the
    # `--exit` after it never runs and DOSBox stays at its prompt.
    if program.lower().endswith(BATCH_SUFFIX):
        return f"CALL {program}"
    return program


@dataclass(frozen=True, kw_only=True)
class Launch:
    """One planned launch: its phase, its drive, and what DOSBox gets."""

    game: Game
    phase: Phase
    drive_c: Path
    argv: tuple[str, ...]
    # The variables added to the environment DOSBox inherits.
    environment: Mapping[str, str]


def prepare(  # noqa: PLR0913  # one keyword per launch option
    game: Game,
    drive_c: Path,
    *,
    host: Host,
    setup: bool = False,
    install: bool = False,
    reinstall: bool = False,
    dry_run: bool = False,
) -> Launch:
    """Plan one launch, erasing and seeding the C: drive unless it is a dry run.

    Raises:
        GameError: the drive cannot be prepared or read, the phase cannot
            run, or, for a real run, DOSBox is not installed.
    """
    require_launchable(
        game,
        host=host,
        setup=setup,
        install=install,
        reinstall=reinstall,
        dry_run=dry_run,
    )
    try:
        if not dry_run:
            if reinstall and erase(drive_c):
                logger.info("erased %s", drive_c)
            if seed(game, drive_c):
                logger.info("copied %s to %s", game.longname, drive_c)
        phase = choose_phase(
            game, drive_c, setup=setup, install=install, reinstall=reinstall
        )
        if not host.base_conf.is_file():
            logger.warning("%s is missing; DOSBox starts without it", host.base_conf)
        argv = build_command(game, drive_c, phase=phase, host=host)
    except OSError as exc:
        raise GameError(f"cannot prepare {game.id} in {drive_c}: {exc}") from None
    return Launch(
        game=game,
        phase=phase,
        drive_c=drive_c,
        argv=tuple(argv),
        environment=window_environment(game),
    )


def require_launchable(
    game: Game,
    *,
    host: Host,
    setup: bool,
    install: bool,
    reinstall: bool,
    dry_run: bool,
) -> None:
    """Refuse a launch that cannot run, before `--reinstall` erases anything.

    Checks what a launch may need that the C: drive cannot change: the setup
    program or installer asked for, a tree game's packaged files, the
    packaged disc image, and, unless it is a dry run, DOSBox.

    Raises:
        GameError: one of them is missing, or setup was asked for with
            reinstall for a game whose installer must run first.
    """
    _require_program(game, setup=setup, install=install, reinstall=reinstall)
    if game.media_type == "tree":
        _ = _packaged_tree(game)
    image = game.media.get("image")
    if image and not (game.directory / image).is_file():
        raise GameError(f"the packaged disc image is missing: {game.directory / image}")
    if not dry_run and shutil.which(host.dosbox) is None:
        raise GameError(
            f"{host.dosbox!r} is not installed; install DOSBox Staging "
            + "or set DOSKEEP_DOSBOX"
        )


def run(launch: Launch, environment: Mapping[str, str]) -> int:
    """Run a planned launch under DOSBox.

    Args:
        launch: The plan from `prepare`.
        environment: The environment DOSBox inherits, before the launch's own
            variables are added.

    Returns:
        0 when DOSBox exited 0, 1 otherwise.

    Raises:
        GameError: DOSBox could not be started, or the installer ran and left
            no marker.
    """
    logger.info("running %s", " ".join(launch.argv))
    try:
        result = subprocess.run(  # noqa: S603  # argv built from the packaged game.ini
            list(launch.argv), check=False, env={**environment, **launch.environment}
        )
    except OSError as exc:
        raise GameError(f"cannot run {launch.argv[0]}: {exc}") from None
    try:
        installed = launch.phase != "install" or is_installed(
            launch.game, launch.drive_c
        )
    except OSError as exc:
        raise GameError(f"cannot read {launch.drive_c}: {exc}") from None
    if not installed:
        raise GameError(
            f"the installer did not leave {launch.game.marker} on C:; run with "
            + "--install to try again, or --reinstall to start from scratch"
        )
    if result.returncode != 0:
        logger.warning("DOSBox exited with status %d", result.returncode)
        return 1
    return 0
