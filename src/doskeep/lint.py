# SPDX-License-Identifier: MIT
"""Check a DOSBox config with the installed DOSBox, for `doskeep validate`.

DOSBox is run headless over the config and its complaints are read back:
unknown settings and sections, rejected values, renamed settings, and a
run that stopped early. Faults readable from the text alone are found
without DOSBox. A complaint about a composed config names the profile or
recipe block its line came from, using the labels `doskeep.builder` writes.
A recipe's own icon is checked too, through `builder.recipe_icon_problem`.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import TYPE_CHECKING, Final

from doskeep.builder import (
    NO_OVERRIDES,
    OWN_MARKER,
    OWN_SETTINGS,
    PROFILE_MARKER,
    BuildError,
    compose_dosbox_conf,
    recipe_icon_problem,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from doskeep.recipe import Recipe

logger = logging.getLogger(__name__)

# A setting no DOSBox has, to check that DOSBox answers at all.
PROBE_KEY: Final = "doskeep_probe_not_a_setting"
LIVENESS_SECTION: Final = "cpu"
# DOSBox runs the lines under [autoexec] rather than parsing them.
UNPROBEABLE_SECTIONS: Final = frozenset({"autoexec"})
SECTION_RE: Final = re.compile(r"^[ \t]*\[([A-Za-z0-9_]+)\]", re.MULTILINE)
COMMENT_MARKERS: Final = ("#", "%")
TRAILING_COMMENT_RE: Final = re.compile(
    r"\s(?:" + "|".join(re.escape(marker) for marker in COMMENT_MARKERS) + ")"
)
INVALID_OPTION_RE: Final = re.compile(r"CONFIG: Invalid option '([^']*)'")
DEPRECATED_OPTION_RE: Final = re.compile(r"CONFIG: Deprecated option '([^']*)'")
DEPRECATED_VALUE_RE: Final = re.compile(
    r"CONFIG: Setting '([^']*)' is deprecated(?:.*alternate: '([^']*)')?"
)
INVALID_VALUE_RE: Final = re.compile(
    r"\b[A-Z][A-Z0-9_]*: Invalid '([^']*)' setting: '([^']*)'"
)
FELL_BACK_TO_RE: Final = re.compile(r"using '([^']*)'")
MISSING_SHADER_RE: Final = re.compile(r"RENDER: Shader file '([^']*)' not found")
ABORT_RE: Final = re.compile(r"ABORT: (.+)$", re.MULTILINE)
# Laid before the config under test, so a headless run reaches the end of
# start-up instead of aborting at the mouse.
NOMOUSE_CONF: Final = "[mouse]\nmouse_capture = nomouse\n"
LEGACY_CYCLES: Final = "cycles"
MODERN_SPEED: Final = "cpu_cycles"
# The speed settings that replace `cycles`, named when a legacy value has no
# equivalent.
SPEED_SETTINGS: Final = ("cpu_cycles", "cpu_cycles_protected")
# `cycles = fixed N`, or a bare `cycles = N`: a fixed speed of N cycles.
FIXED_CYCLES_RE: Final = re.compile(r"(?:fixed\s+)?(\d+)", re.IGNORECASE)
# The parts of a legacy `cycles = max ...` or `cycles = auto ...` value.
PERCENT_RE: Final = re.compile(r"(\d+)%")
NUMBER_RE: Final = re.compile(r"\d+")
# What legacy `auto` runs real mode at when it names no number.
REAL_MODE_DEFAULT_CYCLES: Final = "3000"
PROBE_TIMEOUT: Final = 60


class DosboxUnavailableError(BuildError):
    """DOSBox could not be asked, so the settings are unchecked, not clean."""


@dataclass(frozen=True)
class Deprecation:
    """A setting, or a value, this DOSBox has renamed."""

    setting: str
    alternate: str = ""


@dataclass(frozen=True)
class ConfigReport:
    """What DOSBox said about one config."""

    problems: tuple[str, ...]
    deprecated: tuple[Deprecation, ...]
    # Why DOSBox stopped before reading everything; empty when it did not.
    incomplete: str = ""


@dataclass(frozen=True)
class ConfLine:
    """One line of a composed config, with its part and section."""

    label: str
    section: str
    text: str

    @property
    def key(self) -> str:
        """The setting's key, folded, or "" for a line that sets nothing."""
        if "=" not in self.text or self.text.startswith(COMMENT_MARKERS):
            return ""
        return self.text.split("=", 1)[0].strip().lower()

    @property
    def assignment(self) -> str:
        """The line as `key=value`, folded, for comparing two spellings."""
        key, _, value = self.text.partition("=")
        return f"{key.strip()}={value.strip()}".lower()


