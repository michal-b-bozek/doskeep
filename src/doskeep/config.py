# SPDX-License-Identifier: MIT
"""Settings, read from the environment once into a frozen object.

This is the only module that reads the environment. The two adapters call
`load` before doing anything else; a bad value fails here, naming the
variable, before any side effect. Every other module takes values.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
import os
from pathlib import Path
import re
import subprocess
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

SHARE: Final = Path("/usr/share/doskeep")
# A checkout's own directories come before the installed ones, so a working
# tree's recipes and profiles are used without installing anything.
DEFAULT_RECIPE_DIRS: Final = (Path("recipes"), SHARE / "recipes")
DEFAULT_PROFILE_DIRS: Final = (Path("data/profiles"), SHARE / "profiles")
DEFAULT_GAMES_DIR: Final = SHARE / "games"
DEFAULT_BASE_CONF: Final = SHARE / "base.conf"
CHECKOUT_BASE_CONF: Final = Path("data/base.conf")
DEFAULT_DOSBOX: Final = "dosbox"
LOG_LEVELS: Final[Mapping[str, int]] = MappingProxyType(
    {
        "debug": logging.DEBUG,
        "info": logging.INFO,
        "warning": logging.WARNING,
        "error": logging.ERROR,
    }
)
DEFAULT_LOG_LEVEL: Final = "warning"
# Used when nothing names who is building: visibly not a real address.
FALLBACK_PACKAGER: Final = "doskeep <doskeep@localhost>"
# Narrower than recipe.CONTROL_RE: a packager identity goes only into the
# header lines of a spec or a control file, which only ASCII controls break.
CONTROL_RE: Final = re.compile(r"[\x00-\x1f\x7f]")


class ConfigError(Exception):
    """A setting holds a value doskeep cannot act on; the message names it."""


@dataclass(frozen=True, kw_only=True)
class Settings:
    """Everything doskeep takes from the environment, read once."""

    recipe_dirs: tuple[Path, ...] = DEFAULT_RECIPE_DIRS
    profile_dir: Path = DEFAULT_PROFILE_DIRS[-1]
    games_dir: Path = DEFAULT_GAMES_DIR
    base_conf: Path = DEFAULT_BASE_CONF
    base_conf_is_set: bool = False
    dosbox: str = DEFAULT_DOSBOX
    log_level: int = logging.WARNING
    data_home: Path = Path("~/.local/share")
    config_home: Path = Path("~/.config")
    packager_name: str = ""
    packager_email: str = ""
    environment: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))

    def drive_c(self, game_id: str) -> Path:
        """Return the player's writable C: drive for one game."""
        return drive_c_under(self.data_home, game_id)

    def user_conf(self, game_id: str) -> Path:
        """Return the player's own DOSBox settings file for one game."""
        return self.config_home / "doskeep" / f"{game_id}.conf"

    def validated_base_conf(self) -> Path:
        """Return the base config `doskeep validate` checks.

        The setting wins outright; otherwise a checkout's `data/base.conf`
        comes before the installed one. The launcher never looks in the
        working directory: it uses `base_conf`.
        """
        if not self.base_conf_is_set and CHECKOUT_BASE_CONF.is_file():
            return CHECKOUT_BASE_CONF
        return self.base_conf

    def probe_environment(self) -> dict[str, str]:
        """Return the environment for a DOSBox run that only reads a config.

        `SDL_VIDEODRIVER=offscreen` keeps DOSBox from opening a window, and
        lets it reach the display, render and CPU checks a headless run
        without a video driver aborts before.
        """
        return {**self.environment, "SDL_VIDEODRIVER": "offscreen"}


def drive_c_under(data_home: Path, game_id: str) -> Path:
    """Return the writable C: drive of one game under an XDG data directory."""
    return data_home / "doskeep" / game_id / "c"


def drive_c(game_id: str, environ: Mapping[str, str] | None = None) -> Path:
    """Return one game's writable C: drive, reading only `HOME` and `XDG_DATA_HOME`.

    `doskeep-run --where` needs nothing else, so a bad value in any other
    setting does not stop it.

    Args:
        game_id: The game's id.
        environ: The environment to read; the process environment if None.
    """
    env = os.environ if environ is None else environ
    return drive_c_under(_data_home(env), game_id)


def _data_home(env: Mapping[str, str]) -> Path:
    home = _home(env)
    return _xdg(env, "XDG_DATA_HOME", home / ".local/share")


def load(environ: Mapping[str, str] | None = None) -> Settings:
    """Read the settings from the environment.

    Args:
        environ: The environment to read; the process environment if None.

    Returns:
        The settings.

    Raises:
        ConfigError: a variable holds a value doskeep cannot use.
    """
    env = dict(os.environ if environ is None else environ)
    home = _home(env)
    base_conf = _value(env, "DOSKEEP_BASE_CONF")
    name = _identity(env, "DEBFULLNAME") or _identity(env, "NAME")
    email = _identity(env, "DEBEMAIL") or _identity(env, "EMAIL")
    return Settings(
        recipe_dirs=_recipe_dirs(env),
        profile_dir=_profile_dir(env),
        games_dir=_path(env, "DOSKEEP_GAMES_DIR") or DEFAULT_GAMES_DIR,
        base_conf=_path(env, "DOSKEEP_BASE_CONF") or DEFAULT_BASE_CONF,
        base_conf_is_set=bool(base_conf),
        dosbox=_value(env, "DOSKEEP_DOSBOX") or DEFAULT_DOSBOX,
        log_level=_log_level(env),
        data_home=_data_home(env),
        config_home=_xdg(env, "XDG_CONFIG_HOME", home / ".config"),
        packager_name=name,
        packager_email=email,
        environment=MappingProxyType(env),
    )


