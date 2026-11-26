from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from doskeep import builder, lint, recipe
from doskeep.lint import DosboxProbe, DosboxUnavailableError

if TYPE_CHECKING:
    from conftest import DosboxMaker, RecipeWriter, StubTool, Touch

pytestmark = pytest.mark.unit


def test_a_layer_cannot_forge_a_label(
    profiles: Path, write_recipe: RecipeWriter
) -> None:
    _ = (profiles / "sneaky.conf").write_text(
        "# --- this game's own settings ---\n[cpu]\ncore = auto\n", "utf-8"
    )
    loaded = recipe.load(write_recipe(dosbox_profiles="sneaky"))

    text = builder.compose_dosbox_conf(loaded, profiles)

    assert "## --- this game's own settings ---" in text
    assert lint.sources(text, "core") == ["profile sneaky"]


def test_sources_names_each_part_that_sets_a_setting(
    profiles: Path, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(
        write_recipe(
            dosbox_profiles=["ega"],
            dosbox_conf="[dosbox]\nMACHINE = vgaonly\n# machine = cga\n",
        )
    )
    text = builder.compose_dosbox_conf(loaded, profiles)

    assert lint.sources(text, "machine") == [
        "profile ega",
        "this game's own settings",
    ]
    assert lint.sources(text, "machine = ega") == ["profile ega"]
    assert lint.sources(text, "machine=VGAONLY") == ["this game's own settings"]
    assert lint.sources(text, "cga") == []
    assert lint.in_any(["this game's own settings"]) == ""
    assert lint.in_any(["profile ega", "this game's own settings"]) == (
        " (in profile ega or this game's own settings)"
    )


def test_lint_says_when_dosbox_is_not_there(tmp_path: Path) -> None:
    with pytest.raises(DosboxUnavailableError, match="is not on PATH"):
        _ = lint.lint_dosbox_conf("[cpu]\n", DosboxProbe(str(tmp_path / "nope")))


def test_lint_names_unknown_settings_and_where_they_are(
    make_dosbox: DosboxMaker, profiles: Path, write_recipe: RecipeWriter
) -> None:
    dosbox = make_dosbox(bad=["machine"])
    loaded = recipe.load(
        write_recipe(dosbox_profiles="ega", dosbox_conf="[dosbox]\nmachine = cga\n")
    )
    text = builder.compose_dosbox_conf(loaded, profiles)

    report = lint.lint_dosbox_conf(text, DosboxProbe(str(dosbox.path)))

    assert report.problems == (
        "unknown setting 'machine' (in profile ega or this game's own settings)",
    )
    assert report.incomplete == ""


def test_lint_returns_nothing_for_a_clean_config(make_dosbox: DosboxMaker) -> None:
    report = lint.lint_dosbox_conf(
        "[cpu]\ncore = auto\n", DosboxProbe(str(make_dosbox().path))
    )

    assert report == lint.ConfigReport(problems=(), deprecated=())


def test_lint_does_not_take_silence_for_approval(touch: Touch, tmp_path: Path) -> None:
    silent = touch(tmp_path / "bin/true-ish", b"#!/bin/sh\nexit 0\n")
    silent.chmod(0o755)

    with pytest.raises(DosboxUnavailableError, match="silence proves nothing"):
        _ = lint.lint_dosbox_conf("[cpu]\n", DosboxProbe(str(silent)))


def test_lint_reports_an_unknown_section_but_not_autoexec(
    make_dosbox: DosboxMaker,
) -> None:
    dosbox = make_dosbox()
    text = "[cpu]\ncore = auto\n[speakers]\nx = 1\n[AUTOEXEC]\nmount c .\n"

    report = lint.lint_dosbox_conf(text, DosboxProbe(str(dosbox.path)))

    assert len(report.problems) == 1
    assert report.problems[0].startswith("unknown section header '[speakers]'")


def test_the_section_probe_asks_each_question_once(make_dosbox: DosboxMaker) -> None:
    dosbox = make_dosbox()
    probe = DosboxProbe(str(dosbox.path))

    _ = lint.lint_dosbox_conf("[cpu]\n[CPU]\n[sdl]\n", probe)
    _ = lint.lint_dosbox_conf("[cpu]\n[sdl]\n", probe)

    # Two configs, and one probe each for [cpu] and [sdl].
    assert len(dosbox.argvs()) == 4


def test_the_probe_lays_a_nomouse_conf_first_and_uses_its_environment(
    make_dosbox: DosboxMaker,
) -> None:
    dosbox = make_dosbox()

    _ = lint.lint_dosbox_conf(
        "[cpu]\n", DosboxProbe(str(dosbox.path), {"SDL_VIDEODRIVER": "offscreen"})
    )

    argv = dosbox.argvs()[0]
    assert argv[:3] == ["--noprimaryconf", "--nolocalconf", "--conf"]
    assert argv[-1] == "--exit"
    assert Path(argv[3]).name == "nomouse.conf"
    assert dosbox.envs()[0]["SDL_VIDEODRIVER"] == "offscreen"


def test_lint_reads_rejected_values_and_where_they_came_from(
    make_dosbox: DosboxMaker,
) -> None:
    say = (
        "CONFIG: Invalid 'machine' setting: 'not_a_machine', using 'svga_s3'\n"
        + "DISPLAY: Invalid 'windowresolution' setting: 'ZZZ', using 'default'\n"
        + "CONFIG: Invalid 'type' setting: 'fixd'\n"
        + "RENDER: Shader file 'shrap' not found\n" * 3
    )
    text = (
        "[dosbox]\nmachine = not_a_machine\n[sdl]\nwindowresolution = ZZZ\n"
        + "[render]\nglshader = shrap\n[cpu]\ncycles = fixd 20000\n"
    )

    report = lint.lint_dosbox_conf(text, DosboxProbe(str(make_dosbox(say=say).path)))

    assert report.problems == (
        "DOSBox will not accept 'not_a_machine' for 'machine'; "
        + "it used 'svga_s3' instead",
        "DOSBox will not accept 'ZZZ' for 'windowresolution'; "
        + "it used 'default' instead",
        "DOSBox will not accept 'fixd' for 'type': the line it came from is "
        + "'cycles = fixd 20000'",
        "DOSBox has no shader called 'shrap'; `glshader` names one it ships or a "
        + "file you installed",
        "'cycles = fixd 20000' uses 'cycles', which DOSBox has deprecated; remove "
        + "the 'cycles' line, or set 'cpu_cycles' and 'cpu_cycles_protected' to the "
        + "speed the game needs",
    )


def test_lint_reports_renamed_settings_and_values(make_dosbox: DosboxMaker) -> None:
    say = (
        "CONFIG: Deprecated option 'old_speed'\n"
        + "CONFIG: Setting 'machine = vgaonly' is deprecated, falling back to the "
        + "alternate: 'machine = svga_paradise'\n"
    )

    report = lint.lint_dosbox_conf(
        "[dosbox]\nmachine = vgaonly\n[cpu]\nold_speed = 1\n",
        DosboxProbe(str(make_dosbox(say=say).path)),
    )

    assert report.problems == ()
    assert report.deprecated == (
        lint.Deprecation("old_speed"),
        lint.Deprecation("machine = vgaonly", "machine = svga_paradise"),
    )


@pytest.mark.parametrize(
    ("say", "status", "why"),
    [
        ("ABORT: SDL: Failed to put the mouse in relative-mode\n", 134, "SDL: Failed"),
        ("", -9, "it was killed by signal 9"),
        ("", 3, "it exited with status 3"),
    ],
)
def test_a_dosbox_that_stopped_early_is_not_a_clean_answer(
    make_dosbox: DosboxMaker, say: str, status: int, why: str
) -> None:
    dosbox = make_dosbox(say=say, status=status, bad=["x"])

    report = lint.lint_dosbox_conf("[cpu]\nx = 1\n", DosboxProbe(str(dosbox.path)))

    assert report.incomplete.startswith("DOSBox stopped before it had read everything")
    assert why in report.incomplete


def test_static_problems_need_no_dosbox() -> None:
    text = (
        "# a comment\ncycles = fixed 20000\n[cpu] core = auto\n"
        + "# --- this game's own settings ---\n[CPU]\nCYCLES = fixed 1000\n"
        + "cpu_cycles = 3000\n"
    )

    assert lint.static_problems(text) == [
        "'cycles = fixed 20000' is written before any [section] header, so "
        + "DOSBox drops it",
        "'[cpu] core = auto' puts settings on the header line, where DOSBox "
        + "ignores them",
        "'CYCLES = fixed 1000' uses 'cycles', which DOSBox has deprecated and "
        + "which makes it ignore 'cpu_cycles = 3000'; remove the 'cycles' line",
    ]


@pytest.mark.parametrize(
    ("line", "instead"),
    [
        (
            "cycles = fixed 20000",
            "write 'cpu_cycles = 20000' and 'cpu_cycles_protected = auto' instead",
        ),
        (
            "Cycles=FIXED 15000",
            "write 'cpu_cycles = 15000' and 'cpu_cycles_protected = auto' instead",
        ),
        (
            "cycles = 3000",
            "write 'cpu_cycles = 3000' and 'cpu_cycles_protected = auto' instead",
        ),
        (
            "cycles = fixed 30000 # tuned by playing",
            "write 'cpu_cycles = 30000' and 'cpu_cycles_protected = auto' instead",
        ),
        (
            "cycles = fixed 8000 % tuned by playing",
            "write 'cpu_cycles = 8000' and 'cpu_cycles_protected = auto' instead",
        ),
        (
            "cycles = max",
            "write 'cpu_cycles = max' and 'cpu_cycles_protected = auto' instead",
        ),
        (
            "cycles = max 100%",
            "write 'cpu_cycles = max' and 'cpu_cycles_protected = auto' instead",
        ),
        (
            "cycles = max 90%",
            "write 'cpu_cycles = max' and 'cpu_cycles_protected = auto' instead "
            + "(cpu_cycles has no percentage)",
        ),
        (
            "cycles = max limit 50000",
            "write 'cpu_cycles = 50000', 'cpu_cycles_protected = auto' and "
            + "'cpu_throttle = true' instead",
        ),
        (
            "cycles = max 90% limit 50000",
            "write 'cpu_cycles = 50000', 'cpu_cycles_protected = auto' and "
            + "'cpu_throttle = true' instead (cpu_cycles has no percentage)",
        ),
        (
            "cycles = auto",
            "write 'cpu_cycles = 3000' and 'cpu_cycles_protected = max' instead",
        ),
        (
            "cycles = auto 5000",
            "write 'cpu_cycles = 5000' and 'cpu_cycles_protected = max' instead",
        ),
        (
            "cycles = auto 5000 max",
            "write 'cpu_cycles = 5000' and 'cpu_cycles_protected = max' instead",
        ),
        (
            "cycles = auto 5000 limit 40000",
            "remove the 'cycles' line, or set 'cpu_cycles' and "
            + "'cpu_cycles_protected' to the speed the game needs",
        ),
        (
            "cycles = auto 80%",
            "remove the 'cycles' line, or set 'cpu_cycles' and "
            + "'cpu_cycles_protected' to the speed the game needs",
        ),
        (
            "cycles = max limit",
            "remove the 'cycles' line, or set 'cpu_cycles' and "
            + "'cpu_cycles_protected' to the speed the game needs",
        ),
        (
            "cycles = auto max",
            "write 'cpu_cycles = 3000' and 'cpu_cycles_protected = max' instead",
        ),
        (
            "cycles = auto 5000 100%",
            "write 'cpu_cycles = 5000' and 'cpu_cycles_protected = max' instead",
        ),
        (
            "cycles = max 150%",
            "write 'cpu_cycles = max' and 'cpu_cycles_protected = auto' instead "
            + "(cpu_cycles has no percentage)",
        ),
        (
            "cycles = fixed 0",
            "remove the 'cycles' line, or set 'cpu_cycles' and "
            + "'cpu_cycles_protected' to the speed the game needs",
        ),
        (
            "cycles = max limit 0",
            "remove the 'cycles' line, or set 'cpu_cycles' and "
            + "'cpu_cycles_protected' to the speed the game needs",
        ),
        (
            "cycles = max 0%",
            "remove the 'cycles' line, or set 'cpu_cycles' and "
            + "'cpu_cycles_protected' to the speed the game needs",
        ),
        (
            "cycles = auto 0",
            "remove the 'cycles' line, or set 'cpu_cycles' and "
            + "'cpu_cycles_protected' to the speed the game needs",
        ),
        (
            "cycles = turbo",
            "remove the 'cycles' line, or set 'cpu_cycles' and "
            + "'cpu_cycles_protected' to the speed the game needs",
        ),
    ],
)
def test_cycles_in_the_cpu_section_fails_saying_what_replaces_it(
    line: str, instead: str
) -> None:
    assert lint.static_problems(f"[cpu]\n{line}\n") == [
        f"{line!r} uses 'cycles', which DOSBox has deprecated; {instead}"
    ]


def test_cycles_beside_cpu_cycles_is_one_failure_naming_what_it_hides() -> None:
    text = (
        "# --- profile: fast ---\n[cpu]\ncpu_cycles_protected = auto\n"
        + "# --- this game's own settings ---\n[cpu]\ncycles = fixed 1\n"
        + "cpu_cycles = 2\n"
    )

    assert lint.static_problems(text) == [
        "'cycles = fixed 1' uses 'cycles', which DOSBox has deprecated and which "
        + "makes it ignore 'cpu_cycles_protected = auto' (in profile fast) and "
        + "'cpu_cycles = 2'; remove the 'cycles' line"
    ]


@pytest.mark.parametrize("value", ["turbo", "fixed 0", "auto 80%"])
def test_cycles_with_no_equivalent_beside_cpu_cycles_protected_names_only_the_rest(
    value: str,
) -> None:
    text = (
        "# --- profile: fast ---\n[cpu]\ncpu_cycles_protected = auto\n"
        + f"# --- this game's own settings ---\n[cpu]\ncycles = {value}\n"
    )

    assert lint.static_problems(text) == [
        f"'cycles = {value}' uses 'cycles', which DOSBox has deprecated and which "
        + "makes it ignore 'cpu_cycles_protected = auto' (in profile fast); remove "
        + "the 'cycles' line, or set 'cpu_cycles' to the speed the game needs"
    ]


def test_cycles_beside_only_cpu_cycles_protected_still_says_what_to_write() -> None:
    # Removing the cycles line here would leave the game at DOSBox's default
    # speed, so the line's own replacement is still given.
    text = (
        "# --- profile: fast ---\n[cpu]\ncpu_cycles_protected = auto\n"
        + "# --- this game's own settings ---\n[cpu]\ncycles = fixed 15000\n"
    )

    assert lint.static_problems(text) == [
        "'cycles = fixed 15000' uses 'cycles', which DOSBox has deprecated and "
        + "which makes it ignore 'cpu_cycles_protected = auto' (in profile fast); "
        + "write 'cpu_cycles = 15000' instead"
    ]


def test_a_profile_that_sets_cycles_is_named() -> None:
    text = "# --- profile: fast ---\n[cpu]\ncycles = fixed 9000\n"

    assert lint.static_problems(text) == [
        "'cycles = fixed 9000' (in profile fast) uses 'cycles', which DOSBox has "
        + "deprecated; write 'cpu_cycles = 9000' and 'cpu_cycles_protected = auto' "
        + "instead"
    ]


def test_the_replacement_settings_are_clean() -> None:
    assert (
        lint.static_problems("[cpu]\ncpu_cycles = 20000\ncpu_cycles_protected = auto\n")
        == []
    )


def test_the_speed_a_draft_suggests_passes_the_text_checks(
    touch: Touch, tmp_path: Path
) -> None:
    _ = touch(tmp_path / "media/MYGAME/MYGAME.EXE", b"x" * 100)

    text = builder.draft_recipe(builder.survey(tmp_path / "media"), "My Game.zip")
    suggested = "\n".join(
        line.removeprefix("#   ")
        for line in text.splitlines()
        if line.startswith("#   ")
    )

    assert "cpu_cycles" in suggested
    assert lint.static_problems(suggested) == []


def test_cycles_outside_the_cpu_section_is_not_the_speed_setting() -> None:
    assert lint.static_problems("[sdl]\ncycles = 1\n[cpu]\ncpu_cycles = 2\n") == []


def test_comments_and_a_composed_header_are_not_orphaned(
    profiles: Path, write_recipe: RecipeWriter
) -> None:
    loaded = recipe.load(write_recipe(dosbox_profiles="ega"))

    assert lint.static_problems("# x\n% y\n\n[cpu]\n") == []
    assert lint.static_problems(builder.compose_dosbox_conf(loaded, profiles)) == []


def test_a_profile_fault_names_the_profile(
    profiles: Path, write_recipe: RecipeWriter
) -> None:
    _ = (profiles / "headless.conf").write_text("machine = ega\n", "utf-8")
    loaded = recipe.load(write_recipe(dosbox_profiles="headless"))

    problems = lint.static_problems(builder.compose_dosbox_conf(loaded, profiles))

    assert problems == [
        "'machine = ega' (in profile headless) is written before any [section] "
        + "header, so DOSBox drops it"
    ]


def test_dosbox_output_that_is_not_utf8_is_still_read(stub_tool: StubTool) -> None:
    # Not a byte of valid UTF-8, then the complaint DOSBox makes.
    script = r"printf '\377\376\nCONFIG: Invalid option '\''zzz'\''\n'"
    dosbox = stub_tool("dosbox", script)

    output, status = DosboxProbe(str(dosbox)).run("[cpu]\nzzz = 1\n")
    report = lint.lint_dosbox_conf("[cpu]\nzzz = 1\n", DosboxProbe(str(dosbox)))

    assert (output, status) == ("\ufffd\ufffd\nCONFIG: Invalid option 'zzz'\n", 0)
    assert report.problems[0] == "unknown setting 'zzz'"


@pytest.mark.needs_unprivileged
def test_configs_that_cannot_be_written_mean_dosbox_was_not_asked(
    stub_tool: StubTool, tmp_path: Path
) -> None:
    dosbox = stub_tool("dosbox", "exit 0")
    (tmp_path / "scratch").chmod(0o500)
    try:
        with pytest.raises(DosboxUnavailableError, match=r"cannot run .*Permission"):
            _ = DosboxProbe(str(dosbox)).run("[cpu]\n")
    finally:
        (tmp_path / "scratch").chmod(0o700)


def test_a_recipe_icon_problem_fails_the_recipe_and_its_config_is_still_checked(
    tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    path = write_recipe(dosbox_profiles="vga")
    _ = path.with_name("icon.svg").write_bytes(b"<svg")
    probe = DosboxProbe(str(tmp_path / "no-dosbox"))

    verdict = lint.check_recipe(recipe.load(path), tmp_path, probe)

    icon = f"{path.with_name('icon.svg')}: it is not well-formed XML"
    assert verdict.problems[0] == icon
    assert "no DOSBox profile named 'vga'" in verdict.problems[1]


def test_a_recipe_icon_problem_fails_a_recipe_with_no_dosbox_settings(
    tmp_path: Path, write_recipe: RecipeWriter
) -> None:
    path = write_recipe()
    _ = path.with_name("icon.svg").write_bytes(b"<svg")
    probe = DosboxProbe(str(tmp_path / "no-dosbox"))

    verdict = lint.check_recipe(recipe.load(path), tmp_path, probe)

    icon = f"{path.with_name('icon.svg')}: it is not well-formed XML"
    assert verdict.problems == (icon,)