def scan(conf_text: str) -> list[ConfLine]:
    """Split a composed config into lines, each with its part and section.

    A section carries on across parts, as DOSBox reads them, and a label is
    the profile or own-settings marker the line falls under.
    """
    label = ""
    section = ""
    lines: list[ConfLine] = []
    for raw in conf_text.splitlines():
        text = raw.strip()
        if text.startswith(PROFILE_MARKER):
            label = (
                "profile "
                + text.removeprefix(PROFILE_MARKER).removesuffix("---").strip()
            )
            continue
        if text == OWN_MARKER:
            label = OWN_SETTINGS
            continue
        header = SECTION_RE.match(raw)
        if header is not None:
            section = header.group(1).lower()
        lines.append(ConfLine(label=label, section=section, text=text))
    return lines


def sources(conf_text: str, setting: str) -> list[str]:
    """Name every part of a composed config that assigns a setting.

    `setting` is a key, or a `key = value` assignment; an assignment matches
    exactly when it can, and by its key otherwise. Only DOSBox knows which
    copy it complained about, so every place is named.
    """
    probe = ConfLine("", "", setting.strip())
    key = setting.split("=", 1)[0].strip().lower()
    lines = [line for line in scan(conf_text) if line.key == key]
    if "=" in setting:
        exact = [line for line in lines if line.assignment == probe.assignment]
        lines = exact or lines
    return list(dict.fromkeys(line.label or OWN_SETTINGS for line in lines))


def in_any(found: Sequence[str]) -> str:
    """Render the places a setting came from as a suffix for a message.

    The game's own settings alone render as nothing, since the message
    already names the game.
    """
    if not found or tuple(found) == (OWN_SETTINGS,):
        return ""
    return f" (in {' or '.join(found)})"


def _in(label: str) -> str:
    return in_any([label]) if label else ""


def static_problems(conf_text: str) -> list[str]:
    """Return the faults readable from the config text alone, without DOSBox.

    A setting above every section header, a header with settings on its own
    line, and a `cycles` under [cpu], which DOSBox has deprecated and which
    switches off every `cpu_cycles` and `cpu_cycles_protected`.
    """
    lines = scan(conf_text)
    found = [
        f"{line.text!r}{_in(line.label)} is written before any [section] "
        + "header, so DOSBox drops it"
        for line in lines
        if not line.section
        and line.text
        and not line.text.startswith((*COMMENT_MARKERS, "["))
    ]
    for line in lines:
        header = SECTION_RE.match(line.text)
        rest = line.text[header.end() :].strip() if header else ""
        if rest and not rest.startswith(COMMENT_MARKERS) and "=" in rest:
            found.append(
                f"{line.text!r}{_in(line.label)} puts settings on the header line, "
                + "where DOSBox ignores them"
            )
    found += _legacy_cycles(lines)
    return list(dict.fromkeys(found))


def _legacy_cycles(lines: Sequence[ConfLine]) -> list[str]:
    """Name each `cycles` line under [cpu], and what to write instead.

    DOSBox Staging 0.82 still reads `cycles` but warns that it will go, and
    while any layer sets it, DOSBox ignores `cpu_cycles` and
    `cpu_cycles_protected`. Where `cpu_cycles` is already set, removing the
    `cycles` line is the fix; otherwise the line's own value says what to
    write, leaving out a setting that is already set.
    """
    cpu = [line for line in lines if line.section == "cpu"]
    modern = [line for line in cpu if line.key in SPEED_SETTINGS]
    hidden = _and(f"{line.text!r}{_in(line.label)}" for line in modern)
    already = frozenset(line.key for line in modern)
    speed_set = MODERN_SPEED in already
    found: list[str] = []
    for line in cpu:
        if line.key != LEGACY_CYCLES:
            continue
        message = f"{line.text!r}{_in(line.label)} uses {LEGACY_CYCLES!r}, which "
        if modern:
            message += f"DOSBox has deprecated and which makes it ignore {hidden}; "
        else:
            message += "DOSBox has deprecated; "
        if speed_set:
            message += f"remove the {LEGACY_CYCLES!r} line"
        else:
            message += _instead(line, already)
        found.append(message)
    return found


