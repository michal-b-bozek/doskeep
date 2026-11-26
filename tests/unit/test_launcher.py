from __future__ import annotations

from pathlib import Path
import shutil
from typing import TYPE_CHECKING

import pytest
import typer

from doskeep import builder, config, launcher, recipe

if TYPE_CHECKING:
    from collections.abc import Callable

    from conftest import Dosbox, DosboxMaker, RecipeWriter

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
exec = DEMO.EXE
"""

DISC_INI = """[game]
id = cdgame
name = CD Game
longname = CD Game (CD-ROM)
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


class Machine:
    def __init__(self, tmp_path: Path, dosbox: Dosbox) -> None:
        self.tmp_path = tmp_path
        self.games = tmp_path / "games"
        self.dosbox = dosbox
        self.data_home = tmp_path / "home/.local/share"

    def drive_c(self, game_id: str) -> Path:
        return self.data_home / "doskeep" / game_id / "c"

    def install(self, game_id: str, ini: str) -> Path:
        directory = self.games / game_id
        directory.mkdir(parents=True)
        _ = (directory / "game.ini").write_text(ini, encoding="utf-8")
        _ = (directory / "dosbox.conf").write_text("[cpu]\n", encoding="utf-8")
        return directory


@pytest.fixture
def machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, make_dosbox: DosboxMaker
) -> Machine:
    dosbox = make_dosbox()
    found = Machine(tmp_path, dosbox)
    base = tmp_path / "base.conf"
    _ = base.write_text("[sdl]\n", encoding="utf-8")
    monkeypatch.setenv("DOSKEEP_GAMES_DIR", str(found.games))
    monkeypatch.setenv("DOSKEEP_DOSBOX", str(dosbox.path))
    monkeypatch.setenv("DOSKEEP_BASE_CONF", str(base))
    tree = found.install("demo", TREE_INI) / "data"
    tree.mkdir()
    _ = (tree / "DEMO.EXE").write_bytes(b"mz")
    media = found.install("cdgame", DISC_INI) / "media"
    media.mkdir()
    _ = (media / "GAME.ISO").write_bytes(b"iso")
    return found


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    status = launcher.main(list(argv))
    captured = capsys.readouterr()
    return status, captured.out, captured.err


def test_a_tree_game_runs_quietly_with_status_0(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "demo") == (0, "", "")
    assert len(machine.dosbox.calls()) == 1


