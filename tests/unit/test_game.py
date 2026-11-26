from __future__ import annotations

import os
import re
import subprocess
from typing import TYPE_CHECKING

import pytest

from doskeep import game, recipe
from doskeep.game import GameError

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.unit

TREE_INI = """[game]
id = demo
name = Demo
longname = Demo Deluxe

[media]
type = tree
tree = data

[setup]
exec = SETUP.EXE

[run]
workdir = DEMO
exec = DEMO.EXE
"""

DISC_INI = """[game]
id = cdgame
name = CD Game

[media]
type = disc
image = media/GAME.ISO

[install]
drive = D
exec = INSTALL.EXE
marker = GAME\\GAME.BAT

[run]
workdir = GAME
exec = GAME.BAT
"""


def install(games: Path, game_id: str, ini: str) -> Path:
    directory = games / game_id
    directory.mkdir(parents=True)
    _ = (directory / "game.ini").write_text(ini, encoding="utf-8")
    return directory


@pytest.fixture
def games(tmp_path: Path) -> Path:
    return tmp_path / "games"


@pytest.fixture
def tree_game(games: Path) -> game.Game:
    directory = install(games, "demo", TREE_INI)
    (directory / "data/DEMO/SAVES").mkdir(parents=True)
    _ = (directory / "data/DEMO/DEMO.EXE").write_bytes(b"mz")
    return game.load_game(games, "demo")


@pytest.fixture
def disc_game(games: Path) -> game.Game:
    directory = install(games, "cdgame", DISC_INI)
    (directory / "media").mkdir()
    _ = (directory / "media/GAME.ISO").write_bytes(b"iso")
    return game.load_game(games, "cdgame")


def host(tmp_path: Path) -> game.Host:
    return game.Host(
        dosbox="dosbox",
        base_conf=tmp_path / "base.conf",
        user_conf=tmp_path / "user.conf",
    )


def test_resolve_ci_ignores_case(tmp_path: Path) -> None:
    target = tmp_path / "dune/Dune.Exe"
    target.parent.mkdir()
    _ = target.write_bytes(b"")

    assert game.resolve_ci(tmp_path, "DUNE\\DUNE.EXE") == target
    assert game.resolve_ci(tmp_path, "dune/missing.exe") is None
    assert game.resolve_ci(tmp_path, "DUNE\\DUNE.EXE\\X") is None


def test_load_game_keeps_dos_case_and_the_long_name(tree_game: game.Game) -> None:
    assert tree_game.id == "demo"
    assert tree_game.longname == "Demo Deluxe"
    assert tree_game.run == {"workdir": "DEMO", "exec": "DEMO.EXE"}
    assert tree_game.media_type == "tree"


def test_the_long_name_falls_back_to_the_name(disc_game: game.Game) -> None:
    assert disc_game.longname == "CD Game"


def test_an_unknown_game_lists_the_installed_ones(
    games: Path, tree_game: game.Game
) -> None:
    assert tree_game.id == "demo"
    with pytest.raises(
        GameError, match=r"no game 'dune' is installed \(installed: demo\)"
    ):
        _ = game.load_game(games, "dune")


@pytest.mark.parametrize(
    ("ini", "match"),
    [
        ("[game]\nid = x\n", r"missing \[run\] exec"),
        ("[game]\nname = x\n[run]\nexec = A.EXE\n", r"missing \[game\] id"),
        ("not an ini\n", "unreadable game.ini"),
        (
            "[game]\nid = x\n[media]\ntype = floppy\n[run]\nexec = A.EXE\n",
            "unknown media type 'floppy'",
        ),
        (
            "[game]\nid = x\n[install]\nmarker = A.EXE\n[run]\nexec = A.EXE\n",
            r"names a marker but no \[install\] exec",
        ),
    ],
)
def test_a_broken_game_ini_is_named(games: Path, ini: str, match: str) -> None:
    _ = install(games, "x", ini)

    with pytest.raises(GameError, match=match):
        _ = game.load_game(games, "x")


