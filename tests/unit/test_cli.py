from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from typing import TYPE_CHECKING
import zipfile

import pytest
import yaml

from doskeep import cli, config, packaging

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from conftest import Dosbox, DosboxMaker

pytestmark = pytest.mark.unit


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    status = cli.main(list(argv))
    captured = capsys.readouterr()
    return status, captured.out, captured.err


def recipe_text(game_id: str = "demo", **fields: object) -> str:
    data: dict[str, object] = {
        "id": game_id,
        "name": game_id.title(),
        "summary": "A demonstration game",
        "maturity": "builds",
        "run": {"exec": "DEMO.EXE"},
        **fields,
    }
    return yaml.safe_dump({k: v for k, v in data.items() if v is not None})


@pytest.fixture(autouse=True)
def installed_recipes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stand in for /usr/share/doskeep/recipes, which a doskeep installed here fills."""
    directory = tmp_path / "installed-recipes"
    monkeypatch.setattr(config, "DEFAULT_RECIPE_DIRS", (Path("recipes"), directory))
    return directory


@pytest.fixture
def recipes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "my-recipes"
    directory.mkdir()
    monkeypatch.setenv("DOSKEEP_RECIPE_DIR", str(directory))
    return directory


def add(directory: Path, game_id: str = "demo", **fields: object) -> Path:
    path = directory / game_id / "recipe.yaml"
    path.parent.mkdir(exist_ok=True)
    _ = path.write_text(recipe_text(game_id, **fields), encoding="utf-8")
    return path


# --- the command as a whole ------------------------------------------------


def test_help_is_plain_and_offers_no_completion(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status, out, _ = run(capsys, "--help")

    assert status == 0
    for command in ("build", "inspect", "validate", "list"):
        assert command in out
    assert "--verbose" in out
    assert "completion" not in out
    assert "\x1b" not in out
    assert "fetch" not in out.lower()


def test_help_says_doskeep_never_uses_the_network(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status, out, _ = run(capsys, "--help")

    assert status == 0
    assert "doskeep never uses the network: it packages only media you supply." in out


@pytest.mark.parametrize(
    "argv",
    [
        ["frobnicate"],
        ["build", "demo", "--source", "x", "--fetch"],
        ["build", "demo", "--source", "x", "--format", "apk"],
        ["inspect", "x", "--limit", "-1"],
    ],
)
def test_a_usage_error_exits_2(
    capsys: pytest.CaptureFixture[str], argv: list[str]
) -> None:
    status, out, err = run(capsys, *argv)

    assert (status, out) == (2, "")
    assert "Usage: doskeep" in err


def test_format_option_choices_match_supported_package_formats() -> None:
    assert tuple(option.value for option in cli.PackageFormatOption) == (
        packaging.PACKAGE_FORMATS
    )


def test_a_bad_setting_is_one_line_naming_the_variable(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DOSKEEP_RECIPE_DIR", str(tmp_path / "typo"))

    status, out, err = run(capsys, "list")

    assert (status, out) == (1, "")
    assert err == (
        f"doskeep: DOSKEEP_RECIPE_DIR names '{tmp_path / 'typo'}', "
        + "which is not a directory\n"
    )


def test_a_bad_log_level_fails_before_anything_happens(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DOSKEEP_LOG_LEVEL", "loud")
    media = tmp_path / "game.zip"
    with zipfile.ZipFile(media, "w") as archive:
        archive.writestr("GAME.EXE", b"mz")

    status, out, err = run(capsys, "inspect", str(media))

    assert (status, out) == (1, "")
    assert err.startswith("doskeep: DOSKEEP_LOG_LEVEL is 'loud'")


# --- list ------------------------------------------------------------------


def test_list_fails_when_there_are_no_recipes(
    capsys: pytest.CaptureFixture[str], installed_recipes: Path
) -> None:
    status, out, err = run(capsys, "list")

    assert (status, out) == (1, "")
    assert (
        err == f"doskeep: no recipes found; looked in: recipes, {installed_recipes}\n"
    )


def test_list_groups_recipes_by_directory_in_precedence_order(
    capsys: pytest.CaptureFixture[str], recipes: Path, tmp_path: Path
) -> None:
    _ = add(recipes, "dune2", longname="Dune II: The Building of a Dynasty", year=1992)
    checkout = tmp_path / "recipes"
    checkout.mkdir()
    _ = add(checkout, "dune2", maturity="untested")
    _ = add(checkout, "polanie", maturity=None)

    status, out, err = run(capsys, "list")

    assert (status, err) == (0, "")
    assert out == (
        f"{recipes}:\n"
        + "  dune2            Dune II: The Building of a Dynasty (1992)  [builds]\n"
        + "recipes:\n"
        + "  dune2            Dune2  [untested]\n"
        + "  polanie          Polanie  [untested]\n"
    )


def test_one_bad_recipe_is_skipped_with_a_warning(
    capsys: pytest.CaptureFixture[str], recipes: Path
) -> None:
    _ = add(recipes, "good")
    draft = recipes / "draft" / "recipe.yaml"
    draft.parent.mkdir()
    _ = draft.write_text("id: draft\n", encoding="utf-8")

    status, out, err = run(capsys, "list")

    assert status == 0
    assert "good" in out
    assert "draft" not in out
    assert err == f"doskeep: warning: skipping {draft}: name: is required\n"


def test_list_says_recipes_are_folders(
    capsys: pytest.CaptureFixture[str], recipes: Path
) -> None:
    _ = add(recipes, "good")
    _ = (recipes / "loose.yaml").write_text(recipe_text("loose"), encoding="utf-8")
    (recipes / "empty").mkdir()

    status, out, err = run(capsys, "list")

    assert status == 0
    assert "good" in out
    assert err == (
        f"doskeep: warning: skipping {recipes / 'empty'}: no recipe.yaml in this "
        + "folder\n"
        + f"doskeep: warning: skipping {recipes / 'loose.yaml'}: recipes are "
        + "folders: save it as <id>/recipe.yaml\n"
    )


# --- inspect ---------------------------------------------------------------


def make_media(tmp_path: Path, names: dict[str, bytes]) -> Path:
    media = tmp_path / "media"
    for name, data in names.items():
        path = media / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_bytes(data)
    return media


def test_inspect_reports_discs_programs_and_the_top_level(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(
        tmp_path,
        {"CD/GAME.ISO": b"i" * 10, "GAME/GAME.EXE": b"m", "GAME/SETUP.EXE": b"s"},
    )

    status, out, err = run(capsys, "inspect", str(media), "--limit", "1")

    assert (status, err) == (0, "")
    assert out.splitlines() == [
        "media: 3 files, 0.0 MiB",
        "",
        "Disc images:",
        "  CD/GAME.ISO  (0.0 MiB)",
        "",
        "Programs (candidates for run.exec and install.exec):",
        "  GAME/GAME.EXE",
        "  ... and 1 more (--limit shows more)",
        "",
        "Top-level entries: CD, GAME",
    ]


def test_inspect_says_a_diskette_image_cannot_be_used(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {"DISKS/DISK1.IMG": b"\0" * 737280})

    status, out, err = run(capsys, "inspect", str(media))

    assert (status, err) == (0, "")
    assert out.splitlines()[-1] == (
        "DISKS/DISK1.IMG is a diskette image, which doskeep cannot use: copy the "
        + "game's files off it and give doskeep that directory instead."
    )
    assert "Disc images:" not in out


def test_inspect_says_a_diskette_beside_no_program_cannot_be_used(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {"DISK1.IMG": b"\0" * 737280, "README.TXT": b"r"})

    _, out, _ = run(capsys, "inspect", str(media))

    assert out.splitlines()[-1] == (
        "DISK1.IMG is a diskette image, which doskeep cannot use: copy the "
        + "game's files off it and give doskeep that directory instead."
    )


def test_inspect_names_a_diskette_beside_a_program(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {"DISK1.IMG": b"\0" * 737280, "GAME.EXE": b"m"})

    _, out, _ = run(capsys, "inspect", str(media))

    assert "  GAME.EXE" in out.splitlines()
    assert out.splitlines()[-1] == (
        "DISK1.IMG is a diskette image, which doskeep does not use."
    )


def test_inspect_names_an_mds_image_beside_a_program(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(
        tmp_path,
        {"GAME.MDS": b"m", "GAME.MDF": b"\0" * 2048, "LOADER.EXE": b"l"},
    )

    _, out, _ = run(capsys, "inspect", str(media))

    assert "  LOADER.EXE" in out.splitlines()
    assert out.splitlines()[-1] == (
        "GAME.MDS is a Media Descriptor (.mds) image, which DOSBox Staging "
        + "cannot mount."
    )


def test_inspect_names_a_diskette_beside_a_disc_image(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {"DISK1.IMG": b"\0" * 737280, "GAME.ISO": b"i"})

    status, out, err = run(capsys, "inspect", str(media))

    assert (status, err) == (0, "")
    assert out.splitlines() == [
        "media: 2 files, 0.7 MiB",
        "",
        "Disc images:",
        "  GAME.ISO  (0.0 MiB)",
        "",
        "Top-level entries: DISK1.IMG, GAME.ISO",
        "",
        "DISK1.IMG is a diskette image, which doskeep does not use.",
    ]


def test_inspect_offers_only_run_exec_without_a_disc_image(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {"GAME/GAME.EXE": b"m"})

    _, out, _ = run(capsys, "inspect", str(media))

    assert "Programs (candidates for run.exec):" in out.splitlines()
    assert "install.exec" not in out


def test_inspect_says_an_mds_image_cannot_be_used(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {"GAME.MDS": b"m", "GAME.MDF": b"\0" * 2048})

    _, out, _ = run(capsys, "inspect", str(media))

    assert out.splitlines()[-1] == (
        "GAME.MDS is a Media Descriptor (.mds) image, which DOSBox Staging "
        + "cannot mount: convert it to .iso, or to .cue and .bin, and give "
        + "doskeep that instead."
    )
    assert "Disc images:" not in out


def test_inspect_counts_a_single_file_in_the_singular(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {"GAME.EXE": b"m"})

    _, out, _ = run(capsys, "inspect", str(media))

    assert out.splitlines()[0] == "media: 1 file, 0.0 MiB"


def test_inspect_says_how_many_top_level_entries_it_left_out(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {f"F{n:02d}.TXT": b"x" for n in range(25)})

    _, out, _ = run(capsys, "inspect", str(media))

    assert ", ... and 5 more" in out
    assert "Nothing here looks runnable" in out


def test_a_media_name_cannot_write_lines_into_the_report(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {"A\nDisc images:\n  FAKE.ISO.EXE": b"m"})

    _, out, _ = run(capsys, "inspect", str(media))

    assert "Disc images:" not in out.splitlines()
    assert "A\ufffdDisc images:\ufffd  FAKE.ISO.EXE" in out


def test_inspect_survives_names_it_cannot_encode(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {})
    media.mkdir()
    _ = (media / b"GAME\xff.EXE".decode("utf-8", "surrogateescape")).write_bytes(b"m")

    status, out, _ = run(capsys, "inspect", str(media))

    assert status == 0
    assert "GAME\ufffd.EXE" in out


def test_draft_prints_only_the_recipe(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    media = make_media(tmp_path, {"MYGAME/MYGAME.EXE": b"m"})

    status, out, err = run(capsys, "inspect", str(media), "--draft")

    assert (status, err) == (0, "")
    assert out.startswith(
        "# SPDX-License-Identifier: MIT\n"
        + "# Drafted by `doskeep inspect --draft` from media."
    )
    assert 'exec: "MYGAME.EXE"' in out
    assert "files," not in out


def test_inspect_reports_missing_media_and_cleans_up(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    scratch_left: Callable[[], list[str]],
) -> None:
    status, out, err = run(capsys, "inspect", str(tmp_path / "missing.zip"))

    assert (status, out) == (1, "")
    assert err.startswith("doskeep: no such file or directory")
    assert scratch_left() == []


def test_inspect_cleans_up_after_a_report_too(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    scratch_left: Callable[[], list[str]],
) -> None:
    media = make_media(tmp_path, {"GAME.EXE": b"m"})

    assert run(capsys, "inspect", str(media))[0] == 0
    assert run(capsys, "inspect", str(media), "--draft")[0] == 0
    assert scratch_left() == []


@pytest.mark.needs_unprivileged
def test_inspect_cleans_up_after_read_only_media(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    scratch_left: Callable[[], list[str]],
) -> None:
    media = make_media(tmp_path, {"GAME/GAME.EXE": b"m"})
    (media / "GAME").chmod(0o555)
    try:
        assert run(capsys, "inspect", str(media))[0] == 0
    finally:
        (media / "GAME").chmod(0o755)

    assert scratch_left() == []


# --- validate --------------------------------------------------------------


@pytest.fixture
def base_conf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "base.conf"
    _ = path.write_text("[sdl]\nfullscreen = false\n", encoding="utf-8")
    monkeypatch.setenv("DOSKEEP_BASE_CONF", str(path))
    return path


def use_dosbox(
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    *,
    bad: Iterable[str] = (),
    say: str = "",
    status: int = 0,
) -> Dosbox:
    """Make a stub DOSBox, as `make_dosbox` takes, and point doskeep at it."""
    dosbox = make_dosbox(bad=bad, say=say, status=status)
    monkeypatch.setenv("DOSKEEP_DOSBOX", str(dosbox.path))
    return dosbox


def test_validate_checks_every_recipe_and_the_base_conf(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    base_conf: Path,
    profiles: Path,
) -> None:
    dosbox = use_dosbox(monkeypatch, make_dosbox)
    _ = add(
        recipes,
        "alpha",
        dosbox_conf="[cpu]\ncpu_cycles = 15000\ncpu_cycles_protected = auto\n",
    )
    _ = add(recipes, "beta", dosbox_profiles=["dualopl2"])
    _ = add(recipes, "plain")

    status, out, err = run(capsys, "validate", "alpha", "beta", "plain")

    assert (status, err) == (0, "")
    assert out == (
        f"ok   {base_conf}\n"
        + "ok   alpha            Alpha\n"
        + "ok   beta             Beta\n"
        + "ok   plain            Plain\n"
    )
    assert profiles.is_dir()
    assert all(env["SDL_VIDEODRIVER"] == "offscreen" for env in dosbox.envs())


def test_validate_fails_on_a_setting_dosbox_rejects_and_names_its_file(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    base_conf: Path,
    profiles: Path,
) -> None:
    _ = use_dosbox(monkeypatch, make_dosbox, bad=["oplmode"])
    _ = add(recipes, "beta", dosbox_profiles=["dualopl2"])

    status, out, _ = run(capsys, "validate", "beta")

    assert status == 1
    assert out.endswith(
        "FAIL beta:\n       unknown setting 'oplmode' (in profile dualopl2)\n"
    )
    assert base_conf.is_file()
    assert profiles.is_dir()


def test_a_recipe_that_does_not_load_fails_once_and_the_rest_still_run(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    base_conf: Path,
) -> None:
    _ = use_dosbox(monkeypatch, make_dosbox)
    bad = add(recipes, "bad", source={"url": "https://example.com"})
    _ = add(recipes, "good")

    status, out, _ = run(capsys, "validate", str(bad), "missing", "good")

    assert status == 1
    lines = out.splitlines()
    assert lines[1] == f"FAIL {bad}: source.url: unknown field"
    assert lines[2].startswith("FAIL no recipe 'missing'")
    assert lines[3].startswith("ok   good")
    assert base_conf.is_file()


def test_validate_fails_on_a_recipe_icon_a_build_would_refuse(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    base_conf: Path,
) -> None:
    _ = use_dosbox(monkeypatch, make_dosbox)
    path = add(recipes, "beta", dosbox_conf="[cpu]\ncpu_cycles = 15000\n")
    icon = path.with_name("icon.svg")
    _ = icon.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><script>x()</script></svg>',
        encoding="utf-8",
    )

    status, out, _ = run(capsys, "validate", "beta")

    assert status == 1
    assert out == (
        f"ok   {base_conf}\n"
        + "FAIL beta:\n"
        + f"       {icon}: it uses the <script> element\n"
    )


def test_validate_reports_a_profile_that_does_not_exist(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    base_conf: Path,
    profiles: Path,
) -> None:
    _ = use_dosbox(monkeypatch, make_dosbox)
    _ = add(recipes, "beta", dosbox_profiles=["vga"])

    status, out, _ = run(capsys, "validate", "beta")

    assert status == 1
    assert "no DOSBox profile named 'vga'" in out
    assert base_conf.is_file()
    assert profiles.is_dir()


def test_without_dosbox_the_text_checks_still_run(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    recipes: Path,
    base_conf: Path,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DOSKEEP_DOSBOX", str(tmp_path / "no-dosbox"))
    _ = add(recipes, "clean", dosbox_conf="[cpu]\ncpu_cycles = 1\n")
    _ = add(recipes, "dead", dosbox_conf="[cpu]\ncycles = 1\ncpu_cycles = 2\n")

    status, out, err = run(capsys, "validate", "clean", "dead")

    assert status == 1
    assert f"ok   {base_conf}  (DOSBox settings unchecked)\n" in out
    assert "ok   clean            Clean  (DOSBox settings unchecked)\n" in out
    assert (
        "FAIL dead:\n       'cycles = 1' uses 'cycles', which DOSBox has deprecated "
        + "and which makes it ignore 'cpu_cycles = 2'; remove the 'cycles' line\n"
    ) in out
    assert "       DOSBox could not be asked, so there may be more\n" in out
    assert "doskeep: warning: clean: DOSBox settings unchecked:" in err


def test_validate_fails_on_cycles_and_names_the_settings_that_replace_it(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    base_conf: Path,
) -> None:
    _ = use_dosbox(monkeypatch, make_dosbox, say="CONFIG: Deprecated option 'cycles'\n")
    _ = add(recipes, "legacy", dosbox_conf="[cpu]\ncycles = fixed 20000\n")

    status, out, err = run(capsys, "validate", "legacy")

    assert status == 1
    # The failure says it all; DOSBox's own deprecation is not repeated.
    assert "legacy" not in err
    assert f"ok   {base_conf}\n" in out
    assert out.endswith(
        "FAIL legacy:\n"
        + "       'cycles = fixed 20000' uses 'cycles', which DOSBox has deprecated; "
        + "write 'cpu_cycles = 20000' and 'cpu_cycles_protected = auto' instead\n"
    )


def test_the_base_conf_text_is_checked_without_dosbox(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    recipes: Path,
    base_conf: Path,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DOSKEEP_DOSBOX", str(tmp_path / "no-dosbox"))
    _ = base_conf.write_text("fullscreen = false\n[sdl]\n", encoding="utf-8")
    _ = add(recipes, "plain")

    status, out, _ = run(capsys, "validate", "plain")

    assert status == 1
    assert out.startswith(f"FAIL {base_conf}: 'fullscreen = false' is written before")


def test_validate_says_when_the_base_conf_is_missing_or_unreadable(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    base_conf: Path,
) -> None:
    _ = use_dosbox(monkeypatch, make_dosbox)
    _ = add(recipes, "plain")
    base_conf.unlink()

    status, _, err = run(capsys, "validate", "plain")
    assert status == 0
    assert (
        err == f"doskeep: warning: {base_conf} not found; its settings went unchecked\n"
    )

    _ = base_conf.write_bytes(b"[sdl]\n# caf\xe9\n")
    status, out, _ = run(capsys, "validate", "plain")
    assert status == 1
    assert out.startswith(f"FAIL {base_conf}: cannot be read")


def test_validate_reads_a_checkouts_base_conf(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    tmp_path: Path,
) -> None:
    _ = use_dosbox(monkeypatch, make_dosbox)
    (tmp_path / "data").mkdir()
    _ = (tmp_path / "data/base.conf").write_text("[sdl]\n", encoding="utf-8")
    _ = add(recipes, "plain")

    _, out, _ = run(capsys, "validate", "plain")

    assert out.startswith("ok   data/base.conf\n")


def test_validate_warns_about_renamed_settings_without_failing(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    base_conf: Path,
    profiles: Path,
) -> None:
    say = (
        "CONFIG: Deprecated option 'old_speed'\n"
        + "CONFIG: Setting 'oplmode = dualopl2' is deprecated, falling back to "
        + "the alternate: 'oplmode = opl2'\n"
    )
    _ = use_dosbox(monkeypatch, make_dosbox, say=say)
    _ = add(
        recipes,
        "beta",
        dosbox_profiles=["dualopl2"],
        dosbox_conf="[cpu]\nold_speed = 1\n",
    )

    status, out, err = run(capsys, "validate", "beta")

    assert status == 0
    assert "ok   beta" in out
    assert (
        "doskeep: warning: beta: 'old_speed' is deprecated; it will stop working "
        + "in a future DOSBox\n"
    ) in err
    assert (
        "doskeep: warning: beta (in profile dualopl2): 'oplmode = dualopl2' is "
        + "deprecated; DOSBox is using 'oplmode = opl2' instead\n"
    ) in err
    assert base_conf.is_file()
    assert profiles.is_dir()


@pytest.mark.parametrize(
    "cycles_said",
    [
        "CONFIG: Deprecated option 'cycles'\n",
        "CONFIG: Setting 'cycles = fixed 1' is deprecated, falling back to the "
        + "alternate: 'cpu_cycles = 1'\n",
    ],
)
@pytest.mark.usefixtures("base_conf")
def test_a_failed_cycles_silences_only_its_own_deprecation(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    profiles: Path,
    cycles_said: str,
) -> None:
    say = (
        cycles_said
        + "CONFIG: Setting 'oplmode = dualopl2' is deprecated, falling back to "
        + "the alternate: 'oplmode = opl2'\n"
    )
    _ = use_dosbox(monkeypatch, make_dosbox, say=say)
    _ = add(
        recipes,
        "both",
        dosbox_profiles=["dualopl2"],
        dosbox_conf="[cpu]\ncycles = fixed 1\n",
    )

    status, out, err = run(capsys, "validate", "both")

    assert status == 1
    assert "FAIL both:\n       'cycles = fixed 1' uses 'cycles'" in out
    assert (
        "doskeep: warning: both (in profile dualopl2): 'oplmode = dualopl2' is "
        + "deprecated; DOSBox is using 'oplmode = opl2' instead\n"
    ) in err
    assert "both: 'cycles" not in err
    assert profiles.is_dir()


def test_a_truncated_check_says_so(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    make_dosbox: DosboxMaker,
    recipes: Path,
    base_conf: Path,
) -> None:
    say = "ABORT: SDL: Failed to put the mouse in relative-mode\n"
    _ = use_dosbox(monkeypatch, make_dosbox, say=say, status=134, bad=["zzz"])
    _ = add(recipes, "clean", dosbox_conf="[cpu]\ncore = auto\n")
    _ = add(recipes, "broken", dosbox_conf="[cpu]\nzzz = 1\n")

    status, out, err = run(capsys, "validate", "clean", "broken")

    assert status == 1
    assert "ok   clean            Clean  (checked only as far as DOSBox got)\n" in out
    assert "       DOSBox stopped partway, so there may be more\n" in out
    assert "clean: DOSBox stopped before it had read everything: SDL: Failed" in err
    assert base_conf.is_file()


# --- build -----------------------------------------------------------------


@pytest.mark.usefixtures("package_tools")
def test_build_prints_the_package_and_how_to_install_and_play_it(
    scratch_left: Callable[[], list[str]],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    recipes: Path,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DEBFULLNAME", "Ada")
    monkeypatch.setenv("DEBEMAIL", "ada@example.com")
    _ = add(recipes, "demo")
    media = make_media(tmp_path, {"DEMO.EXE": b"m"})

    status, out, err = run(
        capsys, "build", "demo", "--source", str(media), "--format", "rpm"
    )

    # The package is the one file rpmbuild wrote, copied into out/.
    (package,) = (tmp_path / "out").iterdir()
    name = package.name
    assert (status, err) == (0, "")
    assert out == (
        f"Built out/{name} (0.0 MiB)\n"
        + f"Install with: sudo dnf install out/{name}\n"
        + "Then play: doskeep-demo\n"
    )
    assert "Ada <ada@example.com>" in (tmp_path / "out" / name).read_text("utf-8")
    assert scratch_left() == []


@pytest.mark.usefixtures("package_tools")
def test_build_takes_the_format_and_the_directory(
    capsys: pytest.CaptureFixture[str], recipes: Path, tmp_path: Path
) -> None:
    _ = add(recipes, "demo")
    media = make_media(tmp_path, {"DEMO.EXE": b"m"})

    status, out, _ = run(
        capsys, "build", "demo", "-s", str(media), "--format", "deb", "-o", "my pkgs"
    )

    assert status == 0
    assert out.splitlines()[1] == (
        "Install with: sudo apt install './my pkgs/doskeep-game-demo_1.0_all.deb'"
    )
    assert (tmp_path / "my pkgs/doskeep-game-demo_1.0_all.deb").is_file()


@pytest.mark.usefixtures("package_tools")
def test_build_uses_the_profile_directory(
    scratch_left: Callable[[], list[str]],
    capsys: pytest.CaptureFixture[str],
    recipes: Path,
    tmp_path: Path,
    profiles: Path,
) -> None:
    _ = add(recipes, "demo", dosbox_profiles=["dualopl2"])
    media = make_media(tmp_path, {"DEMO.EXE": b"m"})

    status, _, _ = run(
        capsys, "build", "demo", "-s", str(media), "--format", "rpm", "--keep"
    )

    assert status == 0
    (kept,) = scratch_left()
    conf = tmp_path / "scratch" / kept / "doskeep-game-demo-1.0/dosbox.conf"
    assert "# --- profile: dualopl2 ---" in conf.read_text(encoding="utf-8")
    assert profiles.is_dir()


@pytest.mark.usefixtures("package_tools")
def test_building_an_untested_recipe_warns_but_builds(
    capsys: pytest.CaptureFixture[str], recipes: Path, tmp_path: Path
) -> None:
    path = add(recipes, "demo", maturity="untested")
    media = make_media(tmp_path, {"DEMO.EXE": b"m"})

    status, out, err = run(
        capsys, "build", "demo", "--source", str(media), "--format", "rpm"
    )

    assert status == 0
    (package,) = (tmp_path / "out").iterdir()
    assert out.startswith(f"Built out/{package.name} ")
    assert err == (
        "doskeep: warning: demo is marked untested; once it builds, set maturity: "
        + f"builds in {path}\n"
    )


@pytest.mark.usefixtures("package_tools")
def test_missing_media_is_reported_with_the_recipes_hint(
    scratch_left: Callable[[], list[str]],
    capsys: pytest.CaptureFixture[str],
    recipes: Path,
    tmp_path: Path,
) -> None:
    _ = add(recipes, "demo", source={"hint": "The CD-ROM, as an image."})

    status, out, err = run(capsys, "build", "demo", "--source", str(tmp_path / "nope"))

    assert (status, out) == (1, "")
    assert err == (
        f"doskeep: no such media: {tmp_path / 'nope'} "
        + "(expected: The CD-ROM, as an image.)\n"
    )
    assert scratch_left() == []


def test_a_missing_build_tool_is_one_line_and_status_1(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    recipes: Path,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    _ = add(recipes, "demo")
    media = make_media(tmp_path, {"DEMO.EXE": b"m"})

    status, out, err = run(capsys, "build", "demo", "-s", str(media), "--format", "rpm")

    assert (status, out) == (1, "")
    assert err == "doskeep: rpmbuild is not installed; install the rpm-build package\n"


@pytest.mark.usefixtures("package_tools")
def test_media_that_cannot_be_copied_is_one_line_and_status_1(
    scratch_left: Callable[[], list[str]],
    capsys: pytest.CaptureFixture[str],
    recipes: Path,
    tmp_path: Path,
) -> None:
    _ = add(recipes, "demo")
    media = make_media(tmp_path, {"DEMO.EXE": b"m"})
    (media / "BROKEN.DAT").symlink_to(tmp_path / "missing")

    for argv in (["inspect", str(media)], ["build", "demo", "-s", str(media)]):
        status, out, err = run(capsys, *argv)

        assert (status, out) == (1, "")
        assert err.startswith(f"doskeep: cannot copy {media}: ")
        assert "BROKEN.DAT" in err
        assert err.count("\n") == 1
    assert scratch_left() == []


def test_an_unknown_recipe_is_reported(
    capsys: pytest.CaptureFixture[str], recipes: Path, tmp_path: Path
) -> None:
    status, _, err = run(capsys, "build", "dune", "--source", str(tmp_path))

    assert status == 1
    assert err.startswith(f"doskeep: no recipe 'dune' (looked in: {recipes}, ")


@pytest.mark.usefixtures("package_tools")
@pytest.mark.parametrize("flag", ["--verbose", "-v"])
def test_verbose_shows_info_on_stderr_and_keeps_stdout_for_results(
    capsys: pytest.CaptureFixture[str], recipes: Path, tmp_path: Path, flag: str
) -> None:
    _ = add(recipes, "demo", icon="missing.ico")
    media = make_media(tmp_path, {"DEMO.EXE": b"m"})

    status, out, err = run(
        capsys, flag, "build", "demo", "-s", str(media), "--format", "rpm", "--keep"
    )

    assert status == 0
    (package,) = (tmp_path / "out").iterdir()
    assert out.startswith(f"Built out/{package.name} ")
    assert (
        "doskeep: info: no file matching icon 'missing.ico' in the media\n"
        + "doskeep: info: demo gets the stock games icon\n"
    ) in err
    assert "doskeep: warning: build folder kept at " in err
    assert all(line.startswith("doskeep: ") for line in err.splitlines())


def test_an_unexpected_error_in_doskeep_is_one_line_and_status_1(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def broken(*_args: object, **_kwargs: object) -> None:
        raise ValueError("bad state")

    monkeypatch.setattr(cli, "report", broken)
    media = make_media(tmp_path, {"GAME.EXE": b"m"})

    status, out, err = run(capsys, "inspect", str(media))

    assert (status, out) == (1, "")
    assert err == (
        "doskeep: unexpected error: ValueError: bad state "
        + "(rerun as doskeep --verbose <command> to see the traceback)\n"
    )


def test_media_that_cannot_be_read_while_inspecting_is_one_line(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    scratch_left: Callable[[], list[str]],
) -> None:
    media = make_media(tmp_path, {"GAME.EXE": b"m"})
    real_stat = Path.stat

    def stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path.name == "GAME.EXE" and "doskeep-inspect-" in str(path):
            raise PermissionError(13, "Permission denied", "GAME.EXE")
        return real_stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", stat)

    status, out, err = run(capsys, "inspect", str(media))

    assert (status, out) == (1, "")
    assert err == (
        f"doskeep: cannot read {media}: [Errno 13] Permission denied: 'GAME.EXE'\n"
    )
    assert scratch_left() == []


def test_verbose_shows_the_traceback_of_an_error_before_logging(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object, **_kwargs: object) -> object:
        raise ValueError("before logging")

    monkeypatch.setattr(config, "load", broken)

    status, out, err = run(capsys, "--verbose", "list")

    assert (status, out) == (1, "")
    assert (
        err.splitlines()[0] == "doskeep: unexpected error: ValueError: before logging"
    )
    assert "Traceback (most recent call last):" in err
    assert "(rerun" not in err


# --- the installed entry point and its standard output ----------------------

ENTRY_POINT = "import sys; from doskeep.cli import main; sys.exit(main())"


def listing(tmp_path: Path, recipes: int) -> dict[str, str]:
    """Write recipes whose `doskeep list` output is long, and the environment."""
    folder = tmp_path / "many"
    folder.mkdir()
    for number in range(recipes):
        path = folder / f"game{number}" / "recipe.yaml"
        path.parent.mkdir()
        _ = path.write_text(
            f"id: game{number}\nname: {'Long title ' * 15}{number}\n"
            + "summary: S\nrun:\n  exec: G.EXE\n",
            encoding="utf-8",
        )
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path / "home"),
        "DOSKEEP_RECIPE_DIR": str(folder),
        # The real command also reads /usr/share/doskeep/recipes, so warnings
        # about whatever is installed there are kept out of standard error.
        "DOSKEEP_LOG_LEVEL": "error",
    }


def run_entry_point(
    tmp_path: Path,
    env: dict[str, str],
    stdout: int | None,
    preexec_fn: Callable[[], None] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(  # noqa: S603  # this interpreter, running doskeep
        [sys.executable, "-c", ENTRY_POINT, "list"],
        stdout=stdout,
        stderr=subprocess.PIPE,
        cwd=tmp_path,
        env=env,
        check=False,
        timeout=60,
        preexec_fn=preexec_fn,
    )


@pytest.mark.parametrize("recipes", [1, 400], ids=["small", "over-64-KiB"])
def test_output_nobody_reads_ends_the_real_command_quietly(
    tmp_path: Path, recipes: int
) -> None:
    env = listing(tmp_path, recipes)
    read_end, write_end = os.pipe()
    os.close(read_end)
    try:
        done = run_entry_point(tmp_path, env, write_end)
    finally:
        os.close(write_end)

    assert (done.returncode, done.stderr) == (1, b"")


def test_a_closed_standard_output_is_no_error(tmp_path: Path) -> None:
    env = listing(tmp_path, 1)

    done = run_entry_point(tmp_path, env, None, preexec_fn=lambda: os.close(1))

    assert (done.returncode, done.stderr) == (0, b"")


@pytest.mark.parametrize("recipes", [1, 400], ids=["small", "over-64-KiB"])
def test_output_that_cannot_be_written_is_reported_once(
    tmp_path: Path, recipes: int
) -> None:
    env = listing(tmp_path, recipes)
    with Path("/dev/full").open("wb") as full:
        done = run_entry_point(tmp_path, env, full.fileno())

    assert done.returncode == 1
    assert done.stderr.decode() == (
        "doskeep: unexpected error: OSError: [Errno 28] No space left on device "
        + "(rerun as doskeep --verbose <command> to see the traceback)\n"
    )
