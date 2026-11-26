from __future__ import annotations

import ast
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from doskeep import config
from doskeep.config import ConfigError

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.unit

PACKAGE = Path(config.__file__).parent
# The one module allowed to read the environment.
READER = PACKAGE / "config.py"
ENV_NAMES = frozenset({"environ", "environb", "getenv", "getenvb", "putenv"})


def reads_the_environment(source: str) -> bool:
    """Tell whether Python source reaches for the process environment."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Attribute) and node.attr in ENV_NAMES:
            return True
        if (
            isinstance(node, ast.ImportFrom)
            and node.module == "os"
            and any(alias.name in ENV_NAMES for alias in node.names)
        ):
            return True
    return False


@pytest.mark.parametrize(
    "source",
    [
        "import os\nos.environ['X']\n",
        "import os\nos.getenv('X')\n",
        "from os import environ\n",
        "from os import getenv as g\n",
        "import os as o\no.environ.get('X')\n",
    ],
)
def test_the_guard_sees_every_way_of_reading_the_environment(source: str) -> None:
    assert reads_the_environment(source)


@pytest.mark.parametrize(
    "source",
    [
        '"""Only config.py reads os.environ."""\n',
        "import os\nos.path.join('a')\n",
        "environ = {}\n",
    ],
)
def test_the_guard_ignores_prose_and_lookalikes(source: str) -> None:
    assert not reads_the_environment(source)


def test_no_module_but_config_reads_the_environment() -> None:
    modules = sorted(PACKAGE.rglob("*.py"))
    assert READER in modules

    readers = [
        path.relative_to(PACKAGE).as_posix()
        for path in modules
        if path != READER and reads_the_environment(path.read_text(encoding="utf-8"))
    ]

    assert readers == []


def test_nothing_set_gives_the_defaults(tmp_path: Path) -> None:
    settings = config.load({"HOME": str(tmp_path)})

    assert settings.recipe_dirs == (
        Path("recipes"),
        Path("/usr/share/doskeep/recipes"),
    )
    assert settings.profile_dir == Path("/usr/share/doskeep/profiles")
    assert settings.games_dir == Path("/usr/share/doskeep/games")
    assert settings.base_conf == Path("/usr/share/doskeep/base.conf")
    assert settings.dosbox == "dosbox"
    assert settings.log_level == logging.WARNING
    assert settings.data_home == tmp_path / ".local/share"
    assert settings.config_home == tmp_path / ".config"


def test_the_process_environment_is_read_when_none_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOSKEEP_DOSBOX", "/opt/dosbox")

    settings = config.load()

    assert settings.dosbox == "/opt/dosbox"
    assert settings.environment["DOSKEEP_DOSBOX"] == "/opt/dosbox"
    assert str(tmp_path) in settings.environment["HOME"]


def test_each_simple_setting_is_read(tmp_path: Path) -> None:
    settings = config.load(
        {
            "DOSKEEP_GAMES_DIR": str(tmp_path / "games"),
            "DOSKEEP_BASE_CONF": " ~/base.conf ",
            "DOSKEEP_DOSBOX": "dosbox-staging",
            "XDG_DATA_HOME": "/data",
            "XDG_CONFIG_HOME": "/conf",
        }
    )

    assert settings.games_dir == tmp_path / "games"
    assert settings.base_conf == Path("~/base.conf").expanduser()
    assert settings.base_conf_is_set
    assert settings.dosbox == "dosbox-staging"
    assert settings.drive_c("dune") == Path("/data/doskeep/dune/c")
    assert settings.user_conf("dune") == Path("/conf/doskeep/dune.conf")


def test_a_relative_xdg_directory_is_ignored(tmp_path: Path) -> None:
    settings = config.load({"HOME": str(tmp_path), "XDG_DATA_HOME": "relative"})

    assert settings.data_home == tmp_path / ".local/share"


@pytest.mark.parametrize(
    ("value", "level"),
    [
        ("debug", logging.DEBUG),
        ("INFO", logging.INFO),
        (" warning ", logging.WARNING),
        ("error", logging.ERROR),
        ("", logging.WARNING),
    ],
)
def test_the_log_level_is_read(value: str, level: int) -> None:
    assert config.load({"DOSKEEP_LOG_LEVEL": value}).log_level == level


@pytest.mark.parametrize("value", ["verbose", "critical", "10"])
def test_a_bad_log_level_names_the_variable(value: str) -> None:
    with pytest.raises(ConfigError, match=r"DOSKEEP_LOG_LEVEL is .*debug, info"):
        _ = config.load({"DOSKEEP_LOG_LEVEL": value})


def test_recipe_dirs_come_first_and_keep_the_packaged_ones(tmp_path: Path) -> None:
    mine, theirs = tmp_path / "mine", tmp_path / "theirs"
    mine.mkdir()
    theirs.mkdir()

    settings = config.load({"DOSKEEP_RECIPE_DIR": f" {mine} :{theirs}:"})

    assert settings.recipe_dirs == (mine, theirs, *config.DEFAULT_RECIPE_DIRS)


@pytest.mark.parametrize("entry", ["missing", "file.yaml"])
def test_a_recipe_dir_that_is_not_a_directory_is_refused(
    tmp_path: Path, entry: str
) -> None:
    _ = (tmp_path / "file.yaml").write_text("", encoding="utf-8")
    good = tmp_path / "good"
    good.mkdir()

    with pytest.raises(ConfigError, match=rf"DOSKEEP_RECIPE_DIR names '.*{entry}'"):
        _ = config.load({"DOSKEEP_RECIPE_DIR": f"{good}:{tmp_path / entry}"})


def test_a_recipe_dir_of_separators_only_is_refused() -> None:
    with pytest.raises(ConfigError, match="names no directory"):
        _ = config.load({"DOSKEEP_RECIPE_DIR": ":::"})


def test_a_blank_recipe_dir_is_unset() -> None:
    assert config.load({"DOSKEEP_RECIPE_DIR": "  "}).recipe_dirs == (
        config.DEFAULT_RECIPE_DIRS
    )


def test_one_directory_under_two_spellings_is_searched_once(tmp_path: Path) -> None:
    (tmp_path / "recipes").mkdir()

    settings = config.load({"DOSKEEP_RECIPE_DIR": str(tmp_path / "recipes")})

    assert settings.recipe_dirs == (
        tmp_path / "recipes",
        Path("/usr/share/doskeep/recipes"),
    )


def test_the_profile_dir_setting_replaces_the_search(tmp_path: Path) -> None:
    (tmp_path / "data/profiles").mkdir(parents=True)
    mine = tmp_path / "mine"
    mine.mkdir()

    assert config.load({}).profile_dir == Path("data/profiles")
    assert config.load({"DOSKEEP_PROFILE_DIR": f" {mine} "}).profile_dir == mine


def test_a_profile_dir_that_is_not_a_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="DOSKEEP_PROFILE_DIR names"):
        _ = config.load({"DOSKEEP_PROFILE_DIR": str(tmp_path / "missing")})


def test_validate_checks_a_checkouts_base_conf_unless_one_is_set(
    tmp_path: Path,
) -> None:
    (tmp_path / "data").mkdir()
    _ = (tmp_path / "data/base.conf").write_text("[sdl]\n", encoding="utf-8")

    unset = config.load({})
    chosen = config.load({"DOSKEEP_BASE_CONF": str(tmp_path / "nowhere.conf")})

    assert unset.validated_base_conf() == Path("data/base.conf")
    assert unset.base_conf == Path("/usr/share/doskeep/base.conf")
    assert chosen.validated_base_conf() == tmp_path / "nowhere.conf"


def test_drive_c_reads_only_the_data_home(tmp_path: Path) -> None:
    environ = {
        "HOME": str(tmp_path),
        "DOSKEEP_RECIPE_DIR": str(tmp_path / "typo"),
        "DOSKEEP_LOG_LEVEL": "loud",
    }

    assert config.drive_c("dune", environ) == tmp_path / ".local/share/doskeep/dune/c"
    with pytest.raises(ConfigError):
        _ = config.load(environ)


def test_drive_c_follows_xdg_data_home_as_the_settings_do(tmp_path: Path) -> None:
    environ = {"HOME": str(tmp_path), "XDG_DATA_HOME": "/data"}

    assert config.drive_c("dune", environ) == config.load(environ).drive_c("dune")
    assert config.drive_c("dune", environ) == Path("/data/doskeep/dune/c")


def test_the_probe_environment_forces_a_headless_video_driver() -> None:
    settings = config.load({"SDL_VIDEODRIVER": "x11", "LANG": "C"})

    assert settings.probe_environment() == {
        "SDL_VIDEODRIVER": "offscreen",
        "LANG": "C",
    }
    assert settings.environment["SDL_VIDEODRIVER"] == "x11"


def no_git(_key: str) -> str:
    return ""


def test_the_debian_variables_name_the_packager() -> None:
    settings = config.load(
        {"DEBFULLNAME": "Ada", "DEBEMAIL": "ada@example.com", "NAME": "N", "EMAIL": "e"}
    )

    assert config.packager(settings, no_git) == "Ada <ada@example.com>"


def test_name_and_email_come_next() -> None:
    settings = config.load({"NAME": "Bob", "EMAIL": "bob@example.com"})

    assert config.packager(settings, no_git) == "Bob <bob@example.com>"


def test_git_fills_in_what_the_environment_leaves_out() -> None:
    answers = {"user.name": "Git Person", "user.email": "git@example.com"}
    settings = config.load({"DEBFULLNAME": "Ada"})

    def git(key: str) -> str:
        return answers.get(key, "")

    assert config.packager(settings, git) == "Ada <git@example.com>"


def test_an_unidentified_machine_gets_the_placeholder() -> None:
    assert config.packager(config.load({"NAME": "Ada"}), no_git) == (
        "doskeep <doskeep@localhost>"
    )


def test_an_identity_with_a_line_break_is_refused() -> None:
    with pytest.raises(ConfigError, match="DEBFULLNAME holds a control character"):
        _ = config.load({"DEBFULLNAME": "Ada\nPackager: x"})


def test_git_failing_is_an_empty_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "/nonexistent")

    assert config.git_config("user.name") == ""


def test_git_output_that_is_not_utf8_is_read_with_replacements(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git = tmp_path / "bin/git"
    git.parent.mkdir()
    _ = git.write_text("#!/bin/sh\nprintf 'Ad\\377a\\n'\n", encoding="utf-8")
    git.chmod(0o755)
    monkeypatch.setenv("PATH", str(git.parent))

    assert config.git_config("user.name") == "Ad\ufffda"


@pytest.mark.parametrize(
    "name",
    [
        "DOSKEEP_GAMES_DIR",
        "DOSKEEP_BASE_CONF",
        "DOSKEEP_RECIPE_DIR",
        "DOSKEEP_PROFILE_DIR",
    ],
)
def test_a_tilde_naming_no_user_is_refused_naming_the_variable(name: str) -> None:
    with pytest.raises(ConfigError, match=rf"^{name} names '~doskeep-no-such-user/x'"):
        _ = config.load({name: "~doskeep-no-such-user/x"})


def test_no_home_at_all_is_refused_naming_home(
    monkeypatch: pytest.MonkeyPatch, no_home: Callable[[], Path]
) -> None:
    monkeypatch.setattr(Path, "home", staticmethod(no_home))

    with pytest.raises(ConfigError, match=r"^HOME is not set"):
        _ = config.load({})
    with pytest.raises(ConfigError, match=r"^HOME is not set"):
        _ = config.drive_c("demo", {})