def test_a_percent_in_a_name_is_read_literally(games: Path) -> None:
    _ = install(
        games, "x", "[game]\nid = x\nname = 100% Dynamite\n[run]\nexec = A.EXE\n"
    )

    assert game.load_game(games, "x").name == "100% Dynamite"


def test_seeding_copies_the_tree_writable_and_only_once(
    tmp_path: Path, tree_game: game.Game
) -> None:
    packaged = tree_game.directory / "data/DEMO/DEMO.EXE"
    packaged.chmod(0o444)
    (tree_game.directory / "data/DEMO/SAVES").chmod(0o555)
    drive_c = tmp_path / "c"

    assert game.seed(tree_game, drive_c)
    assert (drive_c / "DEMO/DEMO.EXE").stat().st_mode & 0o600 == 0o600
    assert (drive_c / "DEMO/SAVES").stat().st_mode & 0o700 == 0o700
    _ = (drive_c / "DEMO/SAVES/GAME1.SAV").write_bytes(b"save")

    assert not game.seed(tree_game, drive_c)
    assert (drive_c / "DEMO/SAVES/GAME1.SAV").read_bytes() == b"save"
    (tree_game.directory / "data/DEMO/SAVES").chmod(0o755)


def test_a_disc_games_drive_starts_empty(tmp_path: Path, disc_game: game.Game) -> None:
    assert not game.seed(disc_game, tmp_path / "c")
    assert list((tmp_path / "c").iterdir()) == []


def test_a_missing_packaged_tree_is_reported(games: Path, tmp_path: Path) -> None:
    _ = install(games, "x", "[game]\nid = x\n[run]\nexec = A.EXE\n")

    with pytest.raises(GameError, match="packaged game files are missing"):
        _ = game.seed(game.load_game(games, "x"), tmp_path / "c")


def test_a_tree_game_plays_straight_away(tmp_path: Path, tree_game: game.Game) -> None:
    phase = game.choose_phase(
        tree_game, tmp_path, setup=False, install=False, reinstall=False
    )

    assert phase == "play"
    argv = game.build_command(
        tree_game, tmp_path / "c", phase=phase, host=host(tmp_path)
    )
    assert argv == [
        "dosbox",
        "--noprimaryconf",
        "--nolocalconf",
        "-c",
        f'MOUNT C "{tmp_path / "c"}"',
        "-c",
        "C:",
        "-c",
        "CD \\DEMO",
        "-c",
        "DEMO.EXE",
        "--exit",
    ]


def test_the_configs_layer_base_then_game_then_player(
    tmp_path: Path, tree_game: game.Game
) -> None:
    layers = [
        tmp_path / "base.conf",
        tree_game.directory / "dosbox.conf",
        tmp_path / "user.conf",
    ]
    for path in layers:
        _ = path.write_text("[cpu]\n", encoding="utf-8")

    argv = game.build_command(
        tree_game, tmp_path / "c", phase="play", host=host(tmp_path)
    )

    assert [argv[i + 1] for i, part in enumerate(argv) if part == "--conf"] == [
        str(path) for path in layers
    ]


def test_a_disc_game_installs_first_then_plays(
    tmp_path: Path, disc_game: game.Game
) -> None:
    drive_c = tmp_path / "c"
    drive_c.mkdir()

    assert (
        game.choose_phase(
            disc_game, drive_c, setup=False, install=False, reinstall=False
        )
        == "install"
    )
    argv = game.build_command(disc_game, drive_c, phase="install", host=host(tmp_path))
    image = disc_game.directory / "media/GAME.ISO"
    assert f'IMGMOUNT D "{image}" -t iso' in argv
    assert argv[-5:] == ["-c", "D:", "-c", "INSTALL.EXE", "--exit"]

    (drive_c / "game").mkdir()
    _ = (drive_c / "game/game.bat").write_text("", encoding="utf-8")
    assert game.is_installed(disc_game, drive_c)
    assert (
        game.choose_phase(
            disc_game, drive_c, setup=False, install=False, reinstall=False
        )
        == "play"
    )
    argv = game.build_command(disc_game, drive_c, phase="play", host=host(tmp_path))
    assert argv[-7:] == ["-c", "C:", "-c", "CD \\GAME", "-c", "CALL GAME.BAT", "--exit"]