def _and(items: Iterable[str]) -> str:
    """Join items as English does: `a`, `a and b`, `a, b and c`."""
    listed = list(items)
    if len(listed) < 2:  # noqa: PLR2004  # one item needs no joining
        return "".join(listed)
    return ", ".join(listed[:-1]) + " and " + listed[-1]


def _instead(line: ConfLine, already: frozenset[str]) -> str:
    """Say what replaces one `cycles` line, as DOSBox Staging 0.82 reads it.

    A fixed speed is the same `cpu_cycles` in both CPU modes. `max` runs
    both modes as fast as the host allows, and `max limit N` caps that at N,
    which `cpu_throttle` does for a fixed `cpu_cycles`; the new settings
    have no percentage of the host. `auto` runs real mode at its number, or
    3000, and protected mode at `max`. A zero, which DOSBox does not take
    as a speed, a limit or a share, has no equivalent. A setting in
    `already` is never suggested again.
    """
    value = _value(line)
    fixed = FIXED_CYCLES_RE.fullmatch(value)
    words = value.lower().split()
    if fixed is not None:
        settings = _speed(fixed.group(1), "auto")
    elif words and words[0] == "max":
        settings = _instead_of_max(words[1:])
    elif words and words[0] == "auto":
        settings = _instead_of_auto(words[1:])
    else:
        settings = None
    if settings is None:
        missing = _and(repr(key) for key in SPEED_SETTINGS if key not in already)
        return (
            f"remove the {LEGACY_CYCLES!r} line, or set {missing} to the speed "
            + "the game needs"
        )
    wanted, note = settings
    return _write(
        *(f"{key} = {setting}" for key, setting in wanted if key not in already),
        note=note,
    )


type _Setting = tuple[str, str]
type _Settings = tuple[tuple[_Setting, ...], str]


def _speed(
    cycles: str, protected: str, *extra: _Setting, note: str = ""
) -> _Settings | None:
    """Pair a speed with its protected-mode speed; a zero speed yields None."""
    if cycles.isdigit() and int(cycles) == 0:
        return None
    settings = (("cpu_cycles", cycles), ("cpu_cycles_protected", protected))
    return (*settings, *extra), note


def _write(*settings: str, note: str = "") -> str:
    return f"write {_and(repr(setting) for setting in settings)} instead{note}"


def _instead_of_max(words: Sequence[str]) -> _Settings | None:
    percent = "100"
    limit = ""
    rest = iter(words)
    for word in rest:
        share = PERCENT_RE.fullmatch(word)
        if share is not None:
            percent = share.group(1)
        elif word == "limit":
            limit = next(rest, "")
            if not NUMBER_RE.fullmatch(limit):
                return None
        else:
            return None
    if int(percent) == 0:
        return None
    note = "" if percent == "100" else " (cpu_cycles has no percentage)"
    if limit:
        return _speed(limit, "auto", ("cpu_throttle", "true"), note=note)
    return _speed("max", "auto", note=note)


def _instead_of_auto(words: Sequence[str]) -> _Settings | None:
    speed = REAL_MODE_DEFAULT_CYCLES
    for word in words:
        if NUMBER_RE.fullmatch(word):
            speed = word
        elif word not in {"max", "100%"}:
            # A percentage or a limit for protected mode has no new setting.
            return None
    return _speed(speed, "max")


def _value(line: ConfLine) -> str:
    # A comment marker after a space ends the value; `max 90%` keeps its `%`.
    value = line.text.split("=", 1)[1]
    return TRAILING_COMMENT_RE.split(value, maxsplit=1)[0].strip()