def _home(env: Mapping[str, str]) -> Path:
    """Return the home directory: `HOME`, or the user's passwd entry."""
    if env.get("HOME"):
        return Path(env["HOME"])
    try:
        return Path.home()
    except RuntimeError:
        raise ConfigError(
            "HOME is not set and this user has no home directory to use instead"
        ) from None


def _expand(value: str, name: str) -> Path:
    """Return a path from a setting, with a leading `~` expanded."""
    try:
        return Path(value).expanduser()
    except RuntimeError:
        raise ConfigError(
            f"{name} names {value!r}, whose ~ cannot be expanded"
        ) from None


def _value(env: Mapping[str, str], name: str) -> str:
    return env.get(name, "").strip()


def _path(env: Mapping[str, str], name: str) -> Path | None:
    value = _value(env, name)
    return _expand(value, name) if value else None


def _xdg(env: Mapping[str, str], name: str, default: Path) -> Path:
    # The XDG specification says a relative path is invalid and is ignored.
    value = _value(env, name)
    return Path(value) if value and Path(value).is_absolute() else default


def _identity(env: Mapping[str, str], name: str) -> str:
    value = _value(env, name)
    if CONTROL_RE.search(value):
        raise ConfigError(f"{name} holds a control character; give it one line")
    return value


def requested_log_level(environ: Mapping[str, str] | None = None) -> int | None:
    """Return the level DOSKEEP_LOG_LEVEL asks for, or None if unset or bad.

    For reporting an error that came before the settings were read, so it
    never raises.
    """
    env = os.environ if environ is None else environ
    return LOG_LEVELS.get(_value(env, "DOSKEEP_LOG_LEVEL").lower())


def _log_level(env: Mapping[str, str]) -> int:
    value = _value(env, "DOSKEEP_LOG_LEVEL").lower() or DEFAULT_LOG_LEVEL
    if value not in LOG_LEVELS:
        raise ConfigError(
            f"DOSKEEP_LOG_LEVEL is {value!r}; use one of {', '.join(LOG_LEVELS)}"
        )
    return LOG_LEVELS[value]


def _recipe_dirs(env: Mapping[str, str]) -> tuple[Path, ...]:
    """Return the recipe directories, the setting's before the packaged ones.

    Every directory the setting names must exist: a mistyped path fails
    rather than quietly leaving only the packaged recipes.
    """
    value = _value(env, "DOSKEEP_RECIPE_DIR")
    if not value:
        return DEFAULT_RECIPE_DIRS
    extra: list[Path] = []
    for part in value.split(os.pathsep):
        entry = part.strip()
        if not entry:
            continue
        directory = _expand(entry, "DOSKEEP_RECIPE_DIR")
        if not directory.is_dir():
            raise ConfigError(
                f"DOSKEEP_RECIPE_DIR names {entry!r}, which is not a directory"
            )
        extra.append(directory)
    if not extra:
        raise ConfigError(f"DOSKEEP_RECIPE_DIR is {value!r}, which names no directory")
    # The same directory under two spellings is searched once, first place kept.
    seen: set[Path] = set()
    ordered: list[Path] = []
    for directory in (*extra, *DEFAULT_RECIPE_DIRS):
        key = directory.resolve()
        if key not in seen:
            seen.add(key)
            ordered.append(directory)
    return tuple(ordered)


def _profile_dir(env: Mapping[str, str]) -> Path:
    """Return the one profile directory: the setting's, or the first that exists."""
    value = _value(env, "DOSKEEP_PROFILE_DIR")
    if value:
        directory = _expand(value, "DOSKEEP_PROFILE_DIR")
        if not directory.is_dir():
            raise ConfigError(
                f"DOSKEEP_PROFILE_DIR names {value!r}, which is not a directory"
            )
        return directory
    for directory in DEFAULT_PROFILE_DIRS:
        if directory.is_dir():
            return directory
    return DEFAULT_PROFILE_DIRS[-1]


def git_config(key: str) -> str:
    """Return one git configuration value, or "" when git cannot answer."""
    try:
        found = subprocess.run(  # noqa: S603  # fixed argv; git comes from PATH
            ["git", "config", "--get", key],  # noqa: S607
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    value = found.stdout.strip() if found.returncode == 0 else ""
    return "" if CONTROL_RE.search(value) else value


def packager(settings: Settings, git: Callable[[str], str] = git_config) -> str:
    """Return who is building, as `Name <email>`, for a game package.

    `DEBFULLNAME` and `DEBEMAIL` first, then `NAME` and `EMAIL`, then git's
    identity for whichever half is still missing, then a placeholder.
    """
    name = settings.packager_name or git("user.name")
    email = settings.packager_email or git("user.email")
    if name and email:
        return f"{name} <{email}>"
    return FALLBACK_PACKAGER