def test_the_first_run_seeds_the_c_drive(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = run(capsys, "demo")

    assert (machine.drive_c("demo") / "DEMO.EXE").is_file()


def test_dosbox_starts_the_games_program_and_exits(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = run(capsys, "demo")

    (argv,) = machine.dosbox.argvs()
    assert argv[-3:] == ["-c", "DEMO.EXE", "--exit"]


def test_dosbox_reads_no_config_of_its_own_and_the_base_first(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = run(capsys, "demo")

    (argv,) = machine.dosbox.argvs()
    assert argv[:5] == [
        "--noprimaryconf",
        "--nolocalconf",
        "--conf",
        str(machine.tmp_path / "base.conf"),
        "--conf",
    ]


def test_dosbox_gets_the_window_class_and_the_callers_environment(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOSKEEP_TEST_PASSED_THROUGH", "yes")

    _ = run(capsys, "demo")

    (env,) = machine.dosbox.envs()
    assert env["SDL_APP_ID"] == "doskeep-demo"
    assert env["DOSKEEP_TEST_PASSED_THROUGH"] == "yes"


def test_the_players_own_config_layers_last(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    user = machine.tmp_path / "home/.config/doskeep/demo.conf"
    user.parent.mkdir(parents=True)
    _ = user.write_text("[cpu]\n", encoding="utf-8")

    assert run(capsys, "demo")[0] == 0

    (argv,) = machine.dosbox.argvs()
    confs = [argv[i + 1] for i, part in enumerate(argv) if part == "--conf"]
    assert confs[-1] == str(user)
    assert len(confs) == 3


def test_a_base_conf_in_the_working_directory_is_ignored(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The installed default, moved where the test controls it.
    installed = machine.tmp_path / "usr-share-doskeep/base.conf"
    installed.parent.mkdir()
    _ = installed.write_text("[sdl]\n", encoding="utf-8")
    monkeypatch.setattr(config, "DEFAULT_BASE_CONF", installed)
    monkeypatch.delenv("DOSKEEP_BASE_CONF")
    (machine.tmp_path / "data").mkdir()
    _ = (machine.tmp_path / "data/base.conf").write_text("[sdl]\n", encoding="utf-8")

    status, _, _ = run(capsys, "demo")

    assert status == 0
    (argv,) = machine.dosbox.argvs()
    confs = [argv[i + 1] for i, part in enumerate(argv) if part == "--conf"]
    assert confs == [str(installed), str(machine.games / "demo/dosbox.conf")]


def test_a_disc_game_runs_its_installer_first(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    installer = machine.tmp_path / "bin/installer"
    installer.parent.mkdir(exist_ok=True)
    drive = machine.drive_c("cdgame")
    _ = installer.write_text(
        f'#!/bin/sh\necho "$@" > "{machine.tmp_path}/installer.log"\n'
        + f'mkdir -p "{drive}/game" && touch "{drive}/game/game.bat"\n',
        encoding="utf-8",
    )
    installer.chmod(0o755)
    monkeypatch.setenv("DOSKEEP_DOSBOX", str(installer))

    status, out, err = run(capsys, "cdgame")

    assert (status, out) == (0, "")
    assert "Running the DOS installer of CD Game (CD-ROM)" in err
    assert (
        "Keep the folder the installer suggests: the package looks for the game there."
        in err
    )
    logged = (machine.tmp_path / "installer.log").read_text(encoding="utf-8")
    assert logged.endswith("-c D: -c INSTALL.EXE --exit\n")

    monkeypatch.setenv("DOSKEEP_DOSBOX", str(machine.dosbox.path))
    assert run(capsys, "cdgame")[0] == 0
    assert machine.dosbox.argvs()[0][-3:] == ["-c", "CALL GAME.BAT", "--exit"]


def test_an_installer_that_leaves_no_marker_fails(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    status, out, err = run(capsys, "cdgame")

    assert machine.dosbox.argvs()[0][-3:] == ["-c", "INSTALL.EXE", "--exit"]
    assert (status, out) == (1, "")
    assert "doskeep-run: the installer did not leave GAME\\GAME.BAT on C:" in err
    assert "run with --install to try again" in err
    assert "or --reinstall to start from scratch" in err


def test_setup_runs_the_setup_program(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "demo", "--setup")[0] == 0
    assert machine.dosbox.argvs()[0][-2:] == ["SETUP.EXE", "--exit"]

    status, _, err = run(capsys, "cdgame", "--setup")
    assert status == 1
    assert "'cdgame' has no setup program" in err


def test_dry_run_prints_the_command_and_changes_nothing(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    status, out, err = run(capsys, "demo", "--dry-run")

    assert (status, err) == (0, "")
    lines = out.splitlines()
    assert lines[:2] == ["phase: play", f"drive C: {machine.drive_c('demo')}"]
    assert "env: SDL_APP_ID=doskeep-demo" in lines
    assert lines[-1] == "--exit"
    assert str(machine.dosbox.path) in lines
    assert not machine.drive_c("demo").exists()
    assert machine.dosbox.calls() == []


def test_reinstall_erases_the_drive_and_starts_again(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "demo")[0] == 0
    save = machine.drive_c("demo") / "GAME1.SAV"
    _ = save.write_bytes(b"save")

    status, out, _ = run(capsys, "demo", "--reinstall", "--dry-run")
    assert (status, save.exists()) == (0, True)
    assert out.startswith("phase: play\n")

    assert run(capsys, "demo", "--reinstall")[0] == 0
    assert not save.exists()
    assert (machine.drive_c("demo") / "DEMO.EXE").is_file()


@pytest.mark.parametrize(
    ("game_id", "flag", "missing"),
    [("demo", "--install", "installer"), ("cdgame", "--setup", "setup program")],
)
def test_reinstall_keeps_the_saves_when_the_launch_cannot_run(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    game_id: str,
    flag: str,
    missing: str,
) -> None:
    drive = machine.drive_c(game_id)
    drive.mkdir(parents=True)
    save = drive / "GAME1.SAV"
    _ = save.write_bytes(b"save")

    status, out, err = run(capsys, game_id, "--reinstall", flag)

    assert (status, out) == (1, "")
    assert err == f"doskeep-run: {game_id!r} has no {missing}\n"
    assert save.read_bytes() == b"save"
    assert machine.dosbox.calls() == []


@pytest.mark.parametrize(
    ("game_id", "missing", "expected"),
    [
        pytest.param("cdgame", "dosbox", "is not installed", id="dosbox"),
        pytest.param(
            "cdgame", "media/GAME.ISO", "the packaged disc image is missing", id="image"
        ),
        pytest.param("demo", "data", "the packaged game files are missing", id="tree"),
    ],
)
def test_reinstall_keeps_the_saves_when_dosbox_or_the_game_is_missing(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    game_id: str,
    missing: str,
    expected: str,
) -> None:
    drive = machine.drive_c(game_id)
    drive.mkdir(parents=True)
    save = drive / "GAME1.SAV"
    _ = save.write_bytes(b"save")
    if missing == "dosbox":
        monkeypatch.setenv("DOSKEEP_DOSBOX", str(machine.tmp_path / "no-dosbox"))
    elif (machine.games / game_id / missing).is_dir():
        shutil.rmtree(machine.games / game_id / missing)
    else:
        (machine.games / game_id / missing).unlink()

    status, out, err = run(capsys, game_id, "--reinstall")

    assert (status, out) == (1, "")
    assert expected in err
    assert save.read_bytes() == b"save"


def test_reinstall_with_setup_is_refused_when_the_installer_must_run_first(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = machine.install(
        "both",
        DISC_INI.replace("id = cdgame", "id = both") + "[setup]\nexec = SETUP.EXE\n",
    )
    (machine.games / "both/media").mkdir()
    _ = (machine.games / "both/media/GAME.ISO").write_bytes(b"iso")
    drive = machine.drive_c("both")
    drive.mkdir(parents=True)
    save = drive / "GAME1.SAV"
    _ = save.write_bytes(b"save")

    status, out, err = run(capsys, "both", "--reinstall", "--setup")

    assert (status, out) == (1, "")
    assert err == (
        "doskeep-run: --setup with --reinstall for 'both': the installer must "
        + "run first; use --reinstall alone, then --setup\n"
    )
    assert save.read_bytes() == b"save"
    assert machine.dosbox.calls() == []


def test_reinstall_with_setup_reseeds_a_tree_game_and_runs_setup(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "demo")[0] == 0
    drive = machine.drive_c("demo")
    save = drive / "GAME1.SAV"
    _ = save.write_bytes(b"save")
    (drive / "DEMO.EXE").unlink()

    status, _, _ = run(capsys, "demo", "--reinstall", "--setup")

    assert status == 0
    assert not save.exists()
    assert (drive / "DEMO.EXE").is_file()
    assert machine.dosbox.argvs()[-1][-2:] == ["SETUP.EXE", "--exit"]


def test_setup_before_the_installer_has_run_is_refused(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    ini = DISC_INI.replace("id = cdgame", "id = both") + "[setup]\nexec = SETUP.EXE\n"
    _ = machine.install("both", ini)
    (machine.games / "both/media").mkdir()
    _ = (machine.games / "both/media/GAME.ISO").write_bytes(b"iso")

    status, out, err = run(capsys, "both", "--setup")

    assert (status, out) == (1, "")
    assert err == (
        "doskeep-run: --setup for 'both': the installer must run first; "
        + "start the game once, then use --setup\n"
    )
    assert machine.dosbox.calls() == []


def test_a_dry_run_of_setup_before_the_installer_has_run_is_refused(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    ini = DISC_INI.replace("id = cdgame", "id = both") + "[setup]\nexec = SETUP.EXE\n"
    _ = machine.install("both", ini)
    (machine.games / "both/media").mkdir()
    _ = (machine.games / "both/media/GAME.ISO").write_bytes(b"iso")

    status, out, err = run(capsys, "both", "--dry-run", "--setup")

    assert (status, out) == (1, "")
    assert "the installer must run first" in err


def test_reinstall_reruns_a_disc_games_installer(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    marker = machine.drive_c("cdgame") / "GAME/GAME.BAT"
    marker.parent.mkdir(parents=True)
    _ = marker.write_text("", encoding="utf-8")

    _, out, _ = run(capsys, "cdgame", "--reinstall", "--dry-run")

    assert out.startswith("phase: install\n")
    assert marker.exists()


def test_install_reruns_the_installer_and_keeps_the_drive(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    marker = machine.drive_c("cdgame") / "GAME/GAME.BAT"
    marker.parent.mkdir(parents=True)
    _ = marker.write_text("", encoding="utf-8")
    save = machine.drive_c("cdgame") / "GAME/GAME1.SAV"
    _ = save.write_bytes(b"save")

    status, _, err = run(capsys, "cdgame", "--install")

    assert status == 0
    assert "Running the DOS installer of CD Game (CD-ROM)" in err
    assert machine.dosbox.argvs()[0][-3:] == ["-c", "INSTALL.EXE", "--exit"]
    assert save.read_bytes() == b"save"


def test_install_with_reinstall_erases_the_drive_then_installs(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    save = machine.drive_c("cdgame") / "GAME/GAME1.SAV"
    save.parent.mkdir(parents=True)
    _ = save.write_bytes(b"save")

    status, _, _ = run(capsys, "cdgame", "--install", "--reinstall")

    assert status == 1  # the stub DOSBox leaves no marker behind
    assert machine.dosbox.argvs()[0][-3:] == ["-c", "INSTALL.EXE", "--exit"]
    assert not save.exists()


def test_install_fails_for_a_game_without_an_installer(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    status, out, err = run(capsys, "demo", "--install")

    assert (status, out) == (1, "")
    assert err == "doskeep-run: 'demo' has no installer\n"
    assert machine.dosbox.calls() == []


def test_where_prints_the_drive_the_dry_run_reports_and_nothing_else(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    _, dry, _ = run(capsys, "demo", "--dry-run")
    reported = dry.splitlines()[1].removeprefix("drive C: ")

    status, out, err = run(capsys, "demo", "--where")

    assert (status, out, err) == (0, f"{reported}\n", "")
    assert reported == str(machine.drive_c("demo"))
    assert not machine.drive_c("demo").exists()
    assert machine.dosbox.calls() == []


def test_where_needs_no_other_setting_and_no_installed_game(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOSKEEP_LOG_LEVEL", "chatty")
    monkeypatch.setenv("DOSKEEP_RECIPE_DIR", str(machine.tmp_path / "typo"))

    status, out, err = run(capsys, "notinstalled", "--where")

    assert (status, out, err) == (0, f"{machine.drive_c('notinstalled')}\n", "")


@pytest.mark.usefixtures("machine")
def test_where_refuses_an_id_that_is_not_a_path_component(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status, out, err = run(capsys, "../escape", "--where")

    assert (status, out) == (1, "")
    assert err.startswith("doskeep-run: '../escape' is not a game id")


@pytest.mark.parametrize("flag", ["--reinstall", "--dry-run", "--setup"])
def test_an_id_that_is_a_path_is_refused_before_anything_is_touched(
    machine: Machine, capsys: pytest.CaptureFixture[str], flag: str
) -> None:
    outside = machine.data_home / "doskeep/x"
    outside.mkdir(parents=True)
    victim = machine.data_home / "keep.txt"
    _ = victim.write_text("mine", encoding="utf-8")

    status, out, err = run(capsys, "../x", flag)

    assert (status, out) == (1, "")
    assert err.startswith("doskeep-run: '../x' is not a game id")
    assert victim.read_text(encoding="utf-8") == "mine"
    assert outside.is_dir()
    assert machine.dosbox.calls() == []


def test_an_unknown_game_is_one_line_and_status_1(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    status, out, err = run(capsys, "dune")

    assert (status, out) == (1, "")
    assert err == "doskeep-run: no game 'dune' is installed (installed: cdgame, demo)\n"
    assert machine.dosbox.calls() == []


def test_a_bad_setting_fails_before_anything_happens(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOSKEEP_LOG_LEVEL", "chatty")

    status, out, err = run(capsys, "demo")

    assert (status, out) == (1, "")
    assert err.startswith("doskeep-run: DOSKEEP_LOG_LEVEL is 'chatty'")
    assert not machine.drive_c("demo").exists()


@pytest.mark.parametrize("argv", [[], ["demo", "--fullscreen"]])
def test_a_usage_error_exits_2(
    machine: Machine, capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    status, out, err = run(capsys, *argv)

    assert (status, out) == (2, "")
    assert err.startswith("Usage: doskeep-run [OPTIONS] ID")
    assert machine.dosbox.calls() == []


def test_help_is_plain_text(capsys: pytest.CaptureFixture[str]) -> None:
    status, out, _ = run(capsys, "--help")

    assert status == 0
    assert "Usage: doskeep-run [OPTIONS] ID" in out
    for flag in ("--setup", "--install", "--reinstall", "--dry-run", "--where"):
        assert flag in out
    assert "\\[" not in out
    assert "\x1b" not in out
    assert "--install-completion" not in out


def test_a_missing_dosbox_is_reported(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOSKEEP_DOSBOX", str(machine.tmp_path / "no-dosbox"))

    status, _, err = run(capsys, "demo")

    assert status == 1
    assert "is not installed; install DOSBox Staging" in err


def test_a_failing_dosbox_is_status_1(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    make_dosbox: DosboxMaker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failing = make_dosbox(status=3, name="failing-dosbox")
    monkeypatch.setenv("DOSKEEP_DOSBOX", str(failing.path))

    status, out, err = run(capsys, "demo")

    assert (status, out) == (1, "")
    assert err == "doskeep-run: warning: DOSBox exited with status 3\n"
    assert machine.dosbox.calls() == []


@pytest.mark.parametrize(
    ("argv", "level"), [(["--verbose"], None), (["-v"], None), ([], "info")]
)
def test_verbose_or_the_level_setting_shows_info_on_stderr(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    argv: list[str],
    level: str | None,
) -> None:
    if level:
        monkeypatch.setenv("DOSKEEP_LOG_LEVEL", level)

    status, out, err = run(capsys, "demo", *argv)

    assert (status, out) == (0, "")
    assert (
        f"doskeep-run: info: copied Demo Deluxe to {machine.drive_c('demo')}\n" in err
    )
    assert all(line.startswith("doskeep-run: info: ") for line in err.splitlines())


def test_the_level_error_hides_warnings(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    make_dosbox: DosboxMaker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DOSKEEP_LOG_LEVEL", "error")
    monkeypatch.setenv("DOSKEEP_DOSBOX", str(make_dosbox(status=3, name="f").path))

    assert run(capsys, "demo") == (1, "", "")
    assert machine.games.is_dir()


def test_the_man_page_documents_exactly_the_flags_doskeep_run_has(
    write_recipe: RecipeWriter,
) -> None:
    page = builder.render_manpage(recipe.load(write_recipe()))
    documented = {
        line.removeprefix(".B ").replace("\\-", "-")
        for line in page.splitlines()
        if line.startswith(".B \\-\\-")
    }
    command = typer.main.get_command(launcher.app)
    defined = {
        name
        for param in command.params
        for name in (*param.opts, *param.secondary_opts)
        if name.startswith("--")
    }

    assert documented == defined


def test_an_unexpected_error_is_one_line_and_status_1(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_args: object, **_kwargs: object) -> int:
        raise ValueError("no\nsuch thing")

    monkeypatch.setattr(launcher, "launch", broken)

    status, out, err = run(capsys, "demo")

    assert (status, out) == (1, "")
    assert err == (
        "doskeep-run: unexpected error: ValueError: no such thing "
        + "(rerun with --verbose to see the traceback)\n"
    )
    assert machine.dosbox.calls() == []


def test_verbose_adds_the_traceback_of_an_unexpected_error(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_args: object, **_kwargs: object) -> int:
        raise ValueError("no such thing")

    monkeypatch.setattr(launcher, "launch", broken)

    status, _, err = run(capsys, "demo", "--verbose")

    assert status == 1
    lines = err.splitlines()
    assert lines[0] == "doskeep-run: unexpected error: ValueError: no such thing"
    assert lines[1] == "Traceback (most recent call last):"
    assert lines[-1] == "ValueError: no such thing"
    assert machine.games.is_dir()


@pytest.mark.parametrize("verbose", [[], ["--verbose"]])
def test_ctrl_c_is_status_130(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    verbose: list[str],
) -> None:
    def interrupted(*_args: object, **_kwargs: object) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(launcher, "launch", interrupted)

    assert run(capsys, "demo", *verbose) == (130, "", "doskeep-run: interrupted\n")
    assert machine.games.is_dir()


def test_system_exit_is_not_caught(
    machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def leave(*_args: object, **_kwargs: object) -> int:
        raise SystemExit(7)

    monkeypatch.setattr(launcher, "launch", leave)

    with pytest.raises(SystemExit) as raised:
        _ = launcher.main(["demo"])
    assert raised.value.code == 7
    assert machine.games.is_dir()


def test_where_reports_an_unusable_home(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    no_home: Callable[[], Path],
) -> None:
    monkeypatch.delenv("HOME")
    monkeypatch.delenv("XDG_DATA_HOME")

    monkeypatch.setattr(Path, "home", staticmethod(no_home))

    status, out, err = run(capsys, "demo", "--where")

    assert (status, out) == (1, "")
    assert err.startswith("doskeep-run: HOME is not set")


def test_an_error_before_logging_is_set_up_honours_verbose(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object, **_kwargs: object) -> object:
        raise ValueError("before logging")

    monkeypatch.setattr(config, "load", broken)

    status, _, err = run(capsys, "demo", "--verbose")

    assert status == 1
    lines = err.splitlines()
    assert lines[0] == "doskeep-run: unexpected error: ValueError: before logging"
    assert "rerun with --verbose" not in err
    assert lines[-1] == "ValueError: before logging"


@pytest.mark.parametrize(
    ("level", "shown"), [("debug", "traceback"), ("error", "hint")]
)
def test_an_error_before_logging_is_set_up_honours_the_level_setting(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    level: str,
    shown: str,
) -> None:
    def broken(*_args: object, **_kwargs: object) -> object:
        raise ValueError("before logging")

    monkeypatch.setattr(config, "load", broken)
    monkeypatch.setenv("DOSKEEP_LOG_LEVEL", level)

    _, _, err = run(capsys, "demo")

    has_traceback = "Traceback (most recent call last):" in err
    has_hint = "rerun with --verbose" in err
    assert (has_traceback, has_hint) == (shown == "traceback", shown == "hint")


def test_an_error_with_no_message_has_no_trailing_colon(
    machine: Machine,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_args: object, **_kwargs: object) -> int:
        raise RuntimeError

    monkeypatch.setattr(launcher, "launch", broken)

    _, _, err = run(capsys, "demo")

    assert err == (
        "doskeep-run: unexpected error: RuntimeError "
        + "(rerun with --verbose to see the traceback)\n"
    )
    assert machine.games.is_dir()