class DosboxProbe:
    """Runs configs past one DOSBox, remembering which sections it knows."""

    def __init__(self, dosbox: str, env: Mapping[str, str] | None = None) -> None:
        self.dosbox = dosbox
        self.env = None if env is None else dict(env)
        self._sections: dict[str, bool] = {}

    def run(self, conf_text: str) -> tuple[str, int]:
        """Run DOSBox over a config; return what it said and its exit status.

        Raises:
            DosboxUnavailableError: DOSBox is missing, failed to start or hung.
        """
        if shutil.which(self.dosbox) is None:
            raise DosboxUnavailableError(f"{self.dosbox!r} is not on PATH")
        try:
            with tempfile.TemporaryDirectory(prefix="doskeep-probe-") as scratch:
                nomouse = Path(scratch) / "nomouse.conf"
                conf = Path(scratch) / "probed.conf"
                _ = nomouse.write_text(NOMOUSE_CONF, encoding="utf-8")
                _ = conf.write_text(conf_text, encoding="utf-8")
                argv = [self.dosbox, "--noprimaryconf", "--nolocalconf"]
                argv += ["--conf", str(nomouse), "--conf", str(conf), "--exit"]
                result = subprocess.run(  # noqa: S603  # the configured DOSBox
                    argv,
                    capture_output=True,
                    text=True,
                    errors="replace",
                    timeout=PROBE_TIMEOUT,
                    check=False,
                    env=self.env,
                )
        except subprocess.TimeoutExpired:
            raise DosboxUnavailableError(
                f"{self.dosbox!r} timed out reading the config"
            ) from None
        except OSError as exc:
            # Starting DOSBox, or writing the configs it is given to read.
            raise DosboxUnavailableError(f"cannot run {self.dosbox!r}: {exc}") from None
        return result.stdout + result.stderr, result.returncode

    def section_known(self, name: str) -> bool:
        """Tell whether DOSBox treats `[name]` as one of its sections."""
        folded = name.lower()
        if folded not in self._sections:
            output, _ = self.run(f"[{folded}]\n{PROBE_KEY} = 1\n")
            named = _first_groups(INVALID_OPTION_RE, output)
            self._sections[folded] = PROBE_KEY in named
        return self._sections[folded]


def _first_groups(pattern: re.Pattern[str], text: str) -> list[str]:
    return [str(match.group(1)) for match in pattern.finditer(text)]


def lint_dosbox_conf(conf_text: str, probe: DosboxProbe) -> ConfigReport:
    """Ask the installed DOSBox about every setting and section in a config.

    Silence is confirmed before it is believed: when DOSBox names no unknown
    setting, it must still name a deliberately unknown one, or its silence
    proves nothing.

    Raises:
        DosboxUnavailableError: DOSBox could not be asked.
    """
    output, status = probe.run(conf_text)
    bad = _first_groups(INVALID_OPTION_RE, output)
    if not bad and not probe.section_known(LIVENESS_SECTION):
        raise DosboxUnavailableError(
            f"{probe.dosbox!r} said nothing about a deliberately unknown setting, "
            + "so it is not a DOSBox that answers; its silence proves nothing"
        )
    problems = [
        f"unknown setting {key!r}{in_any(sources(conf_text, key))}" for key in bad
    ]
    problems += _invalid_values(output, conf_text)
    problems += [
        f"unknown section header '[{name}]': DOSBox does not switch sections "
        + "here, so the settings under it join the section above (and are "
        + "dropped when there is none)"
        for name in sorted({m.lower() for m in _first_groups(SECTION_RE, conf_text)})
        if name not in UNPROBEABLE_SECTIONS and not probe.section_known(name)
    ]
    problems += static_problems(conf_text)
    deprecated = [
        Deprecation(name) for name in _first_groups(DEPRECATED_OPTION_RE, output)
    ]
    deprecated += [
        Deprecation(match.group(1).strip(), (match.group(2) or "").strip())
        for match in DEPRECATED_VALUE_RE.finditer(output)
    ]
    return ConfigReport(
        problems=tuple(dict.fromkeys(problems)),
        deprecated=tuple(dict.fromkeys(deprecated)),
        incomplete=_stopped_early(output, status),
    )


def _invalid_values(output: str, conf_text: str) -> list[str]:
    found: list[str] = []
    shaders: set[str] = set()
    for line in output.splitlines():
        shader = MISSING_SHADER_RE.search(line)
        if shader is not None:
            # DOSBox says this several times for one line; say it once.
            if shader.group(1) not in shaders:
                shaders.add(shader.group(1))
                found.append(
                    f"DOSBox has no shader called {shader.group(1)!r}; `glshader` "
                    + "names one it ships or a file you installed"
                )
            continue
        match = INVALID_VALUE_RE.search(line)
        if match is None:
            continue
        key, value = match.group(1), match.group(2)
        fallback = FELL_BACK_TO_RE.search(line)
        used = f"; it used {fallback.group(1)!r} instead" if fallback else ""
        found.append(
            f"DOSBox will not accept {value!r} for {key!r}{used}"
            + _where_from(conf_text, key, value)
        )
    return found