@pytest.mark.parametrize(
    ("program", "command"),
    [
        ("GAME.BAT", "CALL GAME.BAT"),
        ("game.bat", "CALL game.bat"),
        ("GAME.EXE", "GAME.EXE"),
        ("GAME.COM", "GAME.COM"),
    ],
)
def test_only_a_batch_file_is_called_so_dosbox_exits_after_it(
    tmp_path: Path, games: Path, program: str, command: str
) -> None:
    _ = install(games, "batch", f"[game]\nid = batch\n[run]\nexec = {program}\n")
    batch = game.load_game(games, "batch")

    argv = game.build_command(batch, tmp_path / "c", phase="play", host=host(tmp_path))

    assert argv[-3:] == ["-c", command, "--exit"]


def test_reinstall_reruns_the_installer_or_simply_plays(
    tmp_path: Path, tree_game: game.Game, disc_game: game.Game
) -> None:
    assert (
        game.choose_phase(
            disc_game, tmp_path, setup=False, install=False, reinstall=True
        )
        == "install"
    )
    assert (
        game.choose_phase(
            tree_game, tmp_path, setup=False, install=False, reinstall=True
        )
        == "play"
    )


def test_install_reruns_the_installer_even_when_its_marker_is_there(
    tmp_path: Path, disc_game: game.Game
) -> None:
    (tmp_path / "game").mkdir()
    _ = (tmp_path / "game/game.bat").write_text("", encoding="utf-8")
    assert game.is_installed(disc_game, tmp_path)

    phase = game.choose_phase(
        disc_game, tmp_path, setup=False, install=True, reinstall=False
    )

    assert phase == "install"


def test_install_with_reinstall_runs_the_installer(
    tmp_path: Path, disc_game: game.Game
) -> None:
    phase = game.choose_phase(
        disc_game, tmp_path, setup=False, install=True, reinstall=True
    )

    assert phase == "install"


@pytest.mark.parametrize("reinstall", [False, True])
def test_install_fails_for_a_game_without_an_installer(
    tmp_path: Path, tree_game: game.Game, *, reinstall: bool
) -> None:
    with pytest.raises(GameError, match="'demo' has no installer"):
        _ = game.prepare(
            tree_game,
            tmp_path / "c",
            host=host(tmp_path),
            install=True,
            reinstall=reinstall,
            dry_run=True,
        )


@pytest.mark.parametrize("also_install", [False, True])
def test_setup_runs_once_a_disc_games_installer_has_run(
    tmp_path: Path, games: Path, *, also_install: bool
) -> None:
    directory = install(
        games,
        "both",
        DISC_INI.replace("id = cdgame", "id = both") + "\n[setup]\nexec = SETUP.EXE\n",
    )
    (directory / "media").mkdir()
    _ = (directory / "media/GAME.ISO").write_bytes(b"iso")
    both = game.load_game(games, "both")
    drive = tmp_path / "c"
    (drive / "GAME").mkdir(parents=True)
    _ = (drive / "GAME/GAME.BAT").write_text("", encoding="utf-8")

    phase = game.choose_phase(
        both, drive, setup=True, install=also_install, reinstall=False
    )

    assert phase == "setup"


def test_setup_wins_over_install(tmp_path: Path, tree_game: game.Game) -> None:
    phase = game.choose_phase(
        tree_game, tmp_path, setup=True, install=True, reinstall=False
    )

    assert phase == "setup"


def test_setup_runs_the_setup_program_from_the_games_directory(
    tmp_path: Path, tree_game: game.Game, disc_game: game.Game
) -> None:
    assert (
        game.choose_phase(
            tree_game, tmp_path, setup=True, install=False, reinstall=False
        )
        == "setup"
    )
    argv = game.build_command(tree_game, tmp_path, phase="setup", host=host(tmp_path))
    assert argv[-4:] == ["CD \\DEMO", "-c", "SETUP.EXE", "--exit"]
    with pytest.raises(GameError, match="'cdgame' has no setup program"):
        _ = game.prepare(
            disc_game, tmp_path / "c", host=host(tmp_path), setup=True, dry_run=True
        )


def test_a_missing_disc_image_is_reported(tmp_path: Path, disc_game: game.Game) -> None:
    (disc_game.directory / "media/GAME.ISO").unlink()

    with pytest.raises(GameError, match="packaged disc image is missing"):
        _ = game.prepare(disc_game, tmp_path / "c", host=host(tmp_path), dry_run=True)


def test_a_percent_reaches_the_command_line_unchanged(
    games: Path, tmp_path: Path
) -> None:
    _ = install(games, "x", "[game]\nid = x\n[run]\nexec = 100%.EXE\n")
    loaded = game.load_game(games, "x")

    assert "100%.EXE" in game.build_command(
        loaded, tmp_path, phase="play", host=host(tmp_path)
    )


def test_each_game_gets_its_own_window_class(tree_game: game.Game) -> None:
    assert game.window_environment(tree_game) == {
        "SDL_VIDEO_X11_WMCLASS": "doskeep-demo",
        "SDL_VIDEO_WAYLAND_WMCLASS": "doskeep-demo",
        "SDL_APP_ID": "doskeep-demo",
    }


@pytest.mark.parametrize("bad", ["../x", "x/y", "", ".", "Demo", "-x", "/etc"])
def test_an_id_that_is_not_a_plain_name_is_refused(games: Path, bad: str) -> None:
    with pytest.raises(GameError, match="is not a game id"):
        _ = game.check_id(bad)
    with pytest.raises(GameError, match="is not a game id"):
        _ = game.load_game(games, bad)


def test_a_game_ini_naming_another_game_is_refused(games: Path) -> None:
    _ = install(games, "demo", "[game]\nid = other\n[run]\nexec = A.EXE\n")

    with pytest.raises(GameError, match="names the game 'other', not 'demo'"):
        _ = game.load_game(games, "demo")


def test_an_interrupted_seed_is_redone(tmp_path: Path, tree_game: game.Game) -> None:
    drive_c = tmp_path / "data/c"
    leftover = tmp_path / f"data/{game.SEEDING_PREFIX}half"
    leftover.mkdir(parents=True)
    _ = (leftover / "PARTIAL.DAT").write_bytes(b"x")
    drive_c.mkdir()

    assert game.seed(tree_game, drive_c)

    assert (drive_c / "DEMO/DEMO.EXE").is_file()
    assert not leftover.exists()
    assert sorted(path.name for path in drive_c.parent.iterdir()) == ["c"]


@pytest.mark.needs_unprivileged
def test_a_failed_seed_leaves_no_drive(tmp_path: Path, tree_game: game.Game) -> None:
    unreadable = tree_game.directory / "data/DEMO/DEMO.EXE"
    unreadable.chmod(0)
    drive_c = tmp_path / "data/c"
    try:
        with pytest.raises(GameError, match=r"cannot copy the game to .*DEMO\.EXE"):
            _ = game.seed(tree_game, drive_c)
    finally:
        unreadable.chmod(0o644)

    assert list(drive_c.parent.iterdir()) == []


def test_erasing_removes_the_drive_and_says_whether_there_was_one(
    tmp_path: Path,
) -> None:
    drive_c = tmp_path / "c"
    (drive_c / "SAVES").mkdir(parents=True)

    assert game.erase(drive_c)
    assert not drive_c.exists()
    assert not game.erase(drive_c)


@pytest.mark.needs_unprivileged
def test_a_drive_that_cannot_be_erased_is_a_game_error(tmp_path: Path) -> None:
    drive_c = tmp_path / "c"
    (drive_c / "SAVES").mkdir(parents=True)
    _ = (drive_c / "SAVES/GAME1.SAV").write_bytes(b"s")
    (drive_c / "SAVES").chmod(0o500)
    try:
        with pytest.raises(GameError, match=f"cannot erase {re.escape(str(drive_c))}"):
            _ = game.erase(drive_c)
    finally:
        (drive_c / "SAVES").chmod(0o700)