def _where_from(conf_text: str, key: str, value: str) -> str:
    """Say where a rejected value came from.

    DOSBox sometimes names a field inside another setting's value, such as
    `type` for `cycles = fixd 20000`; then the lines holding the value are
    named instead, when they all set the same thing.
    """
    assigned = sources(conf_text, key)
    if assigned:
        return in_any(assigned)
    culprits = [
        line
        for line in scan(conf_text)
        if line.key and value and value.lower() in line.text.split("=", 1)[1].lower()
    ]
    if not culprits or len({line.key for line in culprits}) > 1:
        return f" (DOSBox named {key!r}, which nothing here sets)"
    quoted = " or ".join(dict.fromkeys(repr(line.text) for line in culprits))
    labels = list(dict.fromkeys(line.label or OWN_SETTINGS for line in culprits))
    return f": the line it came from is {quoted}{in_any(labels)}"


def _stopped_early(output: str, status: int) -> str:
    """Say why DOSBox stopped before reading everything, or "" if it did not.

    DOSBox exits 0 however much it complains, and non-zero only when it
    gives up, which it explains on an `ABORT:` line.
    """
    if status == 0:
        return ""
    said = ABORT_RE.search(output)
    if said is not None:
        why = said.group(1).strip()
    elif status < 0:
        why = f"it was killed by signal {-status}"
    else:
        why = f"it exited with status {status}"
    return f"DOSBox stopped before it had read everything: {why}"


# ---------------------------------------------------------------------------
# Checking configs for `doskeep validate`
# ---------------------------------------------------------------------------

UNCHECKED: Final = "  (DOSBox settings unchecked)"
PARTLY_CHECKED: Final = "  (checked only as far as DOSBox got)"


@dataclass(frozen=True)
class Verdict:
    """What checking one config found."""

    problems: tuple[str, ...] = ()
    # Said beside a clean result that DOSBox could not fully confirm.
    note: str = ""


def check_conf(subject: str, conf: str, probe: DosboxProbe) -> Verdict:
    """Check one config with DOSBox, warning about what it could not settle.

    When DOSBox cannot be asked, the text checks still run. Renamed settings
    are warnings, since they still work. `subject` names the config in the
    warnings.
    """
    try:
        report = lint_dosbox_conf(conf, probe)
    except DosboxUnavailableError as exc:
        logger.warning("%s: DOSBox settings unchecked: %s", subject, exc)
        static = static_problems(conf)
        if static:
            static.append("DOSBox could not be asked, so there may be more")
        return Verdict(tuple(static), UNCHECKED)
    _warn_deprecated(subject, conf, report)
    if not report.incomplete:
        return Verdict(report.problems)
    logger.warning("%s: %s", subject, report.incomplete)
    problems = report.problems
    if problems:
        problems = (*problems, "DOSBox stopped partway, so there may be more")
    return Verdict(problems, PARTLY_CHECKED)


def _warn_deprecated(subject: str, conf: str, report: ConfigReport) -> None:
    # A `cycles` under [cpu] has already failed the text check, which says
    # what to write instead; a warning beside it would only repeat it.
    failed_cycles = bool(_legacy_cycles(scan(conf)))
    for item in report.deprecated:
        key = item.setting.split("=", 1)[0].strip().lower()
        if failed_cycles and key == LEGACY_CYCLES:
            continue
        consequence = (
            f"DOSBox is using {item.alternate!r} instead"
            if item.alternate
            else "it will stop working in a future DOSBox"
        )
        where = in_any(sources(conf, item.setting))
        logger.warning(
            "%s%s: %r is deprecated; %s", subject, where, item.setting, consequence
        )


def check_recipe(recipe: Recipe, profile_dir: Path, probe: DosboxProbe) -> Verdict:
    """Check a recipe's own icon, and the DOSBox config it ships.

    The config is its profiles, then its own block.
    """
    icon = recipe_icon_problem(recipe)
    found = (icon,) if icon else ()
    try:
        conf = compose_dosbox_conf(recipe, profile_dir)
    except BuildError as exc:
        return Verdict((*found, str(exc)))
    if conf == NO_OVERRIDES:
        return Verdict(found)
    verdict = check_conf(recipe.id, conf, probe)
    return Verdict((*found, *verdict.problems), verdict.note)


def check_base_conf(base: Path, probe: DosboxProbe) -> Verdict | None:
    """Check the base config every game layers first.

    Returns:
        The verdict, or None when there is no such file, which is warned about.
    """
    if not base.is_file():
        logger.warning("%s not found; its settings went unchecked", base)
        return None
    try:
        text = base.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return Verdict((f"cannot be read: {exc}",))
    return check_conf(str(base), text, probe)