def test_prepare_seeds_and_plans_the_launch(
    tmp_path: Path, tree_game: game.Game
) -> None:
    dosbox = tmp_path / "dosbox"
    _ = dosbox.write_text("#!/bin/sh\n", encoding="utf-8")
    dosbox.chmod(0o755)
    machine = game.Host(
        dosbox=str(dosbox), base_conf=tmp_path / "base.conf", user_conf=tmp_path / "u"
    )

    plan = game.prepare(tree_game, tmp_path / "c", host=machine)

    assert plan.phase == "play"
    assert plan.argv[0] == str(dosbox)
    assert plan.environment["SDL_APP_ID"] == "doskeep-demo"
    assert (tmp_path / "c/DEMO/DEMO.EXE").is_file()


def test_a_dry_run_plan_touches_nothing_and_needs_no_dosbox(
    tmp_path: Path, tree_game: game.Game
) -> None:
    plan = game.prepare(
        tree_game, tmp_path / "c", host=host(tmp_path), reinstall=True, dry_run=True
    )

    assert plan.phase == "play"
    assert not (tmp_path / "c").exists()


def test_a_real_run_needs_dosbox(tmp_path: Path, tree_game: game.Game) -> None:
    machine = game.Host(
        dosbox=str(tmp_path / "none"),
        base_conf=tmp_path / "b",
        user_conf=tmp_path / "u",
    )

    with pytest.raises(GameError, match="is not installed; install DOSBox Staging"):
        _ = game.prepare(tree_game, tmp_path / "c", host=machine)


@pytest.mark.needs_unprivileged
def test_an_unreadable_game_ini_says_why(games: Path) -> None:
    ini = install(games, "demo", TREE_INI) / "game.ini"
    ini.chmod(0)
    try:
        with pytest.raises(
            GameError, match=r"unreadable game\.ini: .*Permission denied"
        ):
            _ = game.load_game(games, "demo")
    finally:
        ini.chmod(0o644)


@pytest.mark.needs_unprivileged
def test_a_drive_that_cannot_be_read_is_a_game_error(
    tmp_path: Path, disc_game: game.Game
) -> None:
    drive_c = tmp_path / "c"
    drive_c.mkdir(mode=0o300)
    try:
        with pytest.raises(
            GameError, match=f"cannot prepare cdgame in {re.escape(str(drive_c))}"
        ):
            _ = game.prepare(disc_game, drive_c, host=host(tmp_path), dry_run=True)
    finally:
        drive_c.chmod(0o700)


def test_a_dosbox_that_cannot_be_started_is_a_game_error(
    tmp_path: Path, tree_game: game.Game
) -> None:
    dosbox = tmp_path / "dosbox"
    _ = dosbox.write_text("not a program\n", encoding="utf-8")
    plan = game.Launch(
        game=tree_game,
        phase="play",
        drive_c=tmp_path / "c",
        argv=(str(dosbox), "--exit"),
        environment={},
    )

    with pytest.raises(
        GameError, match=f"cannot run {re.escape(str(dosbox))}: .*Permission denied"
    ):
        _ = game.run(plan, {})


def test_the_id_patterns_of_recipes_and_installed_games_agree() -> None:
    # Deliberately written twice: game.ini is read by a doskeep-run that may
    # not be the doskeep that wrote it, so game.py does not import recipe.py.
    assert game.ID_RE.pattern == recipe.ID_RE.pattern
    assert game.MEDIA_TYPES == recipe.MEDIA_TYPES


def test_a_seed_another_live_run_is_copying_is_left_alone(
    tmp_path: Path, tree_game: game.Game
) -> None:
    # A process that has ended, so its id names nobody.
    gone = subprocess.Popen(["true"])  # noqa: S607
    _ = gone.wait()
    drive_c = tmp_path / "data/c"
    live = drive_c.parent / f"{game.SEEDING_PREFIX}{os.getpid()}-live"
    dead = drive_c.parent / f"{game.SEEDING_PREFIX}{gone.pid}-dead"
    live.mkdir(parents=True)
    dead.mkdir()

    assert game.seed(tree_game, drive_c)

    assert live.is_dir()
    assert not dead.exists()
